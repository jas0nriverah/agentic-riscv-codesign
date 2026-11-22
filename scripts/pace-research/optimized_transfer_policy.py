"""Reproduce the one-request CRC32 policy transfer using only stock information for selection."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from replay_selection_headroom import main as select
from replay_cycle_selection import singleton_id
from hw.engine.find_invariant_multiply import analyze
from hw.engine.stock_rv32 import prove_leaf

STUDY = ROOT / "results/cpu-node-pace/optimized-transfer"
SOFTWARE = STUDY.parent / "software"


def write_placement(output):
    # Restrict the ordinary candidate inventory to compiler placements and the verified stock window.
    source = json.loads((SOFTWARE / "crc32-joint-placement.json").read_bytes())
    with output.open("x", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("program", "formula", "rank", "size", "placeable_sites_executed", "placeable_saved",
                         "retained_input_root", "stock_flat_sha256", "timed_pcs_sha256"))
        for row in source["candidates"]:
            writer.writerow(("crc32", row["formula"], row["finder_rank"], row["size"], len(row["sites"]),
                             row["placed_saved"], source["retained_input_root"], source["stock_flat_sha256"],
                             source["raw_pc_trace_sha256"]))


def archive_controls(workspace):
    """Apply the identical stock proof to each original workload with its own verified window."""
    results = {}
    for pin_path in sorted((STUDY.parent / "early-capture/transfer").glob("*.json")):
        name = pin_path.stem
        pin = json.loads(pin_path.read_bytes())
        directory = workspace / name
        flat, pcs, elf = ((directory / f).read_bytes() for f in ("stock-pico.bin", "stock.pcs", "stock-pico.elf"))
        if (sha256(flat).hexdigest() != pin["stock_flat_sha256"]
                or sha256(pcs).hexdigest() != pin["stock_roi_pcs_sha256"]):
            raise ValueError(f"Stock flat or ordered-PC window mismatch on {name}")
        stock, outcome = analyze(elf, pcs, name, flat)
        words = {stock.text_base + i * 4: word for i, (word,) in enumerate(iter_unpack("<I", stock.text))}
        hits = Counter(pc for (pc,) in iter_unpack("<I", pcs))
        mul_pcs = {pc for pc, word in words.items() if word & 0xfe00707f == 0x02000033}
        hypothetical = []
        if "unsupported_control_flow" in outcome:
            # This diagnostic measures whether resolving nonlocal targets could help the current
            # leaf matcher. No result from this path may be used as a proof or to emit firmware.
            for start, end in stock.functions:
                try:
                    leaf = prove_leaf(words, start, end, entry_points=stock.entries)
                except ValueError:
                    continue
                pc = leaf["multiply_pc"]
                if hits[pc]:
                    hypothetical.append({"pc": pc, "runs": hits[pc]})
        results[name] = dict(stock_proof=outcome, executed_scalar_mul_sites=sum(bool(hits[p]) for p in mul_pcs),
                             timed_scalar_mul_executions=sum(hits[p] for p in mul_pcs),
                             unverified_local_shapes_on_unsupported_firmware=hypothetical)
    return results


def live_args(name, cap, allowance, stock_cycles):
    args = ["rank-next", "--placement", str(STUDY / "crc32-placement.csv"), "--program", "crc32",
            "--cap", str(cap), "--builds", str(allowance), "--stock-cycles", str(stock_cycles)]
    if name != "ordinary_cycle_first":
        args.extend(["--invariant-mul-sites", str(STUDY / "crc32-sites.json")])
    if name == "frequency":
        args.append("--placement-frequency")
    else:
        receipt = "ordinary-base.json" if name == "ordinary_cycle_first" else "invariant-base.json"
        args.extend(["--base217-budget-screen", str(STUDY / receipt)])
    return args


def after_first(case, stock_cycles):
    """Three-slot diagnostic. Reveal only the caller's own paid first outcome."""
    sites = json.loads((STUDY / "crc32-sites.json").read_bytes())
    result = {}
    with TemporaryDirectory() as tmp:
        for name in ("frequency", "cycle_first_with_invariants"):
            paid = case[name]
            req, outcome = paid["request"], paid["verified_result"]
            history = dict(candidate_id=req["candidate_id"], verified=True, lut_delta=outcome["lut4_delta"],
                           speedup=outcome["archived_clock_speedup"], retained_input_root=True,
                           stock_flat_sha256=sites["stock_flat_sha256"], timed_pcs_sha256=sites["timed_pcs_sha256"])
            if "replacement_kind" in req:
                history.update({k: req[k] for k in ("replacement_kind", "candidate_firmware_sha256")})
            history_file, dest = Path(tmp) / "first.json", Path(tmp) / f"{name}.json"
            history_file.write_text(json.dumps([history]))
            select([*live_args(name, case["integrated_lut4_cap"], 3, stock_cycles),
                    "--attempts", str(history_file), "--output", str(dest)])
            result[name] = json.loads(dest.read_bytes())
    return result


