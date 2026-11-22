"""Test a pinned compiler translation-unit join on WikiSort stock firmware."""

import argparse
from array import array
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

from wikisort_after_software import ROOT, SOFTWARE, OBSERVER_PIN, check, digest, run, selection
from tracing import COMMIT, REGISTER_VALUE, decode

OUT = ROOT / "results/cpu-node-pace/software"
PROTOCOL = OUT / "wikisort-joint-protocol.json"
SPIKE_REF = ROOT / "results/cpu-node-pace/retained-crc32-execution.json"
STORE = re.compile(r"\bmem (0x[0-9a-f]+) (0x[0-9a-f]+)", re.I)
MASK = 0xffffffff
EXPECTED_CASES = ("TestingPathological", "TestingRandom", "TestingMostlyDescending", "TestingMostlyAscending",
                  "TestingAscending", "TestingDescending", "TestingEqual", "TestingJittered", "TestingMostlyEqual")
CONST = 1103515245


def labels(prefix, elf):
    result = {}
    for line in run(prefix + "nm", "-n", "-S", elf).decode().splitlines():
        fields = line.split()
        if len(fields) in (3, 4):
            result[fields[-1]] = (int(fields[0], 16), int(fields[1], 16) if len(fields) == 4 else 0)
    return result


def linked_words(prefix, elf):
    return {int(pc, 16): int(word, 16)
            for pc, word in re.findall(r"^\s*([\da-f]+):\s+([\da-f]{8})\s", run(prefix + "objdump", "-d", elf).decode(),
                                       re.MULTILINE)}


def trace_evidence(path, names, words):
    phases = [{key: [] for key in ("input_arrays", "output_arrays", "seed_writes", "case_order")}
              for _ in range(3)]
    compares = [sha256() for _ in phases]
    compare_counts = [0] * len(phases)
    multiplies = [Counter() for _ in phases]
    regs = [0] * 32
    markers, indices = [], []
    array, width = names["array1"]
    seed, seed_width = names["seed"]
    sort, size = names["WikiSort"]
    sort_returns = {pc for pc in range(sort, sort + size, 4) if words.get(pc) == 0x00008067}
    compare, _ = names["TestCompare"]
    test_cases = {names[name][0]: name for name in EXPECTED_CASES}
    check(width == 400 * 8 and seed_width == 4 and sort_returns, "Unexpected WikiSort layout")
    memory = bytearray(width)
    phase = 0
    with path.open() as trace:
        for index, line in enumerate(trace, 1):
            match = COMMIT.fullmatch(line.rstrip("\n"))
            check(match is not None, "Unexpected Spike record")
            address, raw, effects = match.groups()
            pc, word = int(address, 16), int(raw, 16)
            writes = {int(reg): int(value, 16) & MASK for reg, value in REGISTER_VALUE.findall(effects)}
            if word & 0xfffff07f == 0xc0202073:
                markers.append(writes[(word >> 7) & 31])
                indices.append(index)
                phase += 1
                check(phase <= 2, "Unexpected extra ROI marker")
            evidence = phases[phase]
            if pc == sort:
                evidence["input_arrays"].append(sha256(memory).hexdigest())
            if pc in sort_returns:
                evidence["output_arrays"].append(sha256(memory).hexdigest())
            if pc == compare:
                compare_counts[phase] += 1
                compares[phase].update(b"".join(regs[r].to_bytes(4, "little") for r in range(10, 14)))
            if pc in test_cases:
                evidence["case_order"].append(test_cases[pc])
            if word & 0xfe00707f == 0x02000033:
                check(words.get(pc) == word, "Retired multiply differs from the linked instruction")
                multiplies[phase][pc] += 1
            if word & 0x7f == 0x23:
                address, value = STORE.search(effects).groups()
                address, value = int(address, 16), int(value, 16)
                size_bytes = 1 << ((word >> 12) & 7)
                if array <= address < array + width:
                    check(address + size_bytes <= array + width, "Array store crosses bound")
                    off = address - array
                    memory[off:off + size_bytes] = (value & ((1 << (8 * size_bytes)) - 1)).to_bytes(
                        size_bytes, "little")
                if address == seed:
                    check(size_bytes == 4, "Unexpected seed store width")
                    evidence["seed_writes"].append(value & MASK)
            for reg, value in writes.items():
                if reg:
                    regs[reg] = value
    check(len(markers) == 2 and indices[1] - indices[0] == markers[1] - markers[0], "Incomplete Spike records")
    return phases, compare_counts, [h.hexdigest() for h in compares], multiplies, markers[1] - markers[0]


