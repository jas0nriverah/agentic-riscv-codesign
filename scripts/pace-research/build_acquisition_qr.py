"""Replay frozen empirical singleton acquisition against the three observed QR pilot builds."""

import json
import os
from dataclasses import asdict
from functools import lru_cache
from statistics import median
import subprocess

from build_acquisition import POLICIES, PROTOCOL, ROOT, STUDY, Request, archive, calibrate, pick
from exact_cache import candidate, load_index, predict, resolve
from hw.engine.cycle_cost import estimated_cycles_saved
import replay_cycle_selection as selection
from shortlist_base217 import overlap

PROGRAM = "qrduino"
NATIVE = ROOT / "results/pace-cycle-selection/native"
PIN = "386ab936e667f3f8ae85c2706f46c910aa8ffbc9"
OUT = STUDY / "build-acquisition"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def bytes_at(revision, relative):
    return subprocess.check_output(["git", "show", f"{revision}:{relative}"], cwd=ROOT, timeout=30)


def pinned_native(name):
    path = NATIVE / name
    contents = path.read_bytes()
    check(contents == bytes_at(PIN, path.relative_to(ROOT)), f"Different QR pilot input {name}")
    return json.loads(contents)


def censoring_trial(pool, samples, stock_cycles, cap, allowance, policy, measure, measured_ids):
    remaining, attempts = list(pool), []
    incumbent, winner = 1.0, None
    for _ in range(allowance):
        if not remaining:
            break
        c, gain = pick(remaining, samples, stock_cycles, cap, incumbent, policy)
        if c is None:
            break
        entry = {"candidate_id": c.identity, "formula": c.formula, "build": selection.singleton_id(c.formula),
                 "predicted_mean_improvement": gain}
        if c.identity not in measured_ids:
            attempts.append({**entry, "status": "censored_unmeasured", "observed_outcome": None})
            break
        result = measure(c.identity)
        status = archive.status(result, cap)
        attempts.append({**entry, "status": status, "observed_outcome": result})
        if status == "feasible_faster" and result["speedup"] > incumbent:
            incumbent, winner = result["speedup"], result["build"]
        remaining.remove(c)
    censored = bool(attempts and attempts[-1]["status"] == "censored_unmeasured")
    return {"requests": attempts, "requested_slots": len(attempts), "observed_paid_slots": len(attempts) - censored,
            "censored": censored, "stopped_by_policy": not censored and bool(remaining) and len(attempts) < allowance,
            "best_verified_so_far": incumbent, "verified_winner_so_far": winner,
            "terminal_verified_score": None if censored else incumbent}


