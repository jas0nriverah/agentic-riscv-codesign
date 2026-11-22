"""Price the frozen EDN singleton against a verified zero-LUT software alternative."""

import argparse
import csv
import json
from pathlib import Path

from edn_narrow_headroom import EXPERIMENT, ROOT, SOFTWARE, digest, read
from hw.engine.cycle_cost import software_cycle_headroom
from hw.engine.route_gate import feasible_score, read_stock_baseline
from verify_edn_serial import verify

SWEEP = ROOT / "hw/engine/results/sweep-top10-placeable.csv"
BASE = ROOT / "hw/results/baseline.csv"
CAPS = (100, 250, 500, 750)


def compare(software_cycles, candidate_cycles, candidate_clock_ratio, integrated_delta, cap):
    """Compare two verified same-workload configurations under the repository timing rule."""
    if (any(type(x) is not int for x in (software_cycles, candidate_cycles, integrated_delta, cap))
            or min(software_cycles, candidate_cycles) <= 0 or cap < 0
            or not 0 < candidate_clock_ratio < float("inf")):
        raise ValueError("Invalid software or hardware measurements")
    speed = software_cycles / candidate_cycles * min(1, candidate_clock_ratio)
    wins = integrated_delta <= cap and speed > 1
    return {"timing_speedup_relative_to_software": speed, "best_verified_speedup": speed if wins else 1.0,
            "winner": "candidate" if wins else "software"}