def qualify_work(evidence):
    phases, compare_counts, compare_hashes, _, _ = evidence
    case_order = [name for case in EXPECTED_CASES for name in (case,) * 400]
    state, expected_seed = 0, [0]
    for _ in range(2000):
        state = (state * CONST + 12345) & 0x7fffffff
        expected_seed.append(state)
    verified = []
    for index, name in enumerate(("warmup", "window")):
        phase = phases[index]
        # Boot clears .bss before the benchmark writes its own zero seed.
        seed_writes = phase["seed_writes"]
        if index == 0 and seed_writes[:2] == [0, 0]:
            seed_writes = seed_writes[1:]
        work = {
            "phase": name, "sort_input_hashes": phase["input_arrays"], "sort_output_hashes": phase["output_arrays"],
            "testcase_order_sha256": sha256("\n".join(phase["case_order"]).encode()).hexdigest(),
            "testcase_calls": dict(Counter(phase["case_order"])),
            "comparison_calls": compare_counts[index], "ordered_comparison_arguments_sha256": compare_hashes[index],
            "seed_writes": len(seed_writes),
            "seed_stream_sha256": sha256(b"".join(x.to_bytes(4, "little") for x in seed_writes)).hexdigest(),
            "expected_case_order": phase["case_order"] == case_order,
            "matches_reference_lcg": seed_writes == expected_seed,
            "nine_sort_calls": len(phase["input_arrays"]) == len(phase["output_arrays"]) == 9,
        }
        verified.append(work)
    return verified


def multiply_report(words, names, observed):
    result = []
    for pc in sorted(set().union(*observed)):
        functions = [(start, name, length) for name, (start, length) in names.items()
                     if start <= pc < start + length]
        start, name, length = max(functions)
        # Every LCG site on these pinned builds materializes the value in the
        # previous two straight-line instructions. Report any other executed
        # multiply independently and avoid a blanket claim about library code.
        _, _, rs1, rs2, _ = decode(words[pc])
        hi = decode(words[pc - 8])
        lo = decode(words[pc - 4])
        constant = (hi[0] == "lui" and lo[0] == "addi" and lo[1] == lo[2] == hi[1]
                    and hi[1] in (rs1, rs2) and (hi[-1] + lo[-1]) & MASK == CONST)
        row = {"pc": hex(pc), "function": name, "warmup_executions": observed[0][pc],
               "window_executions": observed[1][pc], "after_window_executions": observed[2][pc],
               "adjacent_lcg_materialization": constant}
        if name in ("rand_beebs", *EXPECTED_CASES):
            branches = []
            for pos in range(start, start + length, 4):
                op, _, _, _, offset = decode(words[pos])
                if op in {"beq", "bne", "blt", "bltu", "bge", "bgeu", "jal"} and start <= pos + offset <= pc <= pos:
                    branches.append({"pc": hex(pos), "target": hex(pos + offset)})
            row.update(preceding_words_hex=[f"{words[pos]:08x}" for pos in (pc - 8, pc - 4, pc)],
                       local_backedges_covering_multiply=branches)
        result.append(row)
    return result


