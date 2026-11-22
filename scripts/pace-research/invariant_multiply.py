"""Qualify one invariant-operand multiply replacement on the pinned CRC32 firmware."""

import argparse
from hashlib import sha256
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from hw.engine.asmscan import ABI
from hw.engine.cycle_cost import instruction_cycles
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import evaluate_formula
from tracing import BRANCHES, COMMIT, REGISTER_VALUE, decode

CRC = ROOT / "results/cpu-node-pace/software/crc32-joint.json"
CORE = ROOT / "hw/engine/results/builds/8157fa297620.json"
BASE = 0x80000000
MASK = 0xffffffff
CONST = 1103515245
RET = 0x00008067
BRANCH = set(BRANCHES.values())
MEMSET_SHA = "9e44be46b0fc8d89513c2d3382b9d0fe23ad571b35572b41ab32ceeb9c7be7f4"
SPIKE_ISA = "rv32im_zicntr"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def run(*args, timeout=30):
    return subprocess.check_output(args, cwd=ROOT, timeout=timeout)


def guard_entry(words, start, end, indirect_targets):
    """Reject any statically enumerated entry that bypasses the entry instruction."""
    entries = []
    for pc, word in words.items():
        if start <= pc < end:
            continue
        op, _, _, _, offset = decode(word)
        targets = (pc + offset,) if op in BRANCH or op == "jal" else indirect_targets.get(pc, ())
        require(not any(start < target < end for target in targets), "External transfer targets the protected interior")
        if start in targets:
            entries.append(pc)
    if start - 4 in words:
        previous = words[start - 4]
        require(previous == RET or decode(previous)[:2] == ("jal", 0),
                "External code can fall through into the function")
    return sorted(entries)


def prove(words, start, end, constant, *, indirect_targets=None):
    """Validate a straight-line entered leaf with one conditional backedge.

    The caller must authenticate the full executable and any supplied indirect
    targets. RET relies on normal ABI return-address behavior.
    """
    decoded = {pc: decode(word) for pc, word in words.items()}
    body = range(start, end, 4)
    require(start < end and start % 4 == end % 4 == 0
            and all(pc in decoded for pc in body) and words[end - 4] == RET,
            "Expected a contiguous leaf ending in a conventional return")
    controls = BRANCH | {"jal", "jalr", "unknown"}
    branches = [pc for pc in body if decoded[pc][0] in BRANCH]
    require(len(branches) == 1, "Expected one branch")
    latch, = branches
    header = latch + decoded[latch][-1]
    require(start < header < latch < end - 4 and header % 4 == 0
            and all(decoded[pc][0] not in controls for pc in body if pc not in (latch, end - 4))
            and all(decoded[pc][1] != 1 for pc in body),
            "Loop is not single-backedge straight-line leaf code")

    known_indirect = indirect_targets or {}
    for pc, (op, _, _, _, offset) in decoded.items():
        if start <= pc < end:
            continue
        if op in BRANCH or op == "jal":
            require(pc + offset in decoded, "Direct transfer exits verified text")
        elif op == "jalr" and words[pc] != RET:
            require(pc in known_indirect, "Uncertified computed transfer")
        else:
            # The only supported system operations are the pinned startup and
            # instret markers. Trap entry is configured by authenticated startup.
            word = words[pc]
            require(op != "unknown" or word & 0xfffff07f == 0xc0202073
                    or (pc == BASE + 8 and word == 0x30529073), "Unknown executable word")
    outside_entries = guard_entry(words, start, end, known_indirect)

    loop = range(header, latch, 4)
    multiplies = [pc for pc in loop if decoded[pc][0] == "mul"]
    require(len(multiplies) == 1, "Expected exactly one scalar multiply")
    pc, = multiplies
    _, rd, rs1, rs2, _ = decoded[pc]
    require(rd and rs1 and rs2 and rs1 != rs2, "Unsupported multiply register aliases")

    bindings = []
    for reg, variable in ((rs1, rs2), (rs2, rs1)):
        if any(decoded[pos][1] == reg for pos in loop):
            continue
        writers = [pos for pos in range(start, header, 4) if decoded[pos][1] == reg]
        if len(writers) < 2:
            continue
        high, low = writers[-2:]
        op, _, _, _, upper = decoded[high]
        add, _, source, _, lower = decoded[low]
        if op == "lui" and add == "addi" and source == reg and (upper + lower) & MASK == constant:
            bindings.append((reg, variable, high, low))
    require(len(bindings) == 1, "No unique preserved LUI/ADDI constant operand")
    const_reg, variable, high, low = bindings[0]
    return {
        "entry": start, "end": end, "header": header, "backedge": latch,
        "external_direct_entries": sorted(outside_entries),
        "multiply_pc": pc, "rd": rd, "variable_reg": variable, "constant_reg": const_reg,
        "constant_writers": [high, low], "constant": constant,
    }