def replay():
    check(len(os.sched_getaffinity(0)) == 1, "Pin replay to one allocated CPU")
    protocol_path = OUT / "protocol.md"
    check(protocol_path.read_bytes() == bytes_at(PROTOCOL, protocol_path.relative_to(ROOT)),
          "Fixed acquisition protocol differs")
    spec_path = ROOT / "results/pace-hardware-selection/pilot-spec.json"
    spec = json.loads(spec_path.read_bytes())
    source = bytes_at(spec["input_git_revision"], spec["candidate_path"])
    check(archive.digest(source) == spec["candidate_file_sha256"], "Frozen 124-candidate inventory differs")
    frozen = [candidate(PROGRAM, row["formula"]) for row in json.loads(source)]
    identities = [row["candidate_id"] for row in frozen]
    check(archive.digest(json.dumps(identities, separators=(",", ":")).encode()) == spec["candidate_id_list_sha256"],
          "Frozen candidate identity order differs")
    excluded = {row["formula"] for row in frozen}
    placement_path = NATIVE / "placement.csv"
    check(placement_path.read_bytes() == bytes_at(PIN, placement_path.relative_to(ROOT)), "QR placement differs")
    inventory, _ = selection.placement_inventory(archive.rows(placement_path), PROGRAM)
    check(len(inventory) == len(excluded) == spec["candidate_count"] == 124
          and [row.identity for row in inventory] == identities, "Frozen QR placement roster differs")
    pool = archive.shortlist(inventory)[PROGRAM]
    check(len(pool) == 10, "Frozen QR shortlist differs")

    stock_receipt = pinned_native("stock.json")
    stock = stock_receipt["stock"][PROGRAM]
    stock_cycles = int(stock["cycles"])
    stock_mhz = stock_receipt["stock_median_mhz"]
    check(stock_receipt["config"] == archive.CONFIG and stock["match"] == "True"
          and set(stock_receipt["stock_clock_mhz"]) == set(map(str, range(1, 11)))
          and stock_mhz == median(stock_receipt["stock_clock_mhz"].values())
          and stock_receipt["verified_candidate_file_sha256"] == spec["candidate_file_sha256"], "Wrong QR stock receipt")
    native_requests = pinned_native("requests.json")
    pilot = pinned_native("pilot.json")
    cap, allowance = native_requests["cap"], native_requests["allowance"]
    check(native_requests["program"] == pilot["program"] == PROGRAM
          and native_requests["config"] == pilot["configuration"] == archive.CONFIG
          and cap == pilot["cap"] == spec["primary_integrated_cap_lut4"] == 250
          and allowance == spec["builds_per_policy"] == pilot["physical_builds"] == 3,
          "QR pilot budget differs")
    frequency = native_requests["policies"]["frequency"]
    measured_ids = {row["candidate_id"] for row in frequency}
    check(len(measured_ids) == allowance and measured_ids <= {c.identity for c in pool}
          and [row["formula"] for row in frequency] ==
          [row["formula"] for row in pilot["policies"]["frequency"]["attempts"]], "Measured roster differs")

    baseline_path = ROOT / "hw/results/baseline.csv"
    sweep_path = archive.RESULTS / "sweep-top10-placeable.csv"
    baseline = {r["benchmark"]: r for r in archive.rows(baseline_path)}
    sweep = archive.rows(sweep_path)
    offset, support = selection.overhead_fold(PROGRAM, excluded, sweep, selection.isolated_training_labels())
    check(offset == native_requests["median_offset"] == 45.5
          and [row["build"] for row in support] == native_requests["calibration_builds"],
          "Established held-out area offset differs")
    archived_short = archive.shortlist(archive.public_inventory())
    archive_point_path = OUT / "points.json"
    archive_points = json.loads(archive_point_path.read_bytes())
    model = predict.load("base")
    columns, cache, hashes = load_index(model)
    cached = json.loads((STUDY / "portable-inference/exact-cache.json").read_bytes())
    check(archive_points["model_sha256"] == predict.MODELS["base"][0]
          and archive_points["cache_sha256"] == cached["cache_sources_sha256"] == hashes,
          "Different frozen model or descriptor archive")
    short = [c for rows in archived_short.values() for c in rows]
    check([(c.program, c.identity, c.formula) for c in short] ==
          [(r["benchmark"], r["candidate_id"], r["formula"]) for r in archive_points["requests"]],
          "Frozen calibration predictions differ from archived shortlist")
    points = {r["candidate_id"]: r["isolated_lut4"] for r in archive_points["requests"]}
    sweep_index = {(r["program"], r["formula"]): r for r in sweep}
    samples = calibrate(PROGRAM, excluded, archived_short, points, baseline,
                        lambda c: archive.open_build(c, sweep_index[c.program, c.formula], baseline))
    check(not excluded.intersection(s.formula for s in samples), "QR leaked into calibration")

    requests = [candidate(PROGRAM, c.formula) for c in pool]
    hits = [row for row in requests if row["formula"] in cache]
    matrix = predict.matrix(hits, resolve(hits, columns, cache))
    prediction, _ = predict.predict(hits, matrix, "base", {"base": model})
    qr_points = {row["candidate_id"]: row["predicted_lut4"] for row in prediction}
    fit = overlap(hits, matrix, columns)
    candidates = []
    for c in pool:
        point = qr_points.get(c.identity)
        middle = estimated_cycles_saved(c.formula, c.size, c.saved)
        upper = estimated_cycles_saved(c.formula, c.size, c.saved, upper_bound=True)
        check(0 <= middle <= upper < stock_cycles, "Invalid QR local cycle model")
        candidates.append(Request(c.identity, c.formula, point, max(0.0, point + offset) if point is not None else None,
                                  middle, upper, c.saved))
    lookup = {c.identity: c for c in pool}
    opened_files = {}

    @lru_cache(maxsize=None)
    def measure(identity):
        check(identity in measured_ids, "Attempted to reveal an unmeasured QR result")
        c = lookup[identity]
        core = selection.singleton_id(c.formula)
        path = NATIVE / f"{core}.json"
        data = pinned_native(path.name)
        row = data["row"]
        expected = next(r for r in pilot["policies"]["frequency"]["attempts"] if r["formula"] == c.formula)
        clocks = data["fmax_mhz"]
        clock = median(clocks.values())
        cycles, delta, score = row["candidate_cycles"], data["luts"]["delta"], row["speedup"]
        check(data["build"] == core and data["config"] == archive.CONFIG
              and data["request_sha256"] == archive.digest((NATIVE / "requests.json").read_bytes())
              and data["candidate_id"] == row["candidate_id"] == c.identity
              and data["formula"] == row["formula"] == c.formula
              and data["verified"] and data["stock_unchanged"] and data["status"] == expected["status"] == "verified"
              and bool(data["micro"]["runs"]) and all(v["ok"] for v in data["micro"]["runs"].values())
              and set(clocks) == set(map(str, range(1, 11)))
              and row["baseline_cycles"] == stock_cycles and data["instret_saved"] == c.saved
              and data["luts"]["baseline"] == int(stock["luts"])
              and delta == row["luts"] - int(stock["luts"]) == expected["lut_delta"]
              and (cycles, clock, score) == (expected["cycles"], expected["routed_mhz"], expected["speedup"])
              and abs(stock_cycles / cycles * min(1, clock / stock_mhz) - score) < 0.00011,
              f"Unmatched QR result {core}")
        opened_files[path.name] = archive.digest(path.read_bytes())
        return {"build": core, "verified": True, "lut_delta": delta, "cycles": cycles, "routed_mhz": clock,
                "clock_ratio": min(1, clock / stock_mhz), "speedup": score}

    arms = {policy: censoring_trial(candidates, samples, stock_cycles, cap, allowance, policy, measure, measured_ids)
            for policy in POLICIES}
    files = (protocol_path, archive_point_path, spec_path, placement_path, NATIVE / "pilot.json", NATIVE / "stock.json",
             NATIVE / "requests.json", baseline_path, sweep_path)
    return {
        "schema": "isaforge.build_acquisition_qr.v1", "protocol_commit": PROTOCOL, "pilot_archive_revision": PIN,
        "configuration": archive.CONFIG, "program": PROGRAM, "cap": cap, "allowance": allowance,
        "input_sha256": {str(p.relative_to(ROOT)): archive.digest(p.read_bytes()) for p in files},
        "revealed_pilot_receipt_sha256": dict(sorted(opened_files.items())),
        "model_sha256": predict.MODELS["base"][0], "descriptor_support": len(hits),
        "stock_cycles": stock_cycles, "local_stock_mhz": stock_mhz, "held_out_area_offset": offset,
        "excluded_qr_formulas": len(excluded), "historical_known_outcomes": len(measured_ids),
        "historical_unmeasured_outcomes": len(pool) - len(measured_ids),
        "calibration_distinct_cores": len(samples), "calibration": [asdict(s) for s in samples],
        "candidates": [{**asdict(c), "fit_overlap": fit.get(c.identity)} for c in candidates],
        "policies": arms, "fits": 0, "native_extractions": 0, "new_hardware_builds": 0,
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=1, allow_nan=False))
