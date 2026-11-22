"""Authenticate the frozen joint CRC32 firmware ELFs or independently check frequency in Spike."""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from crc32_software_baseline import ROOT, check_trace, reference_indices, require, run, sha, symbols
from src.tracing import COMMIT, REGISTER_VALUE

SOFTWARE = ROOT / "results/cpu-node-pace/software"
FIRMWARE = ROOT / "generated/pace-tools/crc32-joint-firmware"
SPEC = SOFTWARE / "crc32-joint-hardware-spec.json"
ROLES = ("stock", "frequency", "cycle_first")
COUNTERS = ("tohost", "instret_start", "instret_stop")


def read(path):
    return json.loads(path.read_text())


def authenticate(path, role, spec, firmware, prefix, work):
    source = spec["firmware"][role]
    expected = source["firmware_sha256"]
    flat = work / (role + ".bin")
    run(prefix + "objcopy", "-O", "binary", path, flat)
    payload = flat.read_bytes()
    require(len(payload) == source["bytes"] and sha(payload) == expected
            and payload == (firmware / (expected + ".bin")).read_bytes()
            and payload[8:12] == bytes.fromhex("13000000"), f"Invalid frozen hardware startup image for {role}")
    table, _ = symbols(path, prefix)
    require(table["instret_start"] != table["instret_stop"], "Duplicate timer symbols")
    return dict(firmware_sha256=expected, elf_sha256=sha(path.read_bytes()),
                symbols={name: table[name] for name in COUNTERS}), table, payload


def export_symbols(args, spec, work):
    sources = dict(stock=args.stock_elf, frequency=args.frequency_elf, cycle_first=args.cycle_first_elf)
    result = {}
    for role, source in sources.items():
        record, _, _ = authenticate(source, role, spec, args.firmware, args.prefix, work)
        record["reproduction"] = (
            "Run invariant_multiply.py with the pinned joint stock image and use its core-custom.elf."
            if role == "cycle_first" else
            "Run crc32_software_baseline.py with --firmware-elf-output for stock."
            if role == "stock" else
            "Run crc32_software_baseline.py with --candidate-formula 'add(in0,slli(andi(in1,255),2))' and --candidate-elf-output."
        )
        result[role] = record
    for role, source in sources.items():
        dest = args.firmware / (result[role]["firmware_sha256"] + ".elf")
        if source.resolve() != dest.resolve():
            shutil.copyfile(source, dest)
    return result


def check_custom(trace, table, pc, word, expected_checksum):
    counts = Counter()
    regs, markers, checksums = {0: 0}, [], []
    phase = {0: "warmup", 1: "timed", 2: "after"}
    with trace.open() as stream:
        for line in stream:
            match = COMMIT.match(line)
            if not match:
                require(not line.startswith("core"), "Unrecognized Spike commit")
                continue
            address, raw, effects = match.groups()
            address, insn = int(address, 16), int(raw, 16)
            writes = {int(reg): int(val, 16) for reg, val in REGISTER_VALUE.findall(effects)}
            if insn & 0xfffff07f == 0xc0202073:
                markers.append(writes[(insn >> 7) & 31])
            if address == table["verify_benchmark"]:
                checksums.append(regs[10])
            if insn & 0x7f == 0x0b:
                require(address == pc and insn == word, "Unexpected custom instruction")
                rd, rs1, rs2 = (insn >> 7) & 31, (insn >> 15) & 31, (insn >> 20) & 31
                # The logged write must equal the two pre-instruction register values modulo 2^32.
                require(writes.get(rd) == (regs[rs1] + 4 * (regs[rs2] % 256)) % (1 << 32),
                        "Incorrect custom destination value")
                counts[phase[len(markers)]] += 1
            regs.update((reg, value) for reg, value in writes.items() if reg)
    require(len(markers) == 2 and checksums == [expected_checksum], "Missing ROI or benchmark checksum")
    return dict(spike_roi_markers=markers, computed_checksum=checksums[0], checked_custom_counts={k: counts[k] for k in phase.values()})


