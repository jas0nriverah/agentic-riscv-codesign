"""Diagnose one fully placeable fusion with one input-dependent register shift.

Uses unmodified Spike's commit log, including register writes before the timed
window. Reads no custom-core outcomes. The collector can also be used at other
sets of static instruction PCs.
"""

import argparse
from collections import Counter
from pathlib import Path

import replay_cycle_selection as study

from hw.engine.cycle_cost import (
    depends_on_input,
    estimated_cycles_saved,
    operations,
    shift_steps,
)
from hw.isaforge.features import parse_formula
from src.tracing import COMMIT, REGISTER_VALUE, decode


def collect(lines, pcs):
    registers = {0: 0}
    readings = []
    counted = 0
    by_pc = {pc: Counter() for pc in pcs}
    for line in lines:
        match = COMMIT.match(line)
        if not match:
            if line.startswith("core"):
                raise ValueError("Malformed Spike commit")
            continue
        addr, raw, writes = match.groups()
        pc, word = int(addr, 16), int(raw, 16)
        written = {int(reg): int(value, 16) for reg, value in REGISTER_VALUE.findall(writes)}
        if word & 0xFFFFF07F == 0xC0202073:
            readings.append(written[(word >> 7) & 31])
        elif len(readings) == 1:
            counted += 1
            if pc in by_pc:
                op, _, _, rs2, _ = decode(word)
                if op in ("sll", "srl", "sra"):
                    by_pc[pc][registers[rs2] & 31] += 1
        registers.update((reg, value) for reg, value in written.items() if reg)
    if len(readings) != 2 or (readings[1] - readings[0]) % 2**32 != counted + 1:
        raise ValueError("Invalid stock trace window")
    return counted, by_pc


def profile(commits, candidates, placement, formula):
    c = next(c for c in candidates if c["formula"] == formula)
    register_shifts = [n for n in operations(parse_formula(formula)) if n.value in ("sll", "srl", "sra")]
    if len(register_shifts) != 1 or not depends_on_input(register_shifts[0].children[1]):
        raise ValueError("Expected one input-dependent register shift per fusion")
    sites = c["occurrences"]
    if (
        placement["gap_reasons"]
        or int(placement["placeable_saved"]) != c["saved"]
        or not all(s["selectedForSavings"] and s["size"] == c["size"] for s in sites)
    ):
        raise ValueError("Requires fully reconciled, non-overlapping stock occurrences of uniform size")
    pcs = {int(pc, 16) for site in sites for pc in site["pcs"]}
    count, histogram = collect(commits, pcs)
    total = Counter()
    for site in sites:
        histograms = [histogram[int(pc, 16)] for pc in site["pcs"] if histogram[int(pc, 16)]]
        if len(histograms) != 1 or sum(histograms[0].values()) != site["blockRuns"]:
            raise ValueError("Trace shift runs disagree with recorded occurrence")
        total.update(histograms[0])
    uniform = estimated_cycles_saved(formula, c["size"], c["saved"])
    correction = sum((shift_steps(amount) - 5) * n for amount, n in total.items())
    return {
        "formula": formula,
        "trace_instructions": count,
        "executed_shifts": sum(total.values()),
        "shift_amount_counts": dict(sorted(total.items())),
        "uniform_cycles_saved": uniform,
        "profiled_cycles_saved": uniform + correction,
        "stock_sites": len(sites),
    }


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commits", type=Path, required=True)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--placement", type=Path, required=True)
    parser.add_argument("--program", required=True)
    parser.add_argument("--formula", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    row = next(
        r
        for r in study.archive.rows(args.placement)
        if r["program"] == args.program and r["formula"] == args.formula
    )
    with args.commits.open() as stream:
        result = profile(stream, json.loads(args.candidates.read_text()), row, args.formula)
    study.write_json(args.output, dict(program=args.program, configuration=study.archive.CONFIG, **result))