def testcase_dispatch(words, names):
    name, (start, length) = next((name, bounds) for name, bounds in names.items()
                                 if name.startswith("benchmark_body"))
    sites = []
    for pc in range(start, start + length, 4):
        op, rd, _, _, _ = decode(words[pc])
        if op == "jalr" and rd == 1:
            sites.append({"pc": hex(pc), "word": f"{words[pc]:08x}"})
    return {"function": name, "indirect_call_sites": sites}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    for arg in ("embench", "observer", "spike", "work", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    check(len(os.sched_getaffinity(0)) == 1, "Pin the transfer to one allocated CPU")
    args.work.mkdir()
    source_receipt = json.loads(SOFTWARE.read_text())
    observer_pin = json.loads(OBSERVER_PIN.read_text())["stock_observer"]["observer_executable_sha256"]
    spike_pin = json.loads(SPIKE_REF.read_text())["spike_sha256"]
    check(digest(args.observer) == observer_pin and digest(args.spike) == spike_pin, "Stock tool pin differs")
    prefix, embench, work = args.prefix, args.embench, args.work
    cc = prefix + "gcc"
    for tool in ("gcc", "objcopy", "objdump", "nm"):
        path = Path(prefix + tool)
        check(digest(path) == source_receipt["tool_sha256"][path.name], f"Tool pin differs: {tool}")
    cc1 = Path(cc).parent.parent / "libexec/gcc/riscv-none-elf/15.2.0/cc1"
    check(digest(cc1) == source_receipt["tool_sha256"]["cc1"], "Compiler cc1 differs")
    hooks, main_c = ROOT / "benchmarks/embench-hooks.c", embench / "support/main.c"
    support, wiki = embench / "support/beebsc.c", embench / "src/wikisort/libwikisort.c"
    stock_startup = ROOT / "hw/sw/startup.S"
    spike_startup = ROOT / "src/spike-setup/startup.S"
    linker = ROOT / "src/spike-setup/memory-layout.ld"
    for file in (hooks, main_c, support, wiki, stock_startup, linker):
        check(digest(file) == source_receipt["source_sha256"][file.name], f"Source pin differs: {file.name}")
    joined = work / "joint.c"
    joined.write_text('#include "beebsc.c"\n#include "libwikisort.c"\n')
    flags = [*source_receipt["flags"][:6], "-I", embench / "support", "-I", wiki.parent]
    results = {}
    for mode, sources in (("separate", [support, wiki]), ("joined", [joined])):
        images, elfs = {}, {}
        for target, startup in (("core", stock_startup), ("spike", spike_startup)):
            elf, binary = (work / f"{mode}-{target}.{suffix}" for suffix in ("elf", "bin"))
            run(cc, *flags, "-nostartfiles", "-T", linker, startup, hooks, main_c, *sources, "-lm", "-o", elf)
            run(prefix + "objcopy", "-O", "binary", elf, binary)
            images[target], elfs[target] = binary, elf
        core, spike = (images[target].read_bytes() for target in ("core", "spike"))
        check(core[:8] + core[12:] == spike[:8] + spike[12:]
              and core[8:12] == bytes.fromhex("13000000") and spike[8:12] == bytes.fromhex("73905230"),
              "Unexpected Spike-specific change")
        names = labels(prefix, elfs["core"])
        check(names == labels(prefix, elfs["spike"]), "Spike and PicoRV32 symbols differ")
        stock_trace = work / f"{mode}.u32"
        counters = json.loads(run(args.observer, images["core"], *(hex(names[n][0]) for n in
                   ("tohost", "instret_start", "instret_stop")), "20000000", stock_trace))
        check(counters["error"] is None and counters["exit_word"] == 1, f"{mode} stock verifier failed")
        if mode == "separate":
            check(digest(images["core"]) == source_receipt["stock_binary_sha256"]
                  and counters == source_receipt["stock"], "Original firmware or counters differ from archive")
        log = work / f"{mode}.log"
        run(args.spike, "--isa=rv32im_zicntr", "-m16", "--log-commits", "--log=" + str(log), elfs["spike"])
        words = linked_words(prefix, elfs["spike"])
        raw = trace_evidence(log, names, words)
        check(raw[-1] == counters["instret"], "Spike and stock observer retirement counts differ")
        pcs = array("I")
        pcs.frombytes(stock_trace.read_bytes())
        if sys.byteorder != "little":
            pcs.byteswap()
        check(pcs.itemsize == 4 and len(pcs) + 1 == counters["instret"], "Incomplete stock PC window")
        counts = Counter(pcs)
        check(all(counts[pc] == count for pc, count in raw[-2][1].items()), "Stock multiply count differs from Spike")
        results[mode] = {
            "flat_sha256": digest(images["core"]), "spike_flat_sha256": digest(images["spike"]),
            "stock_pc_trace_sha256": digest(stock_trace), "spike_commit_trace_sha256": digest(log),
            "counters": counters, "workload_evidence": qualify_work(raw),
            "executed_scalar_multiply": multiply_report(words, names, raw[-2]),
            "testcase_dispatch": testcase_dispatch(words, names),
        }
    original, edited = results["separate"], results["joined"]
    same = (original["workload_evidence"] == edited["workload_evidence"]
            and all(row["expected_case_order"] and row["matches_reference_lcg"] and row["nine_sort_calls"]
                    for row in original["workload_evidence"]))
    cycles = edited["counters"]["window_cycles"]
    report = {
        "schema": "isaforge.wikisort_joint_transfer.v1", "protocol_sha256": digest(PROTOCOL),
        "historical_stock_edit_receipt_sha256": digest(SOFTWARE), "stock_observer_sha256": observer_pin,
        "spike_sha256": spike_pin, "spike_isa": "rv32im_zicntr", "sources_sha256": {
            **{file.name: digest(file) for file in (hooks, main_c, support, wiki, joined, linker)},
            "hw/sw/startup.S": digest(stock_startup), "src/spike-setup/startup.S": digest(spike_startup),
        },
        "variants": results, "workload_equivalent": same,
        "stock_cycle_comparison": {
            "joined_saves_over_original": original["counters"]["window_cycles"] - cycles,
            "joined_saves_over_separate_stack_edit": source_receipt["software_only"]["window_cycles"] - cycles,
            "separate_stack_edit_window_cycles": source_receipt["software_only"]["window_cycles"],
            "stack_edit_combined_with_join": False,
        } if same else None,
        "crc32_loop_invariant_transfer": (
            "No executed LCG multiply qualifies. The joined callbacks each still construct the constant immediately before multiplying."
            if same and all(row["adjacent_lcg_materialization"] and not row["local_backedges_covering_multiply"]
                            for row in edited["executed_scalar_multiply"] if row["function"] in EXPECTED_CASES)
            and sum(row["window_executions"] for row in edited["executed_scalar_multiply"]
                    if row["function"] in EXPECTED_CASES) == 2000 else None
        ),
        "new_custom_core_builds": 0, "new_custom_core_runs": 0, "new_model_fits": 0,
    }
    selection.write_json(args.output, report)


if __name__ == "__main__":
    main()
