"""Bounded stock-only exploration of two-input RV32 instruction cuts."""

import argparse
from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/selection-iterations")]
import candidates as finder
from discover_unary_cones import rank_formulas, trace_counts
from hw.isaforge.features import parse_formula

PROTOCOL = ROOT / "results/cpu-node-pace/research/two-input-protocol.json"
EVIDENCE = ROOT / "results/selection-iterations"
MAX_SIZE = 11
STATE_CAP = 128
LEGACY_SIZE = 5


def inputs_of(members, sources):
    return {value for member in members for value in sources[member] if value[1] not in members}


def exhaustive(block, program, sources, size):
    last_writes = finder.findLastWrites(block, program)
    return {
        members for members in finder.findPotentialCandidates(
            block, program, finder.findArrows(block, program), size)
        if finder.followsRules(members, block, program, sources, last_writes)
    }


def two_input_cuts(block, program, sources, max_size=MAX_SIZE, state_cap=STATE_CAP):
    """Visit root-connected member sets in bounded breadth-first order."""
    eligible = {i for i, pc in enumerate(block) if program[pc]["op"] in finder.ELIGIBLE}
    last_writes = finder.findLastWrites(block, program)
    stats = Counter()
    found = set()
    for root in sorted(eligible):
        initial = frozenset((root,))
        queue = deque([initial])
        seen = {initial}
        visited = 0
        stats["eligible_roots"] += 1
        while queue and visited < state_cap:
            members = queue.popleft()
            visited += 1
            boundary = inputs_of(members, sources)
            if len(members) >= 2 and len(boundary) == 2:
                stats["exact_two_input_states"] += 1
                if finder.followsRules(members, block, program, sources, last_writes):
                    found.add(members)
            if len(members) == max_size:
                continue
            mandatory = [value for value in boundary if value[1] not in eligible]
            if len(mandatory) > 2:
                stats["terminal_prunes"] += 1
                continue
            for writer in sorted({value[1] for value in boundary} & eligible):
                child = members | {writer}
                if child not in seen:
                    seen.add(child)
                    queue.append(child)
        stats["states_evaluated"] += visited
        stats["max_states_per_root"] = max(stats["max_states_per_root"], visited)
        if queue:
            stats["roots_truncated"] += 1
            stats["states_queued_at_truncation"] += len(queue)
    return found, stats


def freeze_sites(pool, block, program, sources, members, executions):
    for candidate in members:
        formula = parse_formula(finder.describe(candidate, block, program, sources)).canonical()
        pcs = tuple(block[member] for member in sorted(candidate))
        pool[formula][pcs] = executions


def discover(program, runs, starts):
    if set(runs) - set(program):
        raise ValueError("Trace PCs absent from executable")
    pools = {name: defaultdict(dict) for name in ("legacy", "unary", "two_input")}
    stats = Counter()
    comparison = Counter()
    for block in finder.findBlocks(program, starts):
        executions = runs[block[0]]
        if any(runs[pc] != executions for pc in block):
            raise ValueError(f"Mixed block counts near {block[0]:#x}")
        if not executions:
            continue
        sources = finder.findSources(block, program)
        last_writes = finder.findLastWrites(block, program)
        legacy = exhaustive(block, program, sources, LEGACY_SIZE)
        unary = {
            members for members in finder.findUnaryCones(block, program, sources, MAX_SIZE)
            if finder.followsRules(members, block, program, sources, last_writes)
        }
        cuts, block_stats = two_input_cuts(block, program, sources)
        cap_peak = max(stats["max_states_per_root"], block_stats.pop("max_states_per_root", 0))
        stats.update(block_stats)
        stats["max_states_per_root"] = cap_peak

        expected = {members for members in legacy if len(inputs_of(members, sources)) == 2}
        recovered = {members for members in cuts if len(members) <= LEGACY_SIZE}
        comparison["exhaustive_two_input_sites"] += len(expected)
        comparison["cut_two_input_sites"] += len(recovered)
        comparison["missed_sites"] += len(expected - recovered)
        comparison["unexpected_sites"] += len(recovered - expected)
        for name, members in (("legacy", legacy), ("unary", unary), ("two_input", cuts)):
            freeze_sites(pools[name], block, program, sources, members, executions)
    return pools, stats, comparison


def union(*pools):
    result = defaultdict(dict)
    for pool in pools:
        for formula, sites in pool.items():
            result[formula].update(sites)
    return result


def rank_summary(pool):
    ranking = rank_formulas(pool)
    return {"formulas": len(ranking), "site_memberships": sum(row["sites"] for row in ranking),
            "first": ranking[0] if ranking else None}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stock_reference(benchmark):
    if benchmark == "nettle-sha256":
        source = EVIDENCE / "sha256/sigma.json"
        record = json.loads(source.read_text())
        stock = record["stock_observation"]
        return stock, record["stock_binary_sha256"], record["stock_pc_trace_sha256"], source
    source = EVIDENCE / f"workloads/{benchmark}-stock-and-sites.json"
    record = json.loads(source.read_text())
    return record["stock"], record["stock_image_sha256"], record["stock_observer"]["roi_pcs_sha256"], source


