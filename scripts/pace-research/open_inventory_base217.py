"""Rerank the full placement inventory with authenticated cached base217 descriptors."""

from collections import Counter
import json
import os

from aha_binding_choices import order
from shortlist_base217 import ARCHIVE, FROZEN, ROOT, exact_cache, overlap, predict, read, require, selection, sha

STUDY = ROOT / "results/cpu-node-pace"
MODES = ("ordinary", "early")
MATCH_FIELDS = ("formula", "full336", "selected217")


def overlap_counts(identities, matches):
    return {field: sum(matches[identity][field] for identity in identities) for field in MATCH_FIELDS}


def prefix(candidates, cap, mode, forecast):
    rows = [{"build": row["build"], "formula": row["formula"], "merged": row[mode],
             "predicted_integrated_lut4": forecast[row["candidate_id"]]} for row in candidates]
    return [row["build"] for row in order(rows, cap, bound=True)[:3]]


def audit():
    require(len(os.sched_getaffinity(0)) == 1, "Pin the replay to one allocated CPU")
    folds_path = FROZEN / "folds.json"
    cache_path = STUDY / "portable-inference/exact-cache.json"
    shortlist_path = STUDY / "base217-cycle-first-shortlist.json"
    folds, cache_reference = read(folds_path), read(cache_path)
    expected = ARCHIVE.public_inventory()
    paths = {program: STUDY / "open-inventory" / f"{program}.json" for program in folds}
    records = {program: read(path) for program, path in paths.items()}
    requests = []
    offsets = {}
    ridge_isolated = selection.model_points()
    ridge = {}
    for program, doc in records.items():
        original = {candidate.identity: (candidate.formula, candidate.finder_rank) for candidate in expected
                    if candidate.program == program}
        rows = doc["candidates"]
        require(doc["program"] == program and doc["model_source"] == f"{selection.MODEL_REV}:{selection.MODEL}"
                and doc["held_out_median_offset"] == folds[program]["median_offset"]
                and len(rows) == len(original)
                and {row["candidate_id"]: (row["formula"], row["finder_rank"]) for row in rows} == original,
                f"Unmatched inventory identities or offset for {program}")
        offsets[program] = doc["held_out_median_offset"]
        for row in rows:
            candidate = exact_cache.candidate(program, row["formula"])
            identity = candidate["candidate_id"]
            require(identity == row["candidate_id"] and row["build"] == selection.singleton_id(row["formula"]),
                    f"Wrong candidate or build identity for {program}")
            point = max(0, ridge_isolated[identity] + offsets[program]) if identity in ridge_isolated else None
            require(row["predicted_integrated_lut4"] == point, "Ridge forecast differs from archived point")
            ridge[identity] = point
            requests.append(candidate)
    exact_cache.validate_requests(requests)
    require(len(requests) == len(expected) == 348, "Unexpected inventory size")
    model = predict.load("base")
    columns, cache, hashes = exact_cache.load_index(model)
    require(hashes == cache_reference["cache_sources_sha256"]
            and len(cache) == cache_reference["distinct_validated_cache_formulas"], "Frozen cache index differs")
    hits = [row for row in requests if row["formula"] in cache]
    matrix = predict.matrix(hits, exact_cache.resolve(hits, columns, cache))
    points, _ = predict.predict(hits, matrix, "base", {"base": model})
    base = {row["candidate_id"]: max(0, row["predicted_lut4"] + offsets[row["benchmark"]]) for row in points}
    matches = overlap(hits, matrix, columns)
    shortlist = read(shortlist_path)
    control = 0
    for program, candidates in shortlist["candidate_details_by_program"].items():
        for identity, saved in candidates.items():
            require(base.get(identity) == saved["predicted_lut_delta"] and matches.get(identity) == saved["fit_overlap"],
                    f"Shortlist forecast or training overlap differs for {program}")
            control += identity in base
    model_hash = sha(ROOT / "models/base/model.joblib")
    require(model_hash == shortlist["model_sha256"], "Wrong frozen base model")

    report, totals = {}, {mode: Counter() for mode in MODES}
    for program, doc in records.items():
        rows = doc["candidates"]
        identities = [row["candidate_id"] for row in rows]
        missing = [{
            "build": row["build"], "candidate_id": row["candidate_id"], "formula": row["formula"],
            "missing_base_cache": row["candidate_id"] not in base,
            "missing_archived_ridge": ridge[row["candidate_id"]] is None,
            "positive_placement": {mode: row[mode]["modeled_cycles_saved"] > 0 for mode in MODES},
        } for row in rows if row["candidate_id"] not in base or ridge[row["candidate_id"]] is None]
        modes = {}
        for mode in MODES:
            viable = [row for row in rows if row[mode]["modeled_cycles_saved"] > 0]
            common = [row for row in viable if row["candidate_id"] in base and ridge[row["candidate_id"]] is not None]
            decisions = []
            for cap in ARCHIVE.CAPS:
                a, b = (prefix(common, cap, mode, forecast) for forecast in (ridge, base))
                first, first_three = a[:1] != b[:1], a != b
                totals[mode].update({"scenarios": 1, "first_changed": first, "first_three_order_changed": first_three,
                                     "first_three_members_changed": set(a) != set(b)})
                decisions.append({"cap": cap, "archived_ridge": a, "base217": b, "first_changed": first,
                                  "first_three_order_changed": first_three, "first_three_members_changed": set(a) != set(b)})
            modes[mode] = {"positive_placement": len(viable), "common_known_forecast_pool": len(common),
                           "common_pool_fit_overlap": overlap_counts([r["candidate_id"] for r in common], matches),
                           "decisions": decisions}
        report[program] = {"entries": len(rows), "base217_cache_hits": sum(i in base for i in identities),
                           "archived_ridge_points": sum(ridge[i] is not None for i in identities),
                           "held_out_median_offset": offsets[program],
                           "base217_fit_overlap": overlap_counts([i for i in identities if i in base], matches),
                           "unmatched_forecasts": missing, "placement_modes": modes}
    return {
        "schema": "isaforge.open_inventory_base217.v1",
        "scope": "Archived ridge versus frozen base217 on identical known-forecast pools. Report request changes only.",
        "input_sha256": {str(path.relative_to(ROOT)): sha(path) for path in
                         (*paths.values(), cache_path, shortlist_path, folds_path)},
        "model_sha256": model_hash, "shortlist_point_and_overlap_parity": control,
        "point_records_sha256": exact_cache.digest(exact_cache.inventory_bytes(points)),
        "inventory_entries": len(requests), "base217_cache_hits": len(hits),
        "archived_ridge_points": sum(point is not None for point in ridge.values()),
        "shared_forecast_entries": sum(ridge[i] is not None for i in base),
        "distinct_inventory_formulas": len({row["formula"] for row in requests}),
        "distinct_cached_formulas": len({row["formula"] for row in hits}),
        "base217_fit_overlap": overlap_counts(base, matches),
        "out_of_training_feature_range": sum(row["outside_training_feature_ranges"] > 0 for row in points),
        "fits": 0, "native_extractions": 0, "builds": 0,
        "totals_by_placement_mode": {mode: dict(result) for mode, result in totals.items()},
        "programs": report,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=1, allow_nan=False))
