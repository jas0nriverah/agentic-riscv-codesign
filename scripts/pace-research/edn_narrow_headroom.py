"""Compare the signed-16 EDN implementation costs against the optimized stock program."""

import argparse
from array import array
from collections import Counter
import json
from pathlib import Path
import sys

from serial_mul16_lut_witness import cell_counts, network
from stock_double_finder import DIRECTORY, ROOT, digest, extractCandidates, inventory_signature, readProgram
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as selection
from hw.engine.cycle_cost import cycles_per_fusion
from hw.isaforge.features import candidate_id

SOFTWARE = DIRECTORY / "software"
EXPERIMENT = DIRECTORY / "narrow-multiply"
FORMULA = "mul(srai(slli(in0,16),16),srai(slli(in1,16),16))"


def read(path):
    return json.loads(path.read_bytes())


def project(stock_cycles, hits, instruction_cycles, best_other_saving):
    saved = hits * (40 - instruction_cycles)
    cycles = stock_cycles - saved
    if hits < 0 or not 1 <= instruction_cycles <= 40 or not 0 < cycles <= stock_cycles or not 0 <= best_other_saving < stock_cycles:
        raise ValueError("Invalid stock-cycle decomposition")
    return dict(service_cycles=instruction_cycles, modeled_cycles_saved=saved, projected_cycles=cycles,
                projected_speedup_at_stock_clock=stock_cycles / cycles,
                min_clock_ratio_to_beat_stock=cycles / stock_cycles,
                min_clock_ratio_to_beat_best_other_at_stock_clock=cycles / (stock_cycles - best_other_saving))


def ordinary_inventory(elf, raw, objdump, expected_count):
    """Price size-four finder memberships against the maximum modeled instruction latency."""
    ordered = array("I")
    ordered.frombytes(raw)
    if sys.byteorder != "little":
        ordered.byteswap()
    if ordered.itemsize != 4 or len(ordered) != expected_count or not ordered:
        raise ValueError("Invalid program-counter stream")
    counts = Counter(ordered)
    starts = {ordered[0], ordered[-1] + 4}
    starts.update(pc for previous, pc in zip(ordered, ordered[1:]) if previous + 4 != pc)
    program = readProgram(elf, str(objdump))
    inventory = extractCandidates(program, counts, starts, maxSize=4)
    # Give each conventional instruction *every* finder occurrence, even if they
    # overlap or the rewriter cannot emit them. Charge maximal variable shifts.
    traditional = []
    for row in inventory:
        upper = sum(o["blockRuns"] * cycles_per_fusion(row["formula"], o["size"], upper_bound=True)
                    for o in row["occurrences"])
        traditional.append(dict(formula=row["formula"], occurrence_savings_upper=upper))
    traditional.sort(key=lambda r: (-r["occurrence_savings_upper"], r["formula"]))
    return counts, inventory_signature(inventory), traditional