def experiment(benchmark, elf, binary, pcs, objdump, objcopy):
    stock, expected_binary, expected_trace, reference = stock_reference(benchmark)
    if digest(binary) != expected_binary or digest(pcs) != expected_trace or stock["exit_word"] != 1:
        raise ValueError(f"{benchmark}: stock binary, trace, or verifier does not match pinned reference")
    with TemporaryDirectory(prefix="isaforge-check-stock-") as directory:
        actual = Path(directory) / "stock.bin"
        subprocess.run([objcopy, "-O", "binary", elf, actual], check=True, timeout=30)
        if digest(actual) != expected_binary:
            raise ValueError(f"{benchmark}: flat ELF image does not match pinned binary")
    runs, starts = trace_counts(pcs.read_bytes())
    if sum(runs.values()) != stock["instret"] - 1:
        raise ValueError("Stock ROI trace and stock retirement counts differ")
    decoded = finder.readProgram(elf, objdump)
    pools, stats, equality = discover(decoded, runs, starts)
    incumbent = union(pools["legacy"], pools["unary"])
    combined = union(incumbent, pools["two_input"])
    new = {formula: {key: count for key, count in sites.items() if key not in incumbent.get(formula, ())}
           for formula, sites in pools["two_input"].items()}
    new = {formula: sites for formula, sites in new.items() if sites}
    baseline_rank = rank_summary(incumbent)
    combined_rank = rank_summary(combined)
    base_first = baseline_rank["first"]
    new_first = combined_rank["first"]
    cycles = stock["window_cycles"]
    base_cycles = cycles - base_first["estimated_cycles_saved"] if base_first else cycles
    new_cycles = cycles - new_first["estimated_cycles_saved"] if new_first else cycles
    if min(base_cycles, new_cycles) <= 0:
        raise ValueError("Modeled savings consume all stock cycles")
    return {
        "schema": "isaforge-two-input-cuts-v1", "program": benchmark,
        "protocol_sha256": digest(PROTOCOL), "stock_reference_sha256": digest(reference),
        "stock_elf_sha256": digest(elf), "stock_binary_sha256": expected_binary,
        "stock_pc_trace_sha256": expected_trace, "stock_cycles": cycles, "stock_instret": stock["instret"],
        "search": {name: stats[name] for name in (
            "eligible_roots", "states_evaluated", "max_states_per_root", "roots_truncated",
            "states_queued_at_truncation", "terminal_prunes", "exact_two_input_states")},
        "exhaustive_max5_control": dict(equality),
        "legacy": rank_summary(pools["legacy"]), "unary": rank_summary(pools["unary"]),
        "two_input": rank_summary(pools["two_input"]), "new_two_input_memberships": rank_summary(new),
        "baseline": baseline_rank, "expanded": combined_rank,
        "decision": {
            "first_formula_changed": (
                (base_first or {}).get("formula") != (new_first or {}).get("formula")),
            "additional_estimated_cycles_saved": base_cycles - new_cycles,
            "baseline_estimated_stock_clock_speedup": cycles / base_cycles,
            "expanded_estimated_stock_clock_speedup": cycles / new_cycles,
            "expanded_clock_fraction_required_to_equal_baseline_at_stock_clock": new_cycles / base_cycles,
        },
    }


def self_test():
    def records(rows):
        return {4 * i: dict(op=op, rd=rd, rs1=rs1, rs2=rs2,
                            imm=1 if op == "addi" else None)
                for i, (op, rd, rs1, rs2) in enumerate(rows)}

    shared = [("addi", 3, 1, None), ("add", 4, 3, 2), ("xor", 3, 3, 4),
              ("add", 4, 3, 4), ("addi", 3, 0, None)]
    overwritten = [("addi", 3, 1, None), ("lw", 1, 6, None), ("add", 3, 3, 1)]
    cases = [shared, shared[:-1], overwritten]
    rng = Random(1296)
    for _ in range(100):
        rows = []
        for _ in range(rng.randint(2, 12)):
            op = rng.choice(("addi", "add", "xor", "lw"))
            rows.append((op, rng.randint(1, 5), rng.randint(0, 5),
                         rng.randint(0, 5) if op in {"add", "xor"} else None))
        cases.append(rows)
    for index, rows in enumerate(cases):
        program = records(rows)
        block = list(program)
        sources = finder.findSources(block, program)
        expected = {members for members in exhaustive(block, program, sources, LEGACY_SIZE)
                    if len(inputs_of(members, sources)) == 2}
        found, stats = two_input_cuts(block, program, sources, LEGACY_SIZE)
        if expected != found or stats["roots_truncated"]:
            raise ValueError(f"Small-block exhaustive equivalence failed at case {index}")
        if index in (0, 1) and (frozenset(range(4)) in found) != (index == 0):
            raise ValueError("Shared DAG must reject the extra live-out")
        if index == 2 and frozenset((0, 2)) in found:
            raise ValueError("Overwritten reaching definition was incorrectly retained")
    program = records(shared)
    block = list(program)
    sources = finder.findSources(block, program)
    found, stats = two_input_cuts(block, program, sources, LEGACY_SIZE, state_cap=1)
    if found or stats["max_states_per_root"] != 1 or not stats["roots_truncated"]:
        raise ValueError("Per-root cap was not enforced")
    print(f"{len(cases)} exhaustive equivalence cases and the cap control passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("self-test")
    measure = actions.add_parser("measure")
    measure.add_argument("program", choices=("nettle-sha256", "picojpeg", "sglib-combined"))
    for name in ("elf", "binary", "pcs"):
        measure.add_argument(name, type=Path)
    measure.add_argument("--objdump", required=True)
    measure.add_argument("--objcopy", required=True)
    args = parser.parse_args()
    if args.action == "self-test":
        self_test()
    else:
        print(json.dumps(experiment(args.program, args.elf, args.binary, args.pcs,
                                    args.objdump, args.objcopy), indent=2))


if __name__ == "__main__":
    main()