def linked_words(elf, prefix, expected):
    sections = run(prefix + "objdump", "-h", elf).decode()
    size, base = (int(value, 16) for value in re.search(
        r"^\s*0\s+\.text\s+([\da-f]+)\s+([\da-f]+)", sections, re.MULTILINE).groups())
    require(base == BASE and size % 4 == 0 and sections.count("CODE") == 1,
            "Expected one aligned executable section")
    symbols = {}
    for line in run(prefix + "nm", "-S", elf).decode().splitlines():
        fields = line.split()
        if len(fields) == 4:
            address, length, kind, name = fields
            symbols[name] = int(address, 16), int(length, 16), kind
    start, length, kind = symbols["crc32pseudo"]
    require(kind == "T" and not any(t in "tT" and start < at < start + length
                                    for at, _, t in symbols.values()), "Unexpected interior function symbol")
    memset, n, _ = symbols["memset"]
    require(digest(expected[memset - base:memset - base + n]) == MEMSET_SHA,
            "Uncertified linked memset dispatch")
    # In this exact memset, t1=15. The first index is (15-a2) for a2 in 0..15,
    # constrained by the entry guard or mask. The second is (a4 & 15), 1..15.
    # Both dispatch only into memset's straight run of stores and its return.
    indirect = {memset + 0x54: range(memset + 0x58, memset + 0x98, 4),
                memset + 0xc0: range(memset + 0x58, memset + 0x94, 4)}
    words = {base + off: int.from_bytes(expected[off:off + 4], "little") for off in range(0, size, 4)}
    dispatch_entries = guard_entry(words, memset, memset + n, indirect)
    return words, start, start + length, indirect, dispatch_entries


def compare_logs(stock, custom, proof, stock_word, custom_word, expected_count, expected_instret):
    regs = [0] * 32
    counts_by_phase = [0, 0, 0]
    markers = []
    marker_indices = []
    commits = 0
    pc = proof["multiply_pc"]
    rd, variable, materialized = (proof[key] for key in ("rd", "variable_reg", "constant_reg"))
    with stock.open() as original, custom.open() as patched:
        for commits, (before, after) in enumerate(zip_longest(original, patched), 1):
            b, a = COMMIT.match(before or ""), COMMIT.match(after or "")
            require(b is not None and a is not None, "Unexpected commit format or unequal complete traces")
            address, old, writes = b.groups()
            new_address, new, new_writes = a.groups()
            require(address == new_address and writes == new_writes, "Program PCs or architectural effects differ")
            address, old, new = int(address, 16), int(old, 16), int(new, 16)
            changes = {int(reg): int(value, 16) & MASK for reg, value in REGISTER_VALUE.findall(writes)}
            if old & 0xfffff07f == 0xc0202073:
                markers.append(changes[(old >> 7) & 31])
                marker_indices.append(commits)
                require(len(markers) <= 2, "Unexpected additional retire-window marker")
            if address == pc:
                require(old == stock_word and new == custom_word and regs[materialized] == CONST
                        and changes.get(rd) == regs[variable] * CONST & MASK,
                        "Multiply operand or modular result differs")
                counts_by_phase[len(markers)] += 1
            else:
                require(old == new, "Unexpected instruction replacement")
            for reg, value in changes.items():
                if reg:
                    regs[reg] = value
    require(len(markers) == 2
            and marker_indices[1] - marker_indices[0] == markers[1] - markers[0] == expected_instret
            and counts_by_phase[1] == expected_count, "Spike retire window or replacement count differs")
    return {"total_replacements": sum(counts_by_phase), "replacements_before_window": counts_by_phase[0],
            "window_replacements": counts_by_phase[1], "replacements_after_window": counts_by_phase[2],
            "complete_commits_compared": commits,
            "retire_marker_commit_indices": marker_indices, "retire_marker_counters": markers,
            "window_retired_instructions": expected_instret,
            "complete_architectural_commit_effects_match": True}


