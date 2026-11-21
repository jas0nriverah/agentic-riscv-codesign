"""Rank bounded one-input instruction cones using a stock RV32 ROI trace."""

import argparse
from array import array
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from candidates import (  # noqa: E402
    ELIGIBLE,
    describe,
    findBlocks,
    findLastWrites,
    findSources,
    followsRules,
    readProgram,
)
from hw.engine.cycle_cost import cycles_per_fusion  # noqa: E402
from hw.isaforge.features import parse_formula  # noqa: E402


def trace_counts(data):
    pcs = array("I")
    if pcs.itemsize != 4 or not data or len(data) % 4:
        raise ValueError("Expected a nonempty stream of little-endian u32 PCs")
    pcs.frombytes(data)
    if sys.byteorder == "big":
        pcs.byteswap()
    counts = Counter(pcs)
    starts = {pcs[0], pcs[-1] + 4}
    starts.update(current for previous, current in zip(pcs, pcs[1:]) if current != previous + 4)
    return counts, starts


def boundary_values(root, sources, allowed, max_size):
    """Each reachable read can be the one cut, including a block input or load result."""
    pending = deque([(root, 1)])
    visited = {root}
    boundaries = set()
    while pending:
        member, depth = pending.popleft()
        for boundary in sources[member]:
            boundaries.add(boundary)
            _, writer = boundary
            if depth < max_size and writer is not None and allowed[writer] and writer not in visited:
                visited.add(writer)
                pending.append((writer, depth + 1))
    return boundaries


def unary_cone(root, boundary, sources, allowed, max_size):
    """Follow every dependency until the exact register and reaching writer match the cut."""
    members = set()
    pending = [root]
    uses_boundary = False
    while pending:
        member = pending.pop()
        if member in members:
            continue
        if member is None or not allowed[member] or len(members) == max_size:
            return None
        members.add(member)
        for source in sources[member]:
            if source == boundary:
                uses_boundary = True
            else:
                pending.append(source[1])
    if uses_boundary and len(members) >= 2:
        return frozenset(members)
    return None


def discover(program, runs, starts, max_size):
    if missing := runs.keys() - program.keys():
        raise ValueError(f"Trace PCs absent from ELF: {sorted(missing)[:5]}")
    formulas = defaultdict(dict)
    for block in findBlocks(program, starts):
        if len({runs[pc] for pc in block}) != 1:
            raise ValueError(f"Mixed execution counts in block starting at {block[0]:#x}")
        if not runs[block[0]]:
            continue
        sources = findSources(block, program)
        last_writes = findLastWrites(block, program)
        allowed = [program[pc]["op"] in ELIGIBLE for pc in block]
        for root, eligible in enumerate(allowed):
            if not eligible:
                continue
            for boundary in boundary_values(root, sources, allowed, max_size):
                cone = unary_cone(root, boundary, sources, allowed, max_size)
                if cone is None or not followsRules(cone, block, program, sources, last_writes):
                    continue
                formula = parse_formula(describe(cone, block, program, sources)).canonical()
                pcs = tuple(block[member] for member in sorted(cone))
                formulas[formula][pcs] = runs[block[root]]
    return formulas


def rank_formulas(formulas):
    rows = []
    for formula, sites in formulas.items():
        # Greedily prefer higher estimated cycle savings, breaking ties by PC.
        # PC-disjointness is enforced separately for every singleton formula.
        ordered = sorted(sites, key=lambda pcs: (-cycles_per_fusion(formula, len(pcs)) * sites[pcs], pcs))
        used = set()
        selected = []
        for pcs in ordered:
            if used.isdisjoint(pcs):
                selected.append(pcs)
                used.update(pcs)
        rows.append({
            "formula": formula,
            "real_operation_counts": sorted({len(pcs) for pcs in sites}),
            "sites": len(sites),
            "distinct_roots": len({pcs[-1] for pcs in sites}),
            "selected_sites": len(selected),
            "selected_dynamic_fusions": sum(sites[pcs] for pcs in selected),
            "estimated_retired_instructions_saved": sum((len(pcs) - 1) * sites[pcs] for pcs in selected),
            "estimated_cycles_saved": sum(
                cycles_per_fusion(formula, len(pcs)) * sites[pcs] for pcs in selected
            ),
        })
    rows.sort(key=lambda row: (-row["estimated_cycles_saved"], row["formula"]))
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
    return rows


def placement_comparison(receipt, formulas, ranking):
    """Join a separate rewriter receipt by exact formula, member PCs and root count."""
    ranks = {row["formula"]: row["rank"] for row in ranking}
    comparisons = []
    for trial in sorted(receipt["rewrite_experiments"], key=lambda item: item["priority"]):
        if len(trial["priority"]) != 1:
            continue
        family, = trial["priority"]
        formula = parse_formula(receipt["families"][family]["formula"]).canonical()
        placed = {
            (tuple(int(pc, 16) for pc in site["pcs"]), site["runs"])
            for site in trial["families"][family]["placed_pc_sets"]
        }
        found = formulas.get(formula, {})
        matched = {(pcs, count) for pcs, count in placed if found.get(pcs) == count}
        comparisons.append({
            "formula": formula,
            "rank": ranks.get(formula),
            "receipt_executed_sites": len(placed),
            "receipt_dynamic_fusions": sum(count for _, count in placed),
            "matched_sites": len(matched),
            "matched_dynamic_fusions": sum(count for _, count in matched),
        })
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path, help="Stock RV32 ELF")
    parser.add_argument("pcs", type=Path, help="Raw little-endian u32 ROI PCs")
    parser.add_argument("--objdump", default="riscv64-unknown-elf-objdump")
    parser.add_argument("--max-size", default=11, type=int, help="Bound the preflight to 2–11 real operations")
    parser.add_argument("--top", default=8, type=int)
    parser.add_argument("--placement-receipt", type=Path, help="Separately produced rewriter audit JSON")
    args = parser.parse_args()
    if not 2 <= args.max_size <= 11 or args.top < 1:
        parser.error("--max-size must be 2–11 and --top must be positive")
    pc_data = args.pcs.read_bytes()
    pc_digest = hashlib.sha256(pc_data).hexdigest()
    runs, starts = trace_counts(pc_data)
    program = readProgram(args.elf, args.objdump)
    formulas = discover(program, runs, starts, args.max_size)
    ranking = rank_formulas(formulas)
    summary = {
        # Relinking gives temporary object files fresh names in the ELF symbol table.
        "decoded_program_sha256": hashlib.sha256(
            json.dumps(sorted(program.items()), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "pcs_sha256": pc_digest,
        "observed_roi_pcs": sum(runs.values()),
        "distinct_executed_pcs": len(runs),
        "max_real_operations": args.max_size,
        "formula_count": len(formulas),
        "site_memberships": sum(row["sites"] for row in ranking),
        "selected_site_memberships": sum(row["selected_sites"] for row in ranking),
        "score": "PicoRV32 cycle estimate using stock root counts and greedy PC-disjoint sites per formula",
        "scope": "Finder legality and stock execution only. Placement, area and timed speedup require measurement.",
        "top": ranking[:args.top],
    }
    if args.placement_receipt:
        receipt_data = args.placement_receipt.read_bytes()
        receipt = json.loads(receipt_data)
        if receipt["stock_pc_trace_sha256"] != pc_digest:
            raise ValueError("Placement receipt PC trace differs from input")
        summary["placement_comparison"] = placement_comparison(receipt, formulas, ranking)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
