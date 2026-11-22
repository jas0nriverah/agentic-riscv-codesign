"""Audit same-upstream-source Linux descriptors over the frozen SHA finder inventory."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import exact_cache
from portable_descriptors import extract_linux, json_sha, np, predict, require, runtime, sha, vector_changes

ROOT = exact_cache.ROOT
RESULTS = ROOT / "results/cpu-node-pace/portable-inference"
EXACT_SOURCE = RESULTS / "exact-source"


def frozen_build():
    frozen = EXACT_SOURCE / "sha-extended-protocol.json"
    protocol = json.loads(frozen.read_text())
    build = EXACT_SOURCE / "build.json"
    require(sha(build) == protocol["linux_build_receipt_sha256"], "Independent Linux build receipt differs")
    return protocol, json.loads(build.read_text())


def linux_matrix(rows, tool, cad):
    with TemporaryDirectory(prefix="isaforge-exact-source-", dir="/tmp") as temp:
        path = Path(temp) / "features.json"
        extract_linux(rows, {"tool": tool}, cad, path)
        diagnostic = json.loads(path.read_text())
    require(diagnostic["tool"] == tool["frozen_tool"], "Linux descriptor provenance differs")
    # The feature extractor authenticates formula input and drops workload IDs.
    require([record["formula"] for record in diagnostic["records"]] == [row["formula"] for row in rows],
            "Exact-source extractor changed formula identity or order")
    for row, record in zip(rows, diagnostic["records"], strict=True):
        record["candidate_id"] = row["candidate_id"]
    return predict.matrix(rows, diagnostic)


def audit(inventory, cad):
    protocol, build_data = frozen_build()
    build = EXACT_SOURCE / "build.json"
    execution = protocol["execution"]
    require(len(os.sched_getaffinity(0)) == execution["workers"] == 1, "Pin the descriptor audit to one CPU")
    identity = protocol["frozen_input"]
    require(sha(inventory) == identity["sha256"], "Inventory differs from the preregistered SHA finder")
    formulas = [record["formula"] for record in json.loads(inventory.read_text())]
    require(len(set(formulas)) == len(formulas) == identity["count"]
            and json_sha(formulas) == identity["ordered_candidates_sha256"], "Candidate identity or order differs")
    rows = [exact_cache.candidate(protocol["workload"], f) for f in formulas]
    tool = build_data["pin"]
    require(sha(RESULTS / "exact-cache.json") == protocol["archive"]["exact_cache_receipt_sha256"],
            "Exact-cache receipt differs")
    models = {name: predict.load(name) for name in predict.MODELS}
    require(all(model.frozen_tool == build_data["deployed_model_tool"] and model.frozen_tool != tool["frozen_tool"]
                for model in models.values()), "Release tool or Linux tool identity differs")
    columns, index, sources = exact_cache.load_index(models["base"])
    matched = [i for i, formula in enumerate(formulas) if formula in index]
    missing = [formula for formula in formulas if formula not in index]
    require(len(matched) == protocol["archive"]["overlaps"] and sorted(missing) == sorted(protocol["archive"]["misses"]),
            "Expected 67 verified archive hits and the original eight cache misses")
    paired = [rows[i] for i in matched]
    old = predict.matrix(paired, exact_cache.resolve(paired, columns, index))
    fresh = linux_matrix(rows, tool, cad)
    selected = runtime.mapping_indices()
    comparison = {}
    records = []
    lookup = dict(zip(matched, old, strict=True))
    for i, row in enumerate(rows):
        before = lookup.get(i)
        records.append({
            **row,
            "linux_full336_sha256": json_sha(fresh[i].tolist()),
            "linux_selected217_sha256": json_sha(fresh[i, selected].tolist()),
            "archive_full336_sha256": json_sha(before.tolist()) if before is not None else None,
            "archive_selected217_sha256": json_sha(before[selected].tolist()) if before is not None else None,
            "different_columns": vector_changes(before, fresh[i], columns, selected) if before is not None else None,
            "isolated_points_lut4": {},
        })
    for name in ("base", "coverage", "scoped"):
        linux_points, linux_routes = predict.predict(rows, fresh, name, models)
        archive_points, archive_routes = predict.predict(paired, old, name, models)
        require([linux_routes[i] for i in matched] == archive_routes, f"{name} formula routing changed")
        archived_points = dict(zip(matched, archive_points, strict=True))
        deltas = []
        for i, record in enumerate(records):
            linux_point = linux_points[i]["predicted_lut4"]
            archive_point = archived_points[i]["predicted_lut4"] if i in archived_points else None
            delta = linux_point - archive_point if archive_point is not None else None
            if delta is not None:
                deltas.append(abs(delta))
            record["isolated_points_lut4"][name] = {"linux": linux_point, "archive": archive_point, "delta": delta}
        comparison[name] = {"exact_points": sum(delta == 0 for delta in deltas), "max_abs_lut4_delta": max(deltas)}
    return {
        "schema": "isaforge-exact-source-sha-extended-v1",
        "protocol_sha256": sha(EXACT_SOURCE / "sha-extended-protocol.json"), "inventory_sha256": identity["sha256"],
        "linux_build_receipt_sha256": sha(build),
        "release_tool": models["base"].frozen_tool, "diagnostic_linux_tool": tool["frozen_tool"],
        "observed_runtime_environment": {key: os.getenv(key) for key in build_data["runtime_environment"]},
        "frozen_cache_source_sha256": sources,
        "candidate_count": len(rows), "archive_overlap_count": len(matched), "no_archive_comparator_count": len(missing),
        "exact_full336": sum(not records[i]["different_columns"] for i in matched),
        "exact_selected217": sum(not any(col["selected217"] for col in records[i]["different_columns"]) for i in matched),
        "predictions": comparison, "rows": records,
        "scope": (
            "Predeclared SHA development workload. Linux-only isolated point diagnostics are uncalibrated. "
            "An unseen or uncached formula has no original descriptor parity result. No target maps, fits, or release pin changes."
        ),
    }


def mixed_points(rows, model, columns, index, tool, cad):
    """Emit research-only points, retaining release provenance row by row."""
    exact_cache.validate_requests(rows)
    matrix = np.empty((len(rows), len(columns)), dtype=float)
    cache_positions = [i for i, row in enumerate(rows) if row["formula"] in index]
    cold_positions = [i for i, row in enumerate(rows) if row["formula"] not in index]
    if cache_positions:
        cached = [rows[i] for i in cache_positions]
        matrix[cache_positions] = predict.matrix(cached, exact_cache.resolve(cached, columns, index))
    if cold_positions:
        # Repeated formulas across programs have distinct IDs but identical descriptors.
        misses = {rows[i]["formula"]: rows[i] for i in cold_positions}
        cold_matrix = linux_matrix(list(misses.values()), tool, cad)
        vectors = dict(zip(misses, cold_matrix, strict=True))
        matrix[cold_positions] = [vectors[rows[i]["formula"]] for i in cold_positions]
    points, _ = predict.predict(rows, matrix, "base", {"base": model})
    hits = set(cache_positions)
    return [{
        **{key: row[key] for key in ("benchmark", "candidate_id", "formula")},
        "descriptor_source": "release_exact_cache" if i in hits else "exact_source_linux_diagnostic",
        "descriptor_sha256": json_sha(matrix[i].tolist()),
        "diagnostic_isolated_lut4": points[i]["predicted_lut4"],
        "release_reference_isolated_lut4": points[i]["predicted_lut4"] if i in hits else None,
    } for i, row in enumerate(rows)]


def score_requests(candidates, cad):
    rows = json.loads(candidates.read_text())
    exact_cache.validate_requests(rows)
    require(len(os.sched_getaffinity(0)) == 1, "Pin a mixed request to one CPU")
    protocol, build = frozen_build()
    model = predict.load("base")
    tool = build["pin"]
    require(model.frozen_tool == build["deployed_model_tool"] and model.frozen_tool != tool["frozen_tool"],
            "Release and exact-source Linux tool identity differs")
    columns, index, archives = exact_cache.load_index(model)
    scores = mixed_points(rows, model, columns, index, tool, cad)
    return {
        "schema": "isaforge-exact-source-mixed-diagnostic-v1",
        "scope": "Uncalibrated research points for isolated LUT4. Distinct from release-only production prediction and selector receipts.",
        "request_sha256": sha(candidates), "source_build_receipt_sha256": protocol["linux_build_receipt_sha256"],
        "model": {"name": "base", "artifact_sha256": predict.MODELS["base"][0], "schema_sha256": predict.MODELS["base"][1]},
        "release_tool": model.frozen_tool, "independent_linux_tool": tool["frozen_tool"],
        "frozen_cache_source_sha256": archives,
        "linux_cold_formula_count": len({row["formula"] for row in scores if row["descriptor_source"] != "release_exact_cache"}),
        "diagnostics": scores,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", type=Path, help="Replay the preregistered SHA-256 comparison")
    mode.add_argument("--candidates", type=Path, help="Score canonical candidate requests as mixed research diagnostics")
    parser.add_argument("--cad", required=True, type=Path)
    args = parser.parse_args()
    cad = args.cad.resolve()
    result = score_requests(args.candidates, cad) if args.candidates is not None else audit(args.inventory, cad)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