def replay(software, evidence=None):
    sw = read(software)
    base = read_stock_baseline(BASE, "edn")
    old = read(SOFTWARE / "edn-stock-double.json")
    pins = sw["variants"]
    prepared = read(EXPERIMENT / "prepared.json")
    headroom_file = EXPERIMENT / "headroom.json"
    forecast = read(headroom_file)
    finder_file = SOFTWARE / "edn-stock-double-finder.json"
    finder = read(finder_file)
    if (sw["frozen_edn_spec_sha256"] != digest((EXPERIMENT / "prepared.json").read_bytes())
            or prepared["inputs_sha256"]["headroom.json"] != digest(headroom_file.read_bytes())
            or forecast["inputs_sha256"][finder_file.name] != digest(finder_file.read_bytes())
            or forecast["inputs_sha256"]["edn-stock-double.json"] != digest((SOFTWARE / "edn-stock-double.json").read_bytes())
            or not (forecast["firmware_sha256"] == finder["control_elf_sha256"] == old["provenance"]["control_spike_elf_sha256"])
            or prepared["files_sha256"]["stock.bin"] != pins["stock"]["pico_flat_sha256"]
            or pins["stock"]["ordinary_finder"]["inventory_sha256"] != finder["updated_inventory_sha256"]
            or pins["stock"]["pico_roi_pcs_sha256"] != finder["stock_roi_pc_sha256"]):
        raise ValueError("Frozen EDN candidate inventory or firmware does not match the software comparison")
    if (sw["configuration"] != old["configuration"] or sw["delta_integrated_lut4"] != 0
            or not sw["spike"]["all_ordered_timed_mul_operands_and_results_equal"]
            or not sw["spike"]["all_ordered_timed_fir_output_stores_equal"]
            or old["stock"]["window_cycles"] != int(base["cycles"])
            or pins["stock"]["stock_cpu"] != old["control"]
            or sw["tool_sha256"]["stock_observer"] != old["provenance"]["observer_executable_sha256"]
            or pins["stock"]["pico_flat_sha256"] != old["provenance"]["control_pico_flat_sha256"]):
        raise ValueError("EDN software comparison differs from the matched baseline")
    for name, v in pins.items():
        if (v["stock_cpu"]["exit_word"] != 1 or v["stock_cpu"]["error"] is not None
                or v["pico_roi_pcs_sha256"] != sw["spike"][name]["ordered_roi_pcs_sha256"]
                or v["stock_cpu"]["instret"] != sw["spike"][name]["roi_commits"] + 1):
            raise ValueError(f"Unverified {name} firmware")
    software_cycles = pins["unrolled"]["stock_cpu"]["window_cycles"]
    if software_cycles >= forecast["stock_cycles"] or pins["stock"]["stock_cpu"]["window_cycles"] != forecast["stock_cycles"]:
        raise ValueError("Unroll must improve the verified reference used by the frozen candidates")

    with SWEEP.open(newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["program"] == "edn"]
    archive = []
    for r in rows:
        build = Path(r["build"]).name
        record = read(ROOT / "hw/engine/results/builds" / (build + ".json"))
        area = int(r["lut_delta"])
        score = feasible_score(record, base, "edn", max(0, area))
        cycles = record["programs"]["edn"]["cycles"]
        if (record["id"] != build or record["slots"][0]["formula"] != r["formula"]
                or record["luts"]["delta"] != area or max(1, float(r["speedup"])) != score):
            raise ValueError(f"Unmatched archived core {build}")
        archive.append({"build": build, "formula": r["formula"], "lut_delta": area,
                        "measured_candidate_cycles": cycles, "reported_historical_speedup": float(r["speedup"]),
                        "cycle_only_ceiling_relative_to_software": software_cycles / cycles})
    ordinary = forecast["ordinary_singletons"]
    contenders = [r["formula"] for r in ordinary if software_cycle_headroom(
        forecast["stock_cycles"], software_cycles, r["occurrence_savings_upper"])["could_beat_software_at_stock_clock"]]
    serial = forecast["serial"]
    serial_headroom = software_cycle_headroom(forecast["stock_cycles"], software_cycles, serial["modeled_cycles_saved"])
    best = pins["unrolled"]["ordinary_finder"]["best_cycle_saving_ceiling"]
    new_headroom = software_cycle_headroom(software_cycles, software_cycles, best["occurrence_savings_upper"])
    serial_cycles = sw["serial_headroom"]["unrolled_candidate_estimated_cycles"]
    projected = software_cycle_headroom(software_cycles, software_cycles, software_cycles - serial_cycles)
    area_point = serial["screening_point_including_historical_reserve"]
    # Apply the previous certification rule only where the serial candidate dominates
    # even the most optimistic conventional point at the assumed clock.
    requests = {
        str(cap): ("serial_signed_mul16" if area_point <= cap and projected["could_beat_software_at_stock_clock"]
                   and serial_cycles < new_headroom["optimistic_candidate_cycles"] else None) for cap in CAPS
    }
    result = {"program": "edn", "software_cycles": software_cycles, "stock_configuration": sw["configuration"],
              "software_receipt_sha256": digest(software.read_bytes()), "archive_sweep_sha256": digest(SWEEP.read_bytes()),
              "archive": archive, "archive_by_cap": {
                  str(cap): {"within_cap": sum(r["lut_delta"] <= cap for r in archive),
                             "could_beat_software_even_at_stock_clock": sum(
                                 r["lut_delta"] <= cap and r["cycle_only_ceiling_relative_to_software"] > 1
                                 for r in archive)} for cap in CAPS},
              "prior_firmware_prebuild": {"finder_formulas": len(ordinary), "could_beat_software_at_ceiling": contenders,
                  "serial_estimated_cycles": serial["projected_cycles"],
                  "required_retained_clock_ratio": serial_headroom["required_clock_ratio"],
                  "frozen_prepared_manifest_sha256": sw["frozen_edn_spec_sha256"]},
              "unrolled_prebuild": {**sw["serial_headroom"], "screening_estimated_integrated_lut4": area_point,
                  "one_build_request_by_cap": requests, "best_ordinary_finder_upper": {
                  "formula": best["formula"], **new_headroom}}, "measured_serial_comparison": None}
    if evidence:
        measured = verify(evidence)
        if measured["status"] not in ("complete", "over_cap"):
            raise ValueError("Incomplete EDN hardware evidence: " + measured["reason"])
        stock, candidate = measured["stock"], measured["candidate"]
        result["measured_serial_comparison"] = {
            "frozen_protocol_score": measured["candidate_scores"]["timing_adjusted"],
            "lut_delta": measured["lut_delta"], "primary_cap": 250,
            **compare(software_cycles, candidate["run"]["window_cycles"],
                      candidate["median_mhz"] / stock["median_mhz"], measured["lut_delta"], 250)}
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--software", type=Path, default=SOFTWARE / "edn-fir-unroll.json")
    p.add_argument("--evidence", type=Path, help="Completed frozen EDN hardware measurement directory")
    args = p.parse_args()
    print(json.dumps(replay(args.software, args.evidence), indent=2, allow_nan=False))