def verify_frequency(args, spec, work):
    role = "frequency"
    record, table, original = authenticate(args.frequency_elf, role, spec, args.firmware, args.prefix, work)
    baseline = read(SOFTWARE / "crc32-joint.json")
    placement = read(SOFTWARE / "crc32-joint-placement.json")
    stock = baseline["measurements"]["joint"]
    require(sha(args.spike.read_bytes()) == baseline["spike_sha256"], "Unpinned Spike")
    candidate, = [r for r in placement["candidates"] if r["formula"] == spec["firmware"][role]["singleton"]]
    text = work / "text.bin"
    run(args.prefix + "objcopy", "--dump-section", f".text={text}", args.frequency_elf, work / "copied.elf")
    raw = text.read_bytes()
    require(len(raw) % 4 == 0 and raw == original[:len(raw)], "Unexpected firmware text layout")
    custom, = [(offset, word) for offset in range(0, len(raw), 4)
               if (word := int.from_bytes(raw[offset:offset + 4], "little")) & 0x7f == 0x0b]
    offset, word = custom
    pc = table["_start"] + offset
    require(word & 0xfe00707f == 0x0400000b and (word >> 7) & 31 != 0, "Unexpected frequency encoding")
    text.write_bytes(raw[:8] + bytes.fromhex("73905230") + raw[12:])
    spike_elf, spike_flat = work / "frequency-spike.elf", work / "frequency-spike.bin"
    run(args.prefix + "objcopy", "--update-section", f".text={text}", args.frequency_elf, spike_elf)
    run(args.prefix + "objcopy", "-O", "binary", spike_elf, spike_flat)
    require(spike_flat.read_bytes() == original[:8] + bytes.fromhex("73905230") + original[12:],
            "Spike ELF differs beyond the startup word")
    spike_symbols, _ = symbols(spike_elf, args.prefix)
    require(spike_symbols == table, "Spike ELF changed linked symbols")
    trace = work / "spike.log"
    run(args.spike, "--isa=rv32im_zicntr", "-m16", "--extlib=" + str(args.extension.resolve()),
        "--extension=crc32_frequency", "--log-commits", "--log=" + str(trace), spike_elf)
    expected = reference_indices()
    with trace.open("rb") as stream:
        stream_check = check_trace(stream, table["crc_32_tab"], expected)
    require(stream_check["matches_reference_stream"]
            and stream_check["ordered_table_indices_sha256"] == stock["ordered_table_indices_sha256"]
            and stream_check["table_reads"] == stock["table_reads"], "Timed table work differs from joint stock")
    observed = check_custom(trace, table, pc, word, spec["expected_benchmark_value"])
    require(observed["checked_custom_counts"]["timed"] == sum(s["runs"] for s in candidate["sites"])
            and stock["spike_instret"] - stream_check["spike_instret"] == candidate["placed_saved"],
            "Custom occurrences or retirements differ from matched stock")
    return dict(
        **record, formula=candidate["formula"], custom_pc=hex(pc), custom_word=hex(word), **observed, **stream_check,
        spike_exit_status=0, stock_instret=stock["spike_instret"], retired_reduction=candidate["placed_saved"],
        spike_sha256=baseline["spike_sha256"], spike_flat_sha256=sha(spike_flat.read_bytes()),
        extension_sha256=sha(args.extension.read_bytes()),
        extension_source_sha256=sha(Path(__file__).with_name("crc32_frequency_spike.cc").read_bytes()),
        scope="Functional Spike run on the frozen frequency firmware with its single Spike startup word. "
              "Verifies logged custom writes, timed table indices, and the checksum passed to the benchmark verifier.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("symbols")
    validate = sub.add_parser("frequency")
    for cmd in (export, validate):
        cmd.add_argument("--prefix", required=True)
        cmd.add_argument("--firmware", type=Path, default=FIRMWARE)
        cmd.add_argument("--frequency-elf", type=Path, required=True)
    for field in ("stock-elf", "cycle-first-elf"):
        export.add_argument("--" + field, type=Path, required=True)
    for field in ("spike", "extension"):
        validate.add_argument("--" + field, type=Path, required=True)
    args = parser.parse_args()
    spec = read(SPEC)
    with TemporaryDirectory(prefix="isaforge-crc32-preflight-") as directory:
        work = Path(directory)
        result = export_symbols(args, spec, work) if args.action == "symbols" else verify_frequency(args, spec, work)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