def qualify(args):
    receipt = json.loads(CRC.read_text())
    baseline = receipt["measurements"]["joint"]
    core = json.loads(CORE.read_text())
    slot, = core["slots"]
    formula = slot["formula"]
    tree = parse_formula(formula)
    require(core["id"] == CORE.stem and core["priority"] == [formula] and not core["problems"]
            and core["programs"]["crc32"]["verified"]
            and tree.value == "mul" and tree.children[0].value == "in0"
            and tree.children[1].canonical() == "addi(lui(1103515648),-403)"
            and evaluate_formula(formula, 1, 0) & MASK == CONST
            and (slot["funct3"], slot["funct7"]) == (0, 2), "Frozen core encoding or constant changed")
    prefix, work = args.prefix, args.work
    cc = prefix + "gcc"
    require(digest(Path(cc).read_bytes()) == receipt["compiler_sha256"]
            and digest(args.spike.read_bytes()) == receipt["spike_sha256"], "Pinned compiler or Spike differs")
    sources = [ROOT / "benchmarks/embench-hooks.c", args.embench / "support/main.c",
               args.embench / "support/beebsc.c", args.embench / "src/crc32/crc_32.c"]
    joined = work / "joint.c"
    joined.write_text('#include "beebsc.c"\n#include "crc_32.c"\n')
    for path in [*sources, joined]:
        require(digest(path.read_bytes()) == receipt["source_sha256"][path.name], f"Source differs: {path.name}")
    flags = [*receipt["flags"], "-I", args.embench / "support", "-I", sources[-1].parent]
    asm = work / "joint.s"
    run(cc, *flags, "-S", joined, "-o", asm)
    spike_startup = ROOT / "src/spike-setup/startup.S"

    def link(source, name, startup=spike_startup):
        elf, flat = work / f"{name}.elf", work / f"{name}.bin"
        run(cc, *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld", startup,
            *sources[:2], source, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, flat)
        return elf, flat.read_bytes()

    elf, original = link(asm, "stock")
    retained = args.stock_image.read_bytes()
    require(digest(retained) == baseline["flat_sha256"] and digest(original) == baseline["spike_flat_sha256"]
            and retained[8:12] == bytes.fromhex("13000000") and original[8:12] == bytes.fromhex("73905230")
            and retained[:8] + retained[12:] == original[:8] + original[12:],
            "Rebuilt stock does not match the verified joint image")
    words, start, end, indirect, dispatch_entries = linked_words(elf, prefix, original)
    proof = prove(words, start, end, CONST, indirect_targets=indirect)
    pc = proof["multiply_pc"]
    _, rd, rs1, rs2, _ = decode(words[pc])
    variable = proof["variable_reg"]
    replacement = (slot["funct7"] << 25) | (variable << 15) | (slot["funct3"] << 12) | (rd << 7) | 0x0b
    old_line = f"\tmul\t{ABI[rd]},{ABI[rs1]},{ABI[rs2]}\n"
    new_line = f"\t.insn r 0x0b, {slot['funct3']}, {slot['funct7']}, {ABI[rd]}, {ABI[variable]}, zero\n"
    text = asm.read_text()
    require(text.count(old_line) == 1, "Source multiply line is ambiguous")
    patched = work / "joint-custom.s"
    patched.write_text(text.replace(old_line, new_line))
    custom, flat = link(patched, "custom")
    index = pc - BASE
    require(flat == original[:index] + replacement.to_bytes(4, "little") + original[index + 4:],
            "Reassembled firmware changed outside the single approved word")
    _, core_image = link(patched, "core-custom", ROOT / "hw/sw/startup.S")
    require(core_image == retained[:index] + replacement.to_bytes(4, "little") + retained[index + 4:],
            "PicoRV32 link changed outside the single approved word")

    expected = baseline["multiply_pc_counts"]
    require(list(expected) == [hex(pc)], "Proven multiply differs from the measured hot site")
    logs = [work / "stock.log", work / "custom.log"]
    for binary, log, options in zip((elf, custom), logs,
                                    ([], ["--extlib=" + str(args.extension), "--extension=crc32_constmul"])):
        run(args.spike, "--isa=" + SPIKE_ISA, "-m16", "--log-commits", "--log=" + str(log),
            *options, binary, timeout=150)
    checked = compare_logs(*logs, proof, words[pc], replacement, expected[hex(pc)], baseline["spike_instret"])
    stock_cost = instruction_cycles(parse_formula("mul(in0,in1)"))
    custom_cost = 5  # Fused-instruction charge in cycles_per_fusion.
    saved = (stock_cost - custom_cost) * checked["window_replacements"]
    cycles = baseline["window_cycles"]
    return {
        "schema": "isaforge.crc32_loop_invariant_constmul.v1",
        "scope": "Pinned linked RV32IM firmware under conventional return-address behavior, with no "
                 "out-of-image entries or self-modifying code. The leaf CFG and authenticated memset "
                 "dispatch exclude alternate entries. Spike functional execution only.",
        "joint_baseline_receipt_sha256": digest(CRC.read_bytes()), "core": CORE.stem, "formula": formula,
        "historical_original_firmware_lut4_delta": core["luts"]["delta"],
        "stock_flat_sha256": digest(retained), "spike_stock_flat_sha256": digest(original),
        "spike_custom_flat_sha256": digest(flat), "spike_sha256": receipt["spike_sha256"], "spike_isa": SPIKE_ISA,
        "core_custom_flat_sha256": digest(core_image),
        "extension_sha256": digest(args.extension.read_bytes()),
        "extension_source_sha256": digest(Path(__file__).with_name("crc32_constmul_spike.cc").read_bytes()),
        "proof": proof, "certified_memset_dispatch_sha256": MEMSET_SHA,
        "certified_memset_external_entries": dispatch_entries,
        "stock_instruction": f"0x{words[pc]:08x}", "custom_instruction": f"0x{replacement:08x}",
        "changed_instruction_words": 1, **checked, "retired_instruction_reduction": 0,
        "benchmark_exit_statuses": [0, 0], "measured_joint_stock_cycles": cycles,
        "stock_mul_cycle_charge": stock_cost, "custom_instruction_cycle_charge": custom_cost,
        "estimated_cycles_saved": saved, "estimated_stock_clock_speedup_over_joint_stock": cycles / (cycles - saved),
        "break_even_clock_ratio_over_joint_stock": (cycles - saved) / cycles,
        "new_hardware_builds": 0, "new_custom_hardware_measurements": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    for name in ("embench", "stock-image", "spike", "extension", "work"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    require(len(os.sched_getaffinity(0)) == 1, "Pin the entire run to one allocated CPU")
    args.work.mkdir()
    print(json.dumps(qualify(args), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
