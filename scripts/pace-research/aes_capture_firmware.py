"""Verify the AES early-capture transfer on the pinned functional Spike path."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from struct import iter_unpack, unpack_from
import subprocess

from aha_bound_firmware import verify_assembly_tools
from crc32_retained_placement import FLAGS, ROOT, require, run, symbols
from edn_narrow_execution import COMMIT, REG, file_digest
from hw.engine.asmscan import scan
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.rewrite import write

FORMULA = "add(in0,slli(andi(in1,255),2))"
BUILD = "235506ca168e"
BASE = 0x80000000
ENCODING = 0x0400000b
MASK = 0xfe00707f
OUTPUTS = {"encrypted": "expected", "decrypted": "plaintext"}
STORE = re.compile(rb"\bmem (0x[0-9a-f]{8}) (0x[0-9a-f]+)\b")


def verify_log(log, image, labels, expected_sites):
    """Check each custom instruction's inputs, writeback and executed source site."""
    regs = [0] * 32
    markers, exit_words = [], []
    custom, timed = Counter(), Counter()
    buffers = {name: bytearray(256) for name in OUTPUTS}
    output_writes = {name: set() for name in OUTPUTS}
    digest = sha256()
    with log.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            digest.update(line)
            rec = COMMIT.fullmatch(line)
            require(rec is not None, f"Malformed commit at line {index}")
            _, address, word, effects = rec.groups()
            pc, word = int(address, 16), int(word, 16)
            changes = {int(reg): int(val, 16) for reg, val in REG.findall(effects)}
            if word & 0xfffff07f == 0xc0202073:
                trigger = ("start_trigger", "stop_trigger")
                require(len(markers) < len(trigger) and pc == labels[trigger[len(markers)]]
                        and len(changes) == 1, "Unexpected marker")
                markers.append((index, next(iter(changes.values()))))
            if word & 0x7f == 0x0b:
                require(word & MASK == ENCODING and pc in expected_sites
                        and unpack_from("<I", image, pc - BASE)[0] == word, "Unexpected custom dispatch")
                rs1, rs2, rd = (word >> 15) & 31, (word >> 20) & 31, (word >> 7) & 31
                answer = (regs[rs1] + 4 * (regs[rs2] % 256)) % (1 << 32)
                require(rd != 0 and changes == {rd: answer}, f"Custom writeback differs at {pc:#x}")
                custom[pc] += 1
                if len(markers) == 1:
                    timed[pc] += 1
            if word & 0x7f == 0x23 and (store := STORE.search(effects)):
                location, value = (int(v, 16) for v in store.groups())
                if location == labels["tohost"]:
                    exit_words.append((index, value))
                for name, buffer in buffers.items():
                    start = labels[name]
                    if start <= location < start + len(buffer):
                        size = 1 << ((word >> 12) & 7)
                        offset = location - start
                        require(size in (1, 2, 4) and offset + size <= len(buffer), "Out-of-range output store")
                        buffer[offset:offset + size] = (value % (1 << (8 * size))).to_bytes(size, "little")
                        output_writes[name].update(range(offset, offset + size))
            for rd, value in changes.items():
                if rd:
                    regs[rd] = value
    require(len(markers) == 2 and len(exit_words) == 1 and exit_words[0][0] > markers[1][0]
            and exit_words[0][1] == 1, "Benchmark verifier did not succeed after the timed region")
    retired = markers[1][1] - markers[0][1]
    require(retired == markers[1][0] - markers[0][0], "Retirement doesn't match logged commits")
    require(timed == Counter({pc: n for pc, n in expected_sites.items() if n}), "Timed site counts differ from stock")
    for name, target in OUTPUTS.items():
        position = labels[target] - BASE
        require(len(output_writes[name]) == len(buffers[name])
                and buffers[name] == image[position:position + len(buffers[name])], f"Wrong bytes in {name}")
    return dict(roi_retired=retired, roi_custom=sum(timed.values()), logged_commits=index,
                custom_results_checked=sum(custom.values()), verify_exit_word=exit_words[0][1],
                output_sha256={name: sha256(buf).hexdigest() for name, buf in buffers.items()},
                log_sha256=digest.hexdigest())


