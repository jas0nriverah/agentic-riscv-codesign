"""Append a verified shared serial measurement to rank-next's attempt history."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import replay_selection_headroom as ranking
import measure_edn_serial as driver
import verify_edn_serial as audit
from shared_serial import evaluate
from measure_crc32_joint import check


PROGRAM = {
    "edn-fir-unrolled": "edn", "matmult-int": "matmult-int",
    **dict.fromkeys(driver.FOUR_PROGRAMS, "matmult-int"),
}


def timed_pcs_sha256(workload):
    software = audit.RESULTS / "software"
    if workload == "edn-fir-unrolled":
        fir, sha = ranking.cycle.strict_json(software / "edn-fir-unroll.json", dict, "FIR software receipt")
        check(sha == audit.FIR_RECEIPT_SHA256, "FIR software receipt differs from its pin")
        return fir["variants"]["unrolled"]["pico_roi_pcs_sha256"]
    if workload == "matmult-int":
        spec, sha = ranking.cycle.strict_json(driver.MATMULT_SPEC, dict, "Matmult transfer specification")
        check(sha == driver.MATMULT_SPEC_SHA256, "Matmult transfer specification differs from its pin")
        blocked, sha = ranking.cycle.strict_json(software / "matmult-two-column.json", dict, "Matmult software receipt")
        check(sha == spec["blocked_receipt_sha256"], "Matmult software receipt differs from its pin")
        return blocked["rows"]["blocked"]["stock_roi_pcs_sha256"]
    return driver.four_column_receipts(workload)[2]["stock_roi_pcs_sha256"]


def append_attempt(selection_path, proof_path, evidence, receipt_sha256, workload, attempts=None):
    """Use only authenticated runs for the exact requested implementation, firmware and trace."""
    selection, selection_sha = ranking.cycle.strict_json(selection_path, dict, "rank-next decision")
    kind = {"request_build": "next_request", "awaiting_outcome": "pending_request"}.get(selection.get("status"))
    check(kind is not None and selection.get("program") == PROGRAM[workload], "Expected a pending rank-next request for this workload")
    request = selection[kind]
    proof_keys = ("stock_flat_sha256", "timed_pcs_sha256")
    stock_context = {key: selection[key] for key in proof_keys}
    candidate, details = ranking.signed16_inventory(proof_path, [stock_context], selection["program"], 0)
    check(candidate is not None and details["sites_sha256"] == selection["signed16_serial"]["sites_sha256"],
          "Signed-16 proof differs from the selected inventory")
    binding = {"candidate_id": candidate.identity, "formula": candidate.formula,
               "build": candidate.implementation_id, "implementation_id": candidate.implementation_id,
               "replacement_kind": candidate.replacement_kind,
               "candidate_firmware_sha256": candidate.candidate_firmware_sha256, **stock_context}
    check(all(request.get(key) == value for key, value in binding.items()),
          "The rank-next request differs from the proved serial firmware or implementation")

    history, history_sha = ([], None) if attempts is None else ranking.cycle.strict_json(attempts, list, "attempt history")
    check(history_sha == selection["attempt_history_sha256"] and len(history) == selection["requests_already_made"],
          "Attempt history differs from the prefix used by rank-next")
    if kind == "pending_request":
        check(history and isinstance(history[-1], dict) and history[-1].get("candidate_id") == candidate.identity,
              "Expected a pending attempt for this serial request")
        history = history[:-1]

    evaluation = evaluate(evidence, receipt_sha256=receipt_sha256)
    physical = evaluation["physical"]
    check(physical and physical["trusted_receipt_pin_checked"]
          and physical["manifest_sha256"] == details["manifest_sha256"]
          and physical["candidate_builds_spent"] == 1,
          "Physical bundle has no verified measurement of the frozen serial implementation")
    row = evaluation["workloads"].get(workload)
    receipt, observed_sha = ranking.cycle.strict_json(evidence / "receipt.json", dict, "measurement receipt")
    check(observed_sha == receipt_sha256 and row and workload in receipt.get("workloads", {}),
          "Physical bundle lacks recorded runs for this workload")
    _, stock_image, _, custom_image, _ = driver.ADDITIONAL_RUNS[workload]
    hashes = receipt["workloads"][workload]["files_sha256"]
    check(hashes[stock_image] == stock_context["stock_flat_sha256"]
          and hashes[custom_image] == candidate.candidate_firmware_sha256
          and timed_pcs_sha256(workload) == stock_context["timed_pcs_sha256"],
          "Measured firmware or timed trace differs from the rank-next request")

    cap, incumbent = selection["cap"], selection["observed_best_speedup"]
    stock_cycles = row["stock"]["window_cycles"]
    stock_mhz = physical["cores"]["stock"]["median_mhz"]
    check(selection["stock_cycles"] == stock_cycles and (
        "stock_mhz" not in selection or Fraction(str(selection["stock_mhz"])) == Fraction(str(stock_mhz))
    ), "Measured stock cycles or median clock differ from the rank-next baseline")
    attempt = {
        **binding, "program": selection["program"], "cap": cap, "incumbent": incumbent,
        "stock_cycles": stock_cycles, "stock_mhz": stock_mhz,
        "measurement_receipt_sha256": receipt_sha256, "selection_sha256": selection_sha,
        "signed16_sites_sha256": details["sites_sha256"], "measurement_workload": workload,
    }
    if selection.get("retained_input_root", False):
        attempt["retained_input_root"] = True
    if row["status"] == "inconclusive":
        check(receipt["workloads"][workload]["status"] == "inconclusive" and "error" in receipt["workloads"][workload],
              "Measurement lacks a verified workload failure")
        attempt.update(action="failed_simulation", verified=False, reason=row["reason"])
    else:
        check(row["run_source"] == "measurement", "Expected raw matched simulator runs in the measurement bundle")
        clocks = [physical["cores"]["candidate"]["seed_mhz"][str(seed)] for seed in physical["route_seeds"]]
        cycles, delta = row["candidate"]["window_cycles"], physical["delta_integrated_lut4"]
        stage = ranking.competitive_stage(stock_cycles, stock_mhz, incumbent, cap, cycles, delta, clocks)
        attempt.update(action="completed" if stage == "verify" else stage, verified=stage == "verify",
                       cycles=cycles, lut_delta=delta, seed_mhz=clocks)
        if stage == "verify":
            stock_period = 1000 / stock_mhz
            candidate_period = max(stock_period, 1000 / ranking.median(clocks))
            attempt["speedup"] = round(stock_cycles * stock_period / (cycles * candidate_period), 4)
            ranking.validate_completed_score(attempt, incumbent, cap)
    return [*history, attempt]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("selection", "proof", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--receipt-sha256", required=True, help="Trusted original measurement receipt digest")
    parser.add_argument("--workload", required=True, choices=PROGRAM)
    parser.add_argument("--attempts", type=Path, help="Prior attempt history passed to rank-next")
    parser.add_argument("--output", type=Path, help="New JSON file for rank-next --attempts")
    args = parser.parse_args()
    try:
        document = json.dumps(append_attempt(selection_path=args.selection, proof_path=args.proof,
                                             evidence=args.evidence, receipt_sha256=args.receipt_sha256,
                                             workload=args.workload, attempts=args.attempts), indent=2, allow_nan=False)
        if args.output is None:
            print(document)
        else:
            with args.output.open("x") as stream:
                stream.write(document + "\n")
    except audit.EVIDENCE_ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
