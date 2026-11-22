"""Replay the frozen three H264 sites on authenticated matched hard-carry hardware."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from measure_edn_serial import allocation
from measure_hard_carry import BASELINE_RECEIPT_SHA256, PROTOCOL_SHA256, SCHEMA
from shared_carry_policy import replay as replay_policy
from verify_edn_serial import EVIDENCE_ERRORS, RESULTS, check, read, require_hash
from verify_hard_carry import verify, verify_observer_inputs

DEVELOPMENT = RESULTS / "heldout-transfer/development"
sys.path.insert(0, str(DEVELOPMENT))
from h264_serial_replay import HOOK, PROTOCOL as FIRMWARE_PROTOCOL, observe

PROTOCOL = RESULTS / "hard-carry/h264-protocol.json"
H264_PROTOCOL_SHA256 = "104b8a1bb360c2700eb2d5b8a875fd693f244b327c7aba31df1130402bfb3fee"
FIRMWARE_SHA256 = "488f5e4cb4f33730e2bb46966750ab8da9e9fcb68d4bc8cfa23976aa21b1bf6f"
HOOK_SHA256 = "1f16c3793229188f76d6a2fd221ea1318489659011129d5100306bce9b7c0adc"
INCUMBENT = DEVELOPMENT / "h264-serial-replay.json"
INCUMBENT_SHA256 = "8c90a416b4f2a864b65d81b6a8e2015441a701a84dc253239474677650cdf1c1"


def pinned(path, expected):
    require_hash(path, expected)
    return read(path)


def validate_inputs(args, result):
    worker = allocation()
    check(worker["cpu_affinity"] == sorted(os.sched_getaffinity(0)), "Worker CPU affinity changed")
    result.update(worker)
    protocol = pinned(PROTOCOL, H264_PROTOCOL_SHA256)
    firmware = pinned(FIRMWARE_PROTOCOL, FIRMWARE_SHA256)
    require_hash(HOOK, HOOK_SHA256)
    check(protocol["hardware_protocol_sha256"] == PROTOCOL_SHA256
          and all(protocol[key] == firmware[key] for key in
                  ("primary_cap_delta_lut4", "ordered_invocation_pcs_sha256", "expected_custom_completions")),
          "Three-site H264 protocol disagrees with the archived firmware proof")

    physical = pinned(args.models / "receipt.json", args.hardware_receipt_sha256)
    check(physical["schema"] == SCHEMA
          and physical["protocol_sha256"] == PROTOCOL_SHA256
          and physical["implementation_id"] == protocol["implementation_id"],
          "Hardware receipt does not describe the frozen hard-carry implementation")
    validated = pinned(args.validation, args.validation_sha256)
    check(validated["status"] in ("complete", "over_cap") and validated == verify(args.models),
          "Independent integrated validation does not reproduce")
    check(validated["cap_integrated_lut4"] == protocol["primary_cap_delta_lut4"],
          "H264 cap differs from the integrated validation")
    verify_observer_inputs(args.models, physical)

    decision = pinned(args.decision, args.decision_sha256)
    check(decision["hardware_receipt_sha256"] == args.hardware_receipt_sha256
          and decision == replay_policy(evidence=args.models, receipt_sha256=args.hardware_receipt_sha256),
          "Saved pre-replay decision does not reproduce from the authenticated evidence")
    h264 = decision["workloads"]["h264"]
    check("verified_outcomes" not in h264 and h264["selected"] in ("stock", "lut-carry", "hard-carry"),
          "H264 decision must precede observation of candidate outcomes")
    result.update(h264_protocol_sha256=H264_PROTOCOL_SHA256,
                  hardware_protocol_sha256=PROTOCOL_SHA256,
                  implementation_id=protocol["implementation_id"],
                  hardware_receipt_sha256=args.hardware_receipt_sha256,
                  hardware_validation_sha256=args.validation_sha256,
                  pre_replay_decision_sha256=args.decision_sha256,
                  pre_replay_selection=h264["selected"],
                  pre_replay_implementation_id=h264["selected_implementation_id"])
    return physical, validated


def compare(result, validated, cap):
    previous = pinned(INCUMBENT, INCUMBENT_SHA256)
    check(previous["status"] == "complete" and previous["hardware_receipt_sha256"] == BASELINE_RECEIPT_SHA256
          and previous["development_protocol_sha256"] == FIRMWARE_SHA256
          and previous["image_sha256"] == result["image_sha256"] and previous["runs"] == result["runs"],
          "H264 firmware counters, trace, output, or product checks differ from the incumbent")
    old, fresh = previous["score"], result["score"]
    check(old["cap_delta_lut4"] == fresh["cap_delta_lut4"] == cap, "Mismatched H264 scoring cap")

    ranking = []
    stock_clock = validated["stock"]["median_mhz"]
    stock_cycles = result["runs"]["stock_stock"]["window_cycles"]
    candidate_cycles = result["runs"]["candidate_three_site"]["window_cycles"]
    cycles_ratio = stock_cycles / candidate_cycles
    stock = validated["stock"]
    stock_id = stock.get("archived_mapped_netlist_sha256", stock["mapped_netlist_sha256"])
    ranking.append({"implementation": "stock", "implementation_id": stock_id, "delta_lut4": 0,
                    "within_cap": True, "clock_adjusted_speedup": 1.0})
    for name, variant, core, identity in (
        ("lut-carry", old, "lut_serial", validated["baseline_implementation_id"]),
        ("hard-carry", fresh, "hard_carry", validated["implementation_id"]),
    ):
        role = validated[core]
        delta, clock = role["lut_delta"], role["median_mhz"]
        adjustment = cycles_ratio * min(1, clock / stock_clock)
        check(variant["stock_median_mhz"] == stock_clock and variant["candidate_median_mhz"] == clock
              and variant["candidate_delta_lut4"] == delta and variant["clock_adjusted_speedup"] == adjustment,
              f"H264 score differs from the independently validated physical data for {name}")
        ranking.append({"implementation": name, "implementation_id": identity, "delta_lut4": delta,
                        "within_cap": delta <= cap, "clock_adjusted_speedup": adjustment})
    feasible = [row for row in ranking if row["within_cap"]]
    best = min(feasible, key=lambda row: (-row["clock_adjusted_speedup"], row["implementation"] != "stock",
                                         row["delta_lut4"], row["implementation_id"]))
    result.update(incumbent_h264_receipt_sha256=INCUMBENT_SHA256, matched_scores=ranking,
                  best_implementation=best["implementation"], best_implementation_id=best["implementation_id"],
                  best_feasible=best["clock_adjusted_speedup"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("models", "include", "validation", "decision", "output"):
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve(), required=True)
    for name in ("hardware-receipt-sha256", "validation-sha256", "decision-sha256"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    start = monotonic()
    result = {"schema": "isaforge-h264-hard-carry-replay-v1", "scope": "post-holdout development only",
              "new_hardware_builds": 0, "status": "failed"}
    with args.output.open("x") as stream:
        try:
            physical, validated = validate_inputs(args, result)
            observe(args, result, start, physical)
            result["source_sha256"][Path(__file__).name] = sha256(Path(__file__).read_bytes()).hexdigest()
            compare(result, validated, physical["cap_integrated_lut4"])
            result["status"] = "complete"
        except (*EVIDENCE_ERRORS, subprocess.SubprocessError) as error:
            result["error"] = str(error)
        result["wall_seconds"] = monotonic() - start
        stream.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return int(result["status"] != "complete")


if __name__ == "__main__":
    raise SystemExit(main())
