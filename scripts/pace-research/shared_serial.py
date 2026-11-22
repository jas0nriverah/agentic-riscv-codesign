"""Evaluate optimized EDN FIR and blocked Matmult on one measured serial core."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import measure_edn_serial as driver
import verify_edn_serial as audit
from measure_crc32_joint import MARKERS, check, clock_score

REPLAY_ERRORS = (*audit.EVIDENCE_ERRORS, subprocess.SubprocessError)


def baseline_rows():
    software = audit.RESULTS / "software"
    fir_path = software / "edn-fir-unroll.json"
    audit.require_hash(fir_path, audit.FIR_RECEIPT_SHA256)
    audit.require_hash(driver.MATMULT_SPEC, driver.MATMULT_SPEC_SHA256)
    spec = audit.read(driver.MATMULT_SPEC)
    matmult_path = software / "matmult-two-column.json"
    audit.require_hash(matmult_path, spec["blocked_receipt_sha256"])
    return {
        "edn-fir-unrolled": audit.read(fir_path)["variants"]["unrolled"]["stock_cpu"],
        "matmult-int": audit.read(matmult_path)["rows"]["blocked"]["stock_cpu"],
    }


def fallback(stock, reason):
    return {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0,
            "stock": stock, "stock_control": None, "candidate": None, "scores": None, "reason": reason}


def replay_workload(evidence, retained, stock, name, replay_output, workload, files):
    check(workload["stock_cpu"] == stock, f"Stock software provenance differs for {name}")
    stock_stage, stock_image, custom_stage, custom_image, _ = driver.ADDITIONAL_RUNS[name]
    replay_dir = replay_output / name
    replay_dir.mkdir()
    with tempfile.TemporaryDirectory(prefix="isaforge-shared-serial-") as scratch:
        work = Path(scratch)
        for filename, data in files.items():
            check(hashlib.sha256(data).hexdigest() == workload["files_sha256"][filename],
                  f"Firmware hash changed for {filename}")
            (work / filename).write_bytes(data)
        binaries = {}
        for role, entry in retained.items():
            path = work / f"{role}-Vcore_top"
            shutil.copyfile(evidence / entry["path"], path)
            audit.require_hash(path, entry["sha256"])
            path.chmod(0o700)
            binaries[role] = path
        runs, logs = {}, {}
        for role, stage, image, key in (
            ("stock", stock_stage, stock_image, "stock"),
            ("candidate", stock_stage, stock_image, "stock_control"),
            ("candidate", custom_stage, custom_image, "candidate"),
        ):
            command = [str(binaries[role]), image, *(workload["symbols"][marker] for marker in MARKERS),
                       str(driver.CYCLE_LIMIT)]
            log = replay_dir / f"{role}-{stage}.json"
            with log.open("xb") as stream:
                code = driver.run_stage(command, work, {"LC_ALL": "C"}, driver.STAGE_LIMIT, stream)
            check(code == 0, f"Retained simulator failed for {name}/{key} (exit {code})")
            run = audit.verify_run(log, {"stock_instret": stock["instret"]})
            if key != "candidate":
                check(run == stock, f"Retained simulator did not reproduce the stock counters for {name}/{key}")
            runs[key] = run
            logs[key] = {"log": str(log.relative_to(replay_output)), "sha256": audit.digest(log),
                         "simulator_sha256": retained[role]["sha256"], "image": image,
                         "image_sha256": workload["files_sha256"][image]}
    return runs, logs


def compare_fastest_software(result):
    """Score each supplied firmware's elapsed time against the fastest verified stock software."""
    _, _, four = driver.four_column_receipts()
    physical = result["physical"]
    for name, row in result["workloads"].items():
        matmult = name != "edn-fir-unrolled"
        best_cycles = four["stock_cpu"]["window_cycles"] if matmult else row["stock"]["window_cycles"]
        comparison = {"matched_software": "matmult-two-column" if name == "matmult-int" else name,
                      "matched_stock_cycles": row["stock"]["window_cycles"],
                      "fastest_software": driver.FOUR_PROGRAM if name == "matmult-int" else name,
                      "fastest_software_stock_cycles": best_cycles,
                      "candidate_cycles": None, "clamped_candidate_time_in_stock_cycles": None,
                      "timing_adjusted": None, "winner": "stock"}
        if physical and row.get("candidate") and row["status"] in ("complete", "over_cap"):
            cycles = row["candidate"]["window_cycles"]
            ratio = physical["retained_clock_ratio"]
            speedup = best_cycles / cycles * ratio
            comparison.update(candidate_cycles=cycles, clamped_candidate_time_in_stock_cycles=cycles / ratio,
                              timing_adjusted=speedup,
                              winner="candidate" if row["status"] == "complete" and speedup > 1 else "stock")
        row["fastest_software_comparison"] = comparison
    tested = {name: row["fastest_software_comparison"] for name, row in result["workloads"].items()}
    fir = tested["edn-fir-unrolled"]
    matmult_rows = [v for k, v in tested.items() if k != "edn-fir-unrolled" and v["candidate_cycles"] is not None]
    result["supplied_candidates_beat_fastest_software_on_both"] = (
        fir["winner"] == "candidate" and any(v["winner"] == "candidate" for v in matmult_rows)
        if fir["candidate_cycles"] is not None and matmult_rows else None)
    return result