def audit(args):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Use empty scratch on one CPU")
    prefix = str(args.cross / "riscv-none-elf-")
    verify_assembly_tools(args.cross)
    pin = json.loads((ROOT / "results/cpu-node-pace/stock-shifts/edn-source.json").read_bytes())
    require(file_digest(args.spike) == pin["verification"]["stock_spike_sha256"], "Unmatched pinned Spike")
    stock = json.loads((args.stock / "stock-input.json").read_bytes())
    stock_bin, stock_pcs = (args.stock / name for name in ("stock-pico.bin", "stock.pcs"))
    require(stock["program"] == "nettle-aes" and file_digest(stock_bin) == stock["stock_flat_sha256"]
            and file_digest(stock_pcs) == stock["stock_roi_pcs_sha256"], "Stock inputs lack trace identity")
    counts = Counter(pc for (pc,) in iter_unpack("<I", stock_pcs.read_bytes()))
    require(sum(counts.values()) == stock["stock_cpu"]["instret"] - 1, "Incomplete stock trace")
    files = [str(args.stock / (name + ".s")) for name in ("embench-hooks", "main", "beebsc", "nettle-aes")]
    scanned = {f: scan(f, str(args.work), prefix, FLAGS) for f in files}
    startup = args.work / "startup.o"
    run(prefix + "gcc", *FLAGS, "-c", ROOT / "src/spike-setup/startup.S", "-o", startup)

    def link(assembly, startup, stem):
        elf, flat = (stem.with_suffix(suffix) for suffix in (".elf", ".bin"))
        run(prefix + "gcc", *FLAGS, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            startup, *assembly, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        return elf, flat.read_bytes(), symbols(elf, prefix)[0]

    manifest = {"id": BUILD, "slots": [{"slot": 0, "funct3": 0, "funct7": 2, "formula": FORMULA}]}
    results = {}
    for role, capture in (("current", False), ("capture", True)):
        directory = args.work / role
        directory.mkdir()
        sites, edits, _ = rewrite_bound(files, manifest, [{"formula": FORMULA, "size": 3}], str(directory),
                                        prefix, FLAGS, scanned, early_input_capture=capture)
        for path in files:
            write(path, str(directory), edits)
        marked_files = [directory / (Path(path).stem + ".marked.s") for path in files]
        _, marked, stock_labels = link(marked_files, args.stock / "pico-startup.o", directory / "marked")
        require(marked == stock_bin.read_bytes(), "Site labels changed stock firmware")
        expected, source_sites, fused_files = {}, [], []
        for path in files:
            fused = directory / (Path(path).stem + ".fused.s")
            ordered = sorted((site for site in edits.get(path, []) if site["status"] == "fused"),
                             key=lambda site: site["placed_line"])
            lines = fused.read_text().splitlines()
            positions = [i for i, line in enumerate(lines) if line.strip().startswith(".insn r 0x0b,")]
            for index, site in reversed(list(zip(positions, ordered, strict=True))):
                require(lines[index].split("#")[0].strip() == site["fused"], "Unexpected emitted source")
                label = "aes_check_" + site["id"]
                members = [stock_labels[name] for name in site["labels"]]
                n = counts[members[0]]
                require(all(counts[pc] == n for pc in members), "Incomplete stock member trace")
                expected[label] = n
                lines.insert(index, label + ":")
                source_sites.append(dict(label=label, stock_pcs=[hex(pc) for pc in members], roi_count=n,
                                         early_input_capture=site.get("early_input_capture", False)))
            fused.write_text("\n".join(lines) + "\n")
            fused_files.append(fused)
        elf, image, labels = link(fused_files, startup, directory / "spike")
        log = directory / "spike.log"
        subprocess.run([args.spike, "--isa=rv32im_zicntr", "-m16", f"--extlib={args.extension}",
                        "--extension=aes_capture", "--log-commits", f"--log={log}", elf],
                       check=True, timeout=120)
        result = verify_log(log, image, labels, {labels[k]: n for k, n in expected.items()})
        require(result["roi_retired"] == stock["stock_cpu"]["instret"] - 2 * result["roi_custom"],
                "Retirements differ from the matched stock replacement count")
        for site in source_sites:
            site["firmware_pc"] = hex(labels[site["label"]])
        results[role] = {**result, "spike_flat_sha256": sha256(image).hexdigest(),
                         "sites": sorted(source_sites, key=lambda site: site["firmware_pc"])}
    before, after = results["current"], results["capture"]
    require((before["roi_custom"], after["roi_custom"]) == (146016, 210912)
            and before["roi_retired"] - after["roi_retired"] == 129792
            and before["output_sha256"] == after["output_sha256"], "AES transfer result differs")
    archive = json.loads((ROOT / f"hw/engine/results/builds/{BUILD}.json").read_bytes())
    measured = archive["programs"]["nettle-aes"]
    require(measured["verified"] and measured["instret"] == before["roi_retired"], "Archive control differs")
    return dict(program=stock["program"], physical_core=BUILD, stock=stock, firmware=results,
                archived_current_hardware=dict(integrated_lut4_delta=archive["luts"]["delta"],
                                               median_mhz=archive["fmax_mhz"]["median"], cycles=measured["cycles"]),
                spike_sha256=file_digest(args.spike), compiler_sha256=file_digest(Path(prefix + "gcc")),
                extension_source_sha256=file_digest(Path(__file__).with_name("aes_capture_spike.cc")),
                integrated_early_capture_cycles=None, new_hardware_builds=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("work", "stock", "cross", "spike", "extension"):
        parser.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    print(json.dumps(audit(parser.parse_args()), indent=2, allow_nan=False))
