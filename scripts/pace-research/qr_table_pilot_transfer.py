"""Qualify the original QR pilot instruction on the verified triangular-table firmware."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
from struct import iter_unpack, pack, unpack_from
import subprocess
import tarfile

from aha_bound_firmware import FLAGS, ROOT, require, run, symbols, verify_assembly_tools
from edn_fir_trace import RDINSTRET, RDINSTRET_MASK
from edn_narrow_execution import COMMIT, REG, file_digest, pico_startup
from hw.engine.asmscan import ABI
from hw.engine.cycle_cost import shift_steps
from hw.engine.rewrite import rewrite, write
from qr_triangular_table import LINK, NATIVE, POINTERS, SOURCES, STUDY, SUPPORT, snapshots
from stock_double import BASE, linked_layout

CORE = "85c5c0cc1dbc"
FORMULA = "andi(sra(in0,in1),1)"
MATCH, MASK = 0x0400000b, 0xfe00707f
OUT = STUDY / "build-acquisition"
PILOT_PATH = f"work/generated/hw/engine/{CORE}"
PILOT_SCRATCH = Path("/tmp/isaforge-native-7180501-tiqz0V")
PLUGIN = Path(__file__).with_name("qr_pilot_bit_spike.cc")


def input_data():
    evidence = NATIVE / "evidence.tar.gz"
    evidence_hash = file_digest(evidence)
    require(evidence_hash == "34f10bc96e00e7a09cfbdd5ab1b33ec5f795dc3ec1ce66c938453796a319d950",
            "Original QR evidence archive differs")
    stock = json.loads((NATIVE / "stock.json").read_bytes())
    pilot = json.loads((NATIVE / f"{CORE}.json").read_bytes())
    with tarfile.open(evidence, "r:gz") as stream:
        names = stream.getnames()
        manifest = json.load(stream.extractfile(f"{PILOT_PATH}/manifest.json"))
        report = json.load(stream.extractfile(f"{PILOT_PATH}/results.json"))
    slot, = manifest["slots"]
    require(manifest["id"] == report["id"] == pilot["build"] == CORE and report["slots"] == [slot]
            and (slot["slot"], slot["funct7"], slot["funct3"], slot["formula"], slot["size"]) == (0, 2, 0, FORMULA, 2)
            and report["programs"]["qrduino"]["verified"] and pilot["verified"], "Wrong original core manifest or verdict")
    candidate_clock = median(pilot["fmax_mhz"].values())
    stock_clock = median(stock["stock_clock_mhz"].values())
    require(set(pilot["fmax_mhz"]) == set(stock["stock_clock_mhz"]) == set(map(str, range(1, 11)))
            and stock_clock == stock["stock_median_mhz"] and pilot["luts"]["delta"] == report["luts"]["delta"] == 73
            and report["programs"]["qrduino"]["cycles"] == pilot["row"]["candidate_cycles"]
            and report["programs"]["qrduino"]["instret_saved"] == pilot["instret_saved"], "Wrong original core timing")
    return manifest, pilot, stock_clock, candidate_clock, {
        "archived_simulator_path": str(PILOT_SCRATCH / PILOT_PATH / "sim/Vcore_top"),
        "archived_job_local_directory_available": PILOT_SCRATCH.exists(),
        "simulator_binaries_in_archived_evidence": [name for name in names if Path(name).name == "Vcore_top"],
        "evidence_archive_sha256": evidence_hash,
    }


def emit(table, work, cross, manifest, stock_flat):
    prefix = str(cross / "riscv-none-elf-")
    flags = [*FLAGS, "-I", str(SUPPORT)]
    clean = {"PATH": str(cross) + ":/usr/bin:/bin", "LC_ALL": "C"}

    def gcc(*args):
        subprocess.run([prefix + "gcc", *flags, *args], cwd=table, env=clean, check=True, timeout=60)

    files = []
    for src in SOURCES:
        path = work / (src.stem + ".s")
        gcc("-S", src, "-o", path)
        files.append(str(path))
    sites, edits, _ = rewrite(files, manifest, str(work), prefix, FLAGS)
    fused = [site for site in sites if site["status"] == "fused"]
    for file in files:
        write(file, work, edits)
        indices = iter(sorted((s for s in fused if s["file"] == Path(file).name), key=lambda s: s["placed_line"]))
        path = work / (Path(file).stem + ".fused.s")
        annotated = []
        for line in path.read_text().splitlines(keepends=True):
            if line.lstrip().startswith(".insn r"):
                site = next(indices)
                require(line.strip().startswith(site["fused"] + "\t# fused:"), "Custom assembly text differs")
                annotated.append(f"qr_custom_{site['id']}:\n")
            annotated.append(line)
        require(next(indices, None) is None, "Missing custom assembly word")
        path.write_text("".join(annotated))

    def link(role):
        elf = work / f"{role}.elf"
        gcc("-nostartfiles", "-T", LINK, table / "spike-startup.o",
            *[work / (Path(f).stem + f".{role}.s") for f in files], "-lm", "-o", elf)
        flat = elf.with_suffix(".bin")
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        return elf, flat.read_bytes()

    marked, flat = link("marked")
    require(flat == stock_flat, "Marked stock bytes differ from verified QR table image")
    marked_symbols, _ = symbols(marked, prefix)
    elf, custom_flat = link("fused")
    linked, _ = symbols(elf, prefix)
    layout, markers = linked_layout(elf, prefix + "readelf")
    expected = {}
    for site in fused:
        site["stock_pc"] = [marked_symbols[label] for label in site["labels"]]
        site["custom_pc"] = linked[f"qr_custom_{site['id']}"]
        d, a, b = site["fused"].removeprefix(".insn r 0x0b, 0, 2, ").split(", ")
        word = MATCH | ABI.index(d) << 7 | ABI.index(a) << 15 | ABI.index(b) << 20
        expected[site["custom_pc"]] = word
        site["custom_word"] = hex(word)
        first, second = (unpack_from("<I", flat, pc - BASE)[0] for pc in site["stock_pc"])
        require(first & MASK == 0x40005033 and second & 0xfff0707f == 0x00107013
                and (first >> 7) & 31 == (second >> 15) & 31, "Original site is not assigned SRA then ANDI")
    words = {BASE + 4*i: word for i, (word,) in enumerate(iter_unpack("<I", custom_flat[:layout["size"]]))
             if word & 0x7f == 0x0b}
    require(words == expected, "Linked custom encodings or placements differ")
    size_names = {*POINTERS, "WD", "WDB", "heap", "freeframe", "qr_triangular"}
    records = {}
    for line in run(prefix + "nm", "-S", elf).decode().splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[-1] in size_names:
            addr, size, kind, name = fields
            records[name] = (int(addr, 16), int(size, 16), kind)
    (work / "fused-pico.bin").write_bytes(pico_startup(custom_flat))
    return elf, markers, records, fused


def trace_operands(log, sites, custom):
    starts = {s["stock_pc"][0]: s["id"] for s in sites}
    ends = {s["stock_pc"][1]: s["id"] for s in sites}
    replacements = {s["custom_pc"]: s["id"] for s in sites}
    first_members = replacements if custom else starts
    regs = [0] * 32
    pending, records = {}, []
    static, shifts = Counter(), Counter()
    markers = 0
    with log.open("rb") as stream:
        for line in stream:
            rec = COMMIT.fullmatch(line)
            require(rec is not None, "Malformed Spike commit")
            _, address, encoding, effects = rec.groups()
            pc, word = int(address, 16), int(encoding, 16)
            writes = {int(reg): int(value, 16) for reg, value in REG.findall(effects)}
            if word & RDINSTRET_MASK == RDINSTRET:
                markers += 1
            if pc in first_members:
                site = first_members[pc]
                x, y = regs[(word >> 15) & 31], regs[(word >> 20) & 31]
                signed = x if x < 0x80000000 else x - 0x100000000
                bit = (signed >> (y & 31)) & 1
                if custom:
                    require(word & MASK == MATCH, "Unexpected custom opcode")
                    writes_rd = writes[(word >> 7) & 31]
                    require(writes_rd == bit, "Wrong custom result in Spike")
                    records.append((site, markers, x, y, bit))
                else:
                    require(site not in pending, "Original shift without previous AND completion")
                    pending[site] = (markers, x, y, bit)
            if not custom and pc in ends:
                site = ends[pc]
                old_markers, x, y, bit = pending.pop(site)
                require(old_markers == markers and writes[(word >> 7) & 31] == bit, "Wrong original bit result")
                records.append((site, markers, x, y, bit))
            for reg, value in writes.items():
                if reg:
                    regs[reg] = value
    require(not pending and markers == 2, "Incomplete pair or ROI markers")
    for site, phase, _, y, _ in records:
        static[site, phase] += 1
        if phase == 1:
            shifts[y & 31] += 1
    digest = sha256()
    for site, phase, x, y, bit in records:
        digest.update(site.encode() + b"\0" + pack("<4I", phase, x, y, bit))
    return digest.hexdigest(), static, shifts


def replay(args):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Use one CPU and empty scratch")
    verify_assembly_tools(args.cross)
    qualification = json.loads((OUT / "qr-triangular-table.json").read_bytes())
    ref = qualification["firmware"]["table"]
    require(file_digest(args.spike) == qualification["spike_sha256"], "Wrong Spike executable")
    table = args.table
    stock_flat = (table / "spike.bin").read_bytes()
    raw = (table / "pico.pcs").read_bytes()
    stock_log = table / "spike.log"
    require(sha256(stock_flat).hexdigest() == ref["spike_flat_sha256"]
            and sha256(pico_startup(stock_flat)).hexdigest() == ref["pico_flat_sha256"]
            and sha256(raw).hexdigest() == ref["spike"]["ordered_timed_pc_sha256"]
            and file_digest(stock_log) == ref["spike"]["commits_sha256"], "Untrusted table firmware or trace")
    manifest, original, stock_clock, routed_clock, availability = input_data()
    elf, markers, records, sites = emit(table, args.work, args.cross, manifest, stock_flat)
    hits = Counter(pc for (pc,) in iter_unpack("<I", raw))
    for s in sites:
        require(len({hits[pc] for pc in s["stock_pc"]}) == 1, "Original site member hit counts differ")
        s["timed_executions"] = hits[s["stock_pc"][0]]
    plugin = args.work / "qr_pilot_bit.so"
    source = args.spike_source
    run(args.cxx, "-std=c++20", "-O2", "-shared", "-fPIC", "-iquote", args.spike.parent,
        "-iquote", source / "riscv", "-iquote", source, "-iquote", source / "softfloat",
        "-iquote", source / "disasm", PLUGIN, "-o", plugin)
    log = args.work / "fused.log"
    run(args.spike, "--isa=rv32im_zicntr", "-m16", "--log-commits", f"--log={log}",
        f"--extlib={plugin}", "--extension=qr_pilot_bit", elf)
    stock_hash, stock_counts, shifts = trace_operands(stock_log, sites, False)
    custom_hash, custom_counts, custom_shifts = trace_operands(log, sites, True)
    require((stock_hash, stock_counts, shifts) == (custom_hash, custom_counts, custom_shifts),
            "Original and custom ordered operands, results or counts differ")
    require(all(s["timed_executions"] == custom_counts[s["id"], 1] for s in sites), "Custom execution count differs")
    trace = snapshots(log, markers, records)
    replaced = sum(shifts.values())
    require(trace["full_frame_snapshots"] == ref["spike"]["full_frame_snapshots"]
            and trace["table_loads"] == ref["spike"]["table_loads"]
            and {str(i): count for i, count in trace["timed_table_indices"].items()} == ref["spike"]["timed_table_indices"]
            and trace["instret"] + replaced == ref["stock_cpu"]["instret"], "Output, lookup or retirement parity fails")
    # Published ordinary instruction timing and original pilot microtested custom service.
    service = original["micro"]["cycles_per_insn"][FORMULA]
    inferred_saved = sum(n * (4 + shift_steps(amount) + 3 - service) for amount, n in shifts.items())
    stock_cycles = ref["stock_cpu"]["window_cycles"]
    inferred_cycles = stock_cycles - inferred_saved
    return {
        "schema": "isaforge.qr_table_pilot_transfer.v1", "core": CORE, "formula": FORMULA,
        "original_pilot_simulator": availability,
        "scope": "Same frozen instruction and ordinary placement. Spike functional and operand evidence only.",
        "firmware": {"stock_pico_sha256": ref["pico_flat_sha256"], "stock_spike_commit_sha256": ref["spike"]["commits_sha256"],
                     "custom_pico_sha256": file_digest(args.work / "fused-pico.bin"), "custom_spike_elf_sha256": file_digest(elf),
                     "custom_spike_commit_sha256": trace["commits_sha256"], "extension_source_sha256": file_digest(PLUGIN)},
        "placement": [{"id": s["id"], "file": s["file"], "function": s["function"], "source_lines": s["lines"],
                       "stock_pc": [hex(pc) for pc in s["stock_pc"]], "custom_pc": hex(s["custom_pc"]),
                       "custom_word": s["custom_word"], "timed_executions": s["timed_executions"],
                       "warmup_executions": custom_counts[s["id"], 0]} for s in sites],
        "verified_spike_exit_word": trace["exit_word"], "full_frame_buffers_equal": True,
        "common_ordered_fusion_operands_and_results_sha256": custom_hash,
        "unchanged_table_lookups": trace["table_loads"], "timed_shift_count": replaced,
        "timed_shift_amount_histogram": dict(sorted(shifts.items())),
        "stock_timed_retirements": ref["stock_cpu"]["instret"], "custom_timed_retirements": trace["instret"],
        "measured_table_stock_cycles": stock_cycles, "measured_original_pilot_candidate_cycles": original["row"]["candidate_cycles"],
        "original_stock_median_mhz": stock_clock, "original_candidate_median_mhz": routed_clock,
        "archived_integrated_lut4_delta": original["luts"]["delta"], "archived_custom_service_cycles": service,
        "projected_cycles_saved_from_profile": inferred_saved, "projected_candidate_cycles": inferred_cycles,
        "projected_clock_adjusted_speedup_vs_table": stock_cycles / inferred_cycles * min(1, routed_clock / stock_clock),
        "measured_candidate_cycles_on_table_firmware": None, "measured_clock_adjusted_speedup_on_table_firmware": None,
        "new_candidate_hardware_simulations": 0, "new_hardware_builds": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("table", "work", "cross", "spike", "spike-source", "cxx"):
        parser.add_argument("--" + key, type=lambda v: Path(v).resolve(), required=True)
    print(json.dumps(replay(parser.parse_args()), indent=1, allow_nan=False))