def decisions():
    source = json.loads((SOFTWARE / "crc32-joint.json").read_bytes())["measurements"]["joint"]
    workflow = ("frequency", "ordinary_cycle_first", "cycle_first_with_invariants")
    choices = []
    with TemporaryDirectory() as tmp:
        for cap in (100, 250, 500, 750):
            case = {"integrated_lut4_cap": cap, "allowance": 1}
            for name in workflow:
                dest = Path(tmp) / f"{name}-{cap}.json"
                select([*live_args(name, cap, 1, source["window_cycles"]), "--output", str(dest)])
                result = json.loads(dest.read_bytes())
                case[name] = result["next_request"]
            choices.append(case)
    # Freeze all first requests above before looking up the two previously paid cores.
    measured = json.loads((STUDY / "crc32.json").read_bytes())
    if measured["status"] != "measured_archive_clock_transfer":
        raise ValueError("Incomplete CRC32 firmware transfer")
    cores = {core["id"]: (role, core) for role, core in measured["cores"].items() if role != "stock"}
    for case in choices:
        for name in workflow:
            request = case[name]
            identity = singleton_id(request["formula"])
            attempt = {"request": request, "core": identity, "spent": 1, "verified_result": None}
            case[name] = attempt
            if identity not in cores:
                continue
            role, core = cores[identity]
            fw = measured["optimized_firmware"][role]["firmware_sha256"]
            if core["archived_slots"][0]["formula"] != request["formula"] or (
                request.get("candidate_firmware_sha256", fw) != fw
            ):
                raise ValueError("The paid firmware differs from the deployment request")
            run = core["optimized_run"]
            if run["error"] is not None or run["exit_word"] != 1:
                raise ValueError("The paid firmware failed its verifier")
            feasible = core["lut_delta"] <= case["integrated_lut4_cap"]
            score = core["score"]["archive_rounded_stock_convention_vs_optimized_stock"]
            attempt["verified_result"] = dict(cycles=run["window_cycles"], instret=run["instret"],
                lut4_delta=core["lut_delta"], feasible=feasible, archived_clock_speedup=score,
                best_feasible=max(1.0, score) if feasible else 1.0)
    names = ("crc32-sites.json", "crc32-placement.csv", "invariant-base.json", "ordinary-base.json", "crc32.json")
    return dict(program="crc32", primary_cap=750, stock_cycles=source["window_cycles"],
                score_scope="Measured optimized firmware cycles with archived routed clocks. One paid request per policy.",
                inputs_sha256={name: sha256((STUDY / name).read_bytes()).hexdigest() for name in names},
                decisions=choices, post_measurement_three_slot_diagnostic=after_first(choices[-1], source["window_cycles"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--placement", type=Path, help="Write the trace-bound ordinary placement CSV and exit")
    mode.add_argument("--archive-controls", type=Path, help="Stock workspace from the original eight-program replay")
    args = parser.parse_args()
    if args.placement:
        write_placement(args.placement)
    elif args.archive_controls:
        print(json.dumps(archive_controls(args.archive_controls), indent=2, allow_nan=False))
    else:
        print(json.dumps(decisions(), indent=2, allow_nan=False))