def evaluate(evidence=None, *, receipt_sha256=None, replay_output=None, matmult_blocked=None,
             edn_fir_stock=None, edn_fir_serial=None, fir_readelf=None, matmult_four_column=None, matmult_four_column_typed=None):
    baselines = baseline_rows()
    four_images = {driver.FOUR_PROGRAM: matmult_four_column, driver.TYPED_PROGRAM: matmult_four_column_typed}
    for program, image in four_images.items():
        if image is not None:
            baselines[program] = driver.four_column_receipts(program)[2]["stock_cpu"]
    result = {
        "schema": "isaforge-shared-serial-evaluation-v1",
        "status": "inconclusive",
        "additional_candidate_builds": 0,
        "physical": None,
        "candidate_wins_both": None,
        "workloads": {name: fallback(row, "No completed frozen EDN serial measurement supplied")
                      for name, row in baselines.items()},
    }
    if evidence is None:
        return compare_fastest_software(result)

    try:
        raw_receipt = (evidence / "receipt.json").read_bytes()
        observed_sha = hashlib.sha256(raw_receipt).hexdigest()
        if receipt_sha256 is not None:
            check(receipt_sha256 == observed_sha, "Measurement receipt does not match its trusted SHA-256")
        receipt = json.loads(raw_receipt, object_pairs_hook=audit.unique_keys, parse_constant=audit.invalid_constant)
        measured = audit.verify_complete(evidence, receipt)
        raw_manifest = (evidence / "manifest.json").read_bytes()
        check(hashlib.sha256(raw_manifest).hexdigest() == audit.MANIFEST_SHA256,
              "Verified manifest changed during evaluation")
        manifest = json.loads(raw_manifest)
    except audit.EVIDENCE_ERRORS as exc:
        result["workloads"] = {name: fallback(row, str(exc)) for name, row in baselines.items()}
        return compare_fastest_software(result)

    stock, candidate = measured["stock"], measured["candidate"]
    cap, seeds, delta = manifest["cap_integrated_lut4"], manifest["route_seeds"], measured["lut_delta"]
    result["physical"] = {
        "status": measured["status"],
        "receipt_sha256": observed_sha,
        "trusted_receipt_pin_checked": receipt_sha256 is not None,
        "manifest_sha256": receipt["manifest_sha256"],
        "candidate_builds_spent": receipt["candidate_builds_spent"],
        "cap_integrated_lut4": cap,
        "delta_integrated_lut4": delta,
        "route_seeds": seeds,
        "constraint_mhz": manifest["constraint_mhz"],
        "fpga": manifest["fpga"],
        "retained_clock_ratio": min(1, candidate["median_mhz"] / stock["median_mhz"]),
        "cores": {role: {**{key: core[key] for key in ("luts", "median_mhz", "seed_mhz")},
                         "mapped_netlist_sha256": receipt["cores"][role]["mapped_netlist_sha256"],
                         "simulator_sha256": receipt["cores"][role].get("simulator_sha256")}
                  for role, core in (("stock", stock), ("candidate", candidate))},
    }
    retained = measured.get("retained_simulators")
    recorded = measured.get("workloads", {})
    for program in driver.FOUR_PROGRAMS:
        if program in recorded:
            baselines[program] = driver.four_column_receipts(program)[2]["stock_cpu"]
    ready_to_replay = replay_output is not None
    for name, baseline in baselines.items():
        row = recorded.get(name)
        if row is not None and row["status"] != "inconclusive":
            provenance = receipt["workloads"][name]
            result["workloads"][name] = {
                **row, "run_source": "measurement", "symbols": provenance["symbols"],
                "files_sha256": provenance["files_sha256"],
            }
            continue
        reason = row["reason"] if row is not None else "Measurement has no matched runs for this workload"
        if ready_to_replay:
            try:
                check(receipt_sha256 is not None, "Replay requires the measurement receipt's trusted SHA-256")
                check(retained, "Measurement has no authenticated retained simulator pair")
                check(len(os.sched_getaffinity(0)) == 1, "Replay must run with affinity to one CPU")
                encoding = manifest["encoding"]
                _, stock_image, _, custom_image, _ = driver.ADDITIONAL_RUNS[name]
                if row is not None:
                    workload = receipt["workloads"][name]
                    files = {image: (evidence / image).read_bytes() for image in (stock_image, custom_image)}
                elif name in four_images:
                    check(four_images[name] is not None, f"Replay requires --{name}")
                    workload, files = driver.prepare_four_column(four_images[name], encoding, name)
                elif name == "matmult-int":
                    check(matmult_blocked is not None, "Replay requires --matmult-blocked")
                    workload, files = driver.prepare_matmult(matmult_blocked, encoding)
                else:
                    check(all((edn_fir_stock, edn_fir_serial, fir_readelf)), "Replay requires all three FIR inputs")
                    workload, files = driver.prepare_fir(edn_fir_stock, edn_fir_serial, fir_readelf, encoding)
                run_files = {image: files[image] for image in (stock_image, custom_image)}
                runs, logs = replay_workload(evidence, retained, baseline, name, replay_output, workload, run_files)
                scores = clock_score({**stock, "run": runs["stock"]}, {**candidate, "run": runs["candidate"]},
                                     max(cap, delta), seeds)
                wins = delta <= cap and scores["timing_adjusted"] > 1.0
                result["workloads"][name] = {
                    **runs, "status": measured["status"], "run_source": "retained_simulator_replay",
                    "winner": "candidate" if wins else "stock", "best_feasible": scores["timing_adjusted"] if wins else 1.0,
                    "scores": scores, "replay_logs": logs, "symbols": workload["symbols"],
                    "files_sha256": workload["files_sha256"],
                }
                continue
            except REPLAY_ERRORS as exc:
                reason = str(exc)
        result["workloads"][name] = fallback(baseline, reason)
    matmult_name = next((name for name in reversed(driver.FOUR_PROGRAMS) if name in baselines), "matmult-int")
    rows = [result["workloads"][name] for name in ("edn-fir-unrolled", matmult_name)]
    if matmult_name in driver.FOUR_PROGRAMS:
        result["joint_comparison_workloads"] = ["edn-fir-unrolled", matmult_name]
    if all(row["status"] != "inconclusive" for row in rows):
        result["status"] = measured["status"]
        result["candidate_wins_both"] = all(row["winner"] == "candidate" for row in rows)
    return compare_fastest_software(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, help="Completed frozen driver evidence directory")
    parser.add_argument("--receipt-sha256", help="Trusted SHA-256 of the original measurement receipt")
    parser.add_argument("--replay-output", type=Path, help="New directory for optional retained-simulator replay")
    parser.add_argument("--matmult-blocked", type=Path, help="Blocked Matmult Pico flat image")
    parser.add_argument("--matmult-four-column-typed", type=Path, help="Verified typed stock Pico image for replay")
    parser.add_argument("--matmult-four-column", type=Path, help="Verified four-column stock Pico image for replay")
    parser.add_argument("--edn-fir-stock", type=Path, help="Retained unrolled EDN stock replay directory")
    parser.add_argument("--edn-fir-serial", type=Path, help="Retained FIR serial Spike replay directory")
    parser.add_argument("--fir-readelf", type=Path, help="Pinned RISC-V readelf")
    args = parser.parse_args()
    if args.replay_output is not None:
        if not (args.evidence and args.receipt_sha256):
            parser.error("--replay-output requires --evidence and --receipt-sha256")
        args.replay_output.mkdir()
    elif any((args.matmult_blocked, args.matmult_four_column, args.matmult_four_column_typed,
              args.edn_fir_stock, args.edn_fir_serial, args.fir_readelf)):
        parser.error("Firmware inputs require --replay-output")
    result = evaluate(**vars(args))
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(result["status"] == "inconclusive")


if __name__ == "__main__":
    raise SystemExit(main())
