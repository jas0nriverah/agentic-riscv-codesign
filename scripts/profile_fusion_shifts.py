"""Profile input-dependent register shifts using an unmodified Spike commit log.

Uses unmodified Spike's commit log, including register writes before the timed
window. In batch mode the stock source receipt pins the finder and placement
snapshots, stock image, raw commit bytes, and both instret markers. Each candidate
receives either a 32-bin histogram or an abstention reason.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import replay_cycle_selection as study

from hw.engine.cycle_cost import (
    depends_on_input,
    estimated_cycles_saved,
    operations,
    reconciled_shift_placement,
    shift_steps,
)
from hw.isaforge.features import candidate_id, parse_formula
from src.tracing import COMMIT, REGISTER_VALUE, decode

SOURCE_SCHEMA = "isaforge.stock_cycle_profile_source.v1"
PROFILE_SCHEMA = "isaforge.stock_cycle_profile.v1"
REGISTER_SHIFTS = ("sll", "srl", "sra")


def collect_window(lines, pcs, *, strict=False):
    registers = {0: 0}
    readings = []
    counted = 0
    by_pc = {pc: Counter() for pc in pcs}
    hits = Counter()
    words = {}
    for line in lines:
        match = COMMIT.match(line)
        if not match:
            if line.startswith("core"):
                raise ValueError("Malformed Spike commit")
            continue
        addr, raw, writes = match.groups()
        pc, word = int(addr, 16), int(raw, 16)
        if strict:
            hart = line[:match.start(1)].split(":", 1)[0].split()[-1]
            if int(hart) != 0:
                raise ValueError("Expected a single stock Spike hart")
        written = {int(reg): int(value, 16) for reg, value in REGISTER_VALUE.findall(writes)}
        if word & 0xFFFFF07F == 0xC0202073:
            rd = (word >> 7) & 31
            if rd not in written or len(readings) == 2:
                raise ValueError("Invalid stock trace marker")
            readings.append(written[rd])
        elif len(readings) == 1:
            counted += 1
            if strict and word & 0x7F in (0x0B, 0x2B, 0x5B, 0x7B):
                raise ValueError("Custom instruction in the stock window")
            if pc in by_pc:
                hits[pc] += 1
                if words.setdefault(pc, word) != word:
                    raise ValueError("Instruction word changed at a profiling PC")
                op, _, _, rs2, _ = decode(word)
                if op in REGISTER_SHIFTS:
                    if rs2 not in registers:
                        raise ValueError("Stock trace has no prior write to shift amount register")
                    by_pc[pc][registers[rs2] & 31] += 1
        registers.update((reg, value) for reg, value in written.items() if reg)
    if len(readings) != 2 or (readings[1] - readings[0]) % 2**32 != counted + 1:
        raise ValueError("Invalid stock trace window")
    return {
        "instret_start": readings[0],
        "instret_stop": readings[1],
        "trace_instructions": counted,
    }, by_pc, hits, words


def collect(lines, pcs):
    window, histogram, _, _ = collect_window(lines, pcs)
    return window["trace_instructions"], histogram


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


def supported_sites(candidate, row, trace_instructions):
    formula = row["formula"]
    nodes = list(operations(parse_formula(formula)))
    shifts = [n for n in nodes if n.value in REGISTER_SHIFTS]
    if not shifts or not any(depends_on_input(n.children[1]) for n in shifts):
        raise ValueError("no_input_dependent_register_shift")
    if len(shifts) != 1 or len(nodes) != int(row["size"]):
        raise ValueError("ambiguous_instruction_or_shift_count")
    if candidate is None:
        raise ValueError("missing_finder_candidate")
    sites = candidate["occurrences"]
    size, saved, executed = (int(row[k]) for k in ("size", "placeable_saved", "placeable_sites_executed"))
    if (
        not reconciled_shift_placement(row) or candidate["saved"] != saved
        or candidate["size"] != size or len(sites) != executed
        or candidate["traceTotalInstructions"] != trace_instructions
        or not all(site["selectedForSavings"] is True and site["size"] == size for site in sites)
    ):
        raise ValueError("unreconciled_placement")
    seen = set()
    verified = []
    for site in sites:
        pcs = tuple(int(pc, 16) for pc in site["pcs"])
        runs = site["blockRuns"]
        if (
            len(pcs) != size or len(set(pcs)) != size or seen.intersection(pcs)
            or any(not 0 <= pc < 2**32 or pc % 4 for pc in pcs)
            or type(runs) is not int or runs <= 0
        ):
            raise ValueError("overlapping_or_invalid_stock_site")
        seen.update(pcs)
        verified.append((pcs, runs))
    if sum(runs * (size - 1) for _, runs in verified) != saved:
        raise ValueError("unreconciled_execution_count")
    return shifts[0].value, Counter(n.value for n in nodes), verified


def trace_histogram(shift, expected_operations, sites, histograms, hits, words):
    total = Counter()
    for pcs, runs in sites:
        if any(hits[pc] != runs for pc in pcs):
            raise ValueError("stock_site_runs_disagree")
        by_pc = {pc: decode(words[pc])[0] for pc in pcs}
        if Counter(by_pc.values()) != expected_operations:
            raise ValueError("stock_site_operations_disagree")
        shift_pc = next(pc for pc, op in by_pc.items() if op == shift)
        histogram = histograms[shift_pc]
        if sum(histogram.values()) != runs:
            raise ValueError("stock_shift_runs_disagree")
        total.update(histogram)
    return [total[amount] for amount in range(32)]


def digest_lines(stream, hasher):
    for line in stream:
        hasher.update(line)
        yield line.decode("ascii")


def profile_batch(commits, candidates, placement, program, stock_image, source):
    placement_bytes = placement.read_bytes()
    placement_rows = [
        r for r in csv.DictReader(io.StringIO(placement_bytes.decode("utf-8")))
        if r["program"] == program
    ]
    rows = {candidate_id(program, r["formula"]): r for r in placement_rows}
    if not rows:
        raise ValueError("No placement rows for program")
    if len(rows) != len(placement_rows):
        raise ValueError("Duplicate placement formula")
    output_rows = {
        identity: dict(formula=r["formula"], size=int(r["size"]),
                       saved=int(r["placeable_saved"]), executed_sites=int(r["placeable_sites_executed"]))
        for identity, r in rows.items()
    }
    result = dict(
        schema=PROFILE_SCHEMA, program=program, configuration=study.archive.CONFIG,
        placement_sha256=hashlib.sha256(placement_bytes).hexdigest(), candidates=output_rows,
    )
    try:
        if source is None or stock_image is None or commits is None:
            raise ValueError("missing_stock_source")
        receipt_bytes = source.read_bytes()
        receipt = json.loads(receipt_bytes)
        finder_bytes = candidates.read_bytes()
        pins = {
            "schema": SOURCE_SCHEMA, "program": program, "configuration": study.archive.CONFIG,
            "placement_sha256": result["placement_sha256"],
            "candidates_sha256": hashlib.sha256(finder_bytes).hexdigest(),
            "stock_image_sha256": hashlib.sha256(stock_image.read_bytes()).hexdigest(),
        }
        if any(receipt.get(key) != expected for key, expected in pins.items()):
            raise ValueError("stock_source_identity_mismatch")
        records = json.loads(finder_bytes)
        finder = {record["formula"]: record for record in records}
        if len(finder) != len(records):
            raise ValueError("duplicate_finder_formula")
        expected_window = receipt["trace_window"]
        trace_instructions = expected_window["trace_instructions"]
        if type(trace_instructions) is not int or trace_instructions <= 0:
            raise ValueError("invalid_stock_receipt_window")
        eligible = {}
        for identity, row in rows.items():
            try:
                eligible[identity] = supported_sites(finder.get(row["formula"]), row, trace_instructions)
            except ValueError as exc:
                output_rows[identity].update(status="abstained", reason=str(exc))
            except (KeyError, TypeError):
                output_rows[identity].update(status="abstained", reason="invalid_finder_occurrence")
        pcs = {pc for _, _, sites in eligible.values() for site, _ in sites for pc in site}
        hasher = hashlib.sha256()
        with commits.open("rb") as stream:
            window, histograms, hits, words = collect_window(digest_lines(stream, hasher), pcs, strict=True)
        if receipt.get("stock_trace_sha256") != hasher.hexdigest():
            raise ValueError("stock_trace_digest_mismatch")
        if expected_window != window:
            raise ValueError("stock_trace_window_mismatch")
        result.update(
            status="verified",
            candidates_sha256=pins["candidates_sha256"],
            stock_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
            stock_image_sha256=pins["stock_image_sha256"],
            stock_trace_sha256=hasher.hexdigest(),
            trace_window=window,
        )
        for identity, (shift, expected_operations, sites) in eligible.items():
            try:
                histogram = trace_histogram(shift, expected_operations, sites, histograms, hits, words)
                output_rows[identity].update(status="profiled", shift_amount_histogram=histogram)
            except ValueError as exc:
                output_rows[identity].update(status="abstained", reason=str(exc))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        reason = "missing_stock_source_file" if isinstance(exc, OSError) else str(exc)
        result.update(status="abstained", reason=reason)
        for row in output_rows.values():
            row.update(status="abstained", reason=reason)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commits", type=Path)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--placement", type=Path, required=True)
    parser.add_argument("--program", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--formula")
    mode.add_argument("--batch", action="store_true")
    parser.add_argument("--stock-image", type=Path, help="Stock program image pinned by the receipt")
    parser.add_argument("--stock-receipt", type=Path, help="Trusted digest pins for the stock profile inputs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.batch:
        study.write_json(
            args.output, profile_batch(args.commits, args.candidates, args.placement, args.program,
                                       args.stock_image, args.stock_receipt),
        )
        raise SystemExit
    if args.commits is None:
        parser.error("--formula requires --commits")
    row = next(
        r
        for r in study.archive.rows(args.placement)
        if r["program"] == args.program and r["formula"] == args.formula
    )
    with args.commits.open() as stream:
        result = profile(stream, json.loads(args.candidates.read_text()), row, args.formula)
    study.write_json(args.output, dict(program=args.program, configuration=study.archive.CONFIG, **result))