def analyze(elf, pcs, objdump):
    stock = read(SOFTWARE / "edn-stock-double.json")
    checked = read(SOFTWARE / "edn-stock-double-finder.json")
    proof = read(SOFTWARE / "edn-narrow-multiply.json")
    if (digest(elf.read_bytes()) != checked["control_elf_sha256"] or
        checked["control_elf_sha256"] != proof["upgraded_spike_elf_sha256"] or
        digest(objdump.read_bytes()) != checked["objdump_sha256"]):
        raise ValueError("Unmatched firmware, width proof, or disassembler")
    raw = pcs.read_bytes()
    if digest(raw) != checked["stock_roi_pc_sha256"] or digest(raw) != stock["roi_pc_sha256"]:
        raise ValueError("Unmatched ordered program-counter stream")
    counts, signature, traditional = ordinary_inventory(elf, raw, objdump, stock["roi_pc_count"])
    if signature != checked["updated_inventory_sha256"]:
        raise ValueError("Stock inventory differs from the original finder replay")
    highest = traditional[0]["occurrence_savings_upper"]
    variant = proof["variants"]["upgraded_pico"]
    eligible = [s for s in variant["sites"] if s["signed16_pair"] and s["roi_hits"] > 0]
    hits = sum(counts[s["pc"]] for s in eligible)
    if variant["control_flow_gaps"] or any(s["roi_hits"] != counts[s["pc"]] for s in eligible):
        raise ValueError("Missing static or dynamic support for a charged replacement")

    req = EXPERIMENT / "request.json"
    model = read(EXPERIMENT / "model.json")
    pred, = model["diagnostics"]
    request, = read(req)
    if (request != dict(benchmark="edn", formula=FORMULA, candidate_id=candidate_id("edn", FORMULA)) or
        not all(pred[k] == v for k, v in request.items()) or model["request_sha256"] != digest(req.read_bytes())):
        raise ValueError("Unmatched combinational formula or prediction request")
    excluded = {r["formula"] for r in traditional} | {FORMULA}
    excluded.update(r.formula for r in selection.archive.public_inventory() if r.program == "edn")
    sweep = selection.archive.rows(selection.archive.RESULTS / "sweep-top10-placeable.csv")
    labels = selection.isolated_training_labels()
    offset, support = selection.overhead_fold("edn", excluded, sweep, labels)
    fold = read(ROOT / "results/pace-cycle-selection/folds.json")["edn"]
    if offset != fold["median_offset"] or support != fold["training_cores"]:
        raise ValueError("Recomputed EDN-excluded calibration differs from the original")
    cycles = stock["control"]["window_cycles"]
    point = pred["diagnostic_isolated_lut4"] + offset
    witness = read(EXPERIMENT / "serial-lut-witness.json")
    verilog = network()
    cells = cell_counts(verilog)
    if (digest(verilog.encode()) != witness["netlist_sha256"] or cells != witness["cell_counts"]
            or witness["reference_sha256"] != digest((ROOT / "hw/engine/prototypes/pcpi_signed_mul16_serial.v").read_bytes())):
        raise ValueError("Serial implementation differs from its verified structural circuit")
    serial_point = cells["SB_LUT4"] + offset
    overheads = [r["integrated_lut4_delta"] - r["isolated_measured_lut4"] for r in support]
    serial_saving = hits * (40 - 21)
    first_requests = [
        dict(cap=cap, build_allowance=1, forecast_serial_fits=serial_point <= cap,
             candidate_if_certified=("serial_signed_mul16" if serial_point <= cap and serial_saving > highest
                                     else None),
             lut_room_beyond_complete_serial_unit=cap - cells["SB_LUT4"])
        for cap in selection.archive.CAPS
    ]
    return dict(
        program="edn", serial_unit_netlist_sha256=witness["netlist_sha256"], firmware_sha256=checked["control_elf_sha256"], stock_cycles=cycles,
        configuration=stock["configuration"], stock_retired=stock["control"]["instret"],
        certified_timed_sites=len(eligible), certified_timed_mul_executions=hits, retired_saved=0,
        assumptions="Cycle-cost model for sequential stock MUL and registered PCPI, clamped candidate/stock clock. "
                    "Traditional entries optimistically get all reported memberships. Only the proven replacement "
                    "sites contribute to the two signed-16 projections. No candidate cycle or clock measurement.",
        ordinary_singletons=traditional,
        ordinary_best_projected_ceiling_at_stock_clock=cycles / (cycles - highest),
        combinational=dict(**project(cycles, hits, 5, highest), frozen_isolated_point=pred["diagnostic_isolated_lut4"],
                           held_out_offset=offset, calibration_cores=len(support), forecast_integrated_delta=point,
                           predicted_fits={str(cap): point <= cap for cap in selection.archive.CAPS}),
        serial=dict(**project(cycles, hits, 21, highest), integrated_lut_delta=None,
                    standalone_cells=cells, screening_point_including_historical_reserve=serial_point,
                    reserve_lut4=offset, range_of_historical_offsets=[min(overheads), max(overheads)],
                    screen_limit="Historical offsets come from combinational datapaths, while the serial "
                                 "witness already includes its PCPI interface. This reserve is an unvalidated "
                                 "selection heuristic for the remaining CPU integration cost.",
                    area_model_applicability="The frozen forest predicts a combinational formula. This RTL reuses an adder for sixteen cycles."),
        one_build_prebuild_choices=first_requests,
        choice_rule="Among implementations predicted under cap, maximize projected cycles saved, ties by formula. "
                    "Certify the new first request only when it strictly exceeds the optimistic bound for every "
                    "ordinary finder entry. The combinational alternative is screened above every cap. "
                    "Null is an abstention about the remaining ranking, not a stock score.",
        inputs_sha256={p.name: digest(p.read_bytes()) for p in (
            SOFTWARE / "edn-narrow-multiply.json", SOFTWARE / "edn-stock-double-finder.json",
            SOFTWARE / "edn-stock-double.json", req, EXPERIMENT / "model.json", EXPERIMENT / "serial-lut-witness.json",
            ROOT / "hw/engine/prototypes/pcpi_signed_mul16_serial.v")},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("elf", "pcs", "objdump"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.elf, args.pcs, args.objdump), indent=2, allow_nan=False))
