"""Replay the frozen SHA pair's area screens without builds, fitting or outcome inputs."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/selection-iterations/workloads"))
import rank_embench_placement as archive

from isaforge.area_model_v2 import RESOURCE_COLUMNS, load_model, resource_matrix


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replay():
    paths = {}
    def document(name):
        data = (ROOT / name).read_bytes()
        paths[name] = digest(data)
        return json.loads(data)

    protocol = document("results/cpu-node-pace/protocol.json")
    incumbent, challenger = protocol["policies"]
    program = protocol["program"]
    rows = [{"formula": p["formula"], "benchmark": program,
             "candidate_id": archive.candidate_id(program, p["formula"])}
            for p in [incumbent, challenger]]
    formulas = [r["formula"] for r in rows]
    folds = document("results/pace-cycle-selection/folds.json")[program]
    pairs = folds["training_cores"]
    offset = median(p["integrated_lut4_delta"] - p["isolated_measured_lut4"] for p in pairs)
    assert offset == folds["median_offset"] and not set(formulas) & {p["formula"] for p in pairs}

    model_folder = "results/2026-10-13-prospective/models/"
    def historic(name):
        data = archive.historic(model_folder + name)
        paths[f"{archive.REV}:{model_folder}{name}"] = digest(data)
        return data

    with TemporaryDirectory() as tmp:
        model_path = Path(tmp) / "resource-ridge.joblib"
        model_path.write_bytes(historic(model_path.name))
        model_path.with_suffix(".json").write_bytes(historic("resource-ridge.json"))
        model = load_model(model_path)
        isolated = model.values(rows)
    evaluation = json.loads(historic("development-evaluation.json"))
    fold = next(f for f in evaluation["folds"] if f["held_out_benchmark"] == program)
    def archived_point(model_name):
        return next(p["predicted_lut4"] for p in fold["predictions"][model_name]
                    if p["candidate_id"] == rows[0]["candidate_id"])

    vectors = resource_matrix(rows)
    assert np.array_equal(vectors[0], [32, 0, 0, 0, 0, 0, 0])
    assert np.array_equal(vectors[1], 2 * vectors[0])
    assert evaluation["model_configs"]["resource_ridge"]["fit_intercept"] is False
    heldout = np.array([1, 2]) * archived_point("resource_ridge")
    original = document("results/pace-cycle-selection/points.json")
    fragment = next(p for p in original if p["build"] == incumbent["build"])
    assert fragment["resource_isolated_point"] == heldout[0]
    unary = document("results/selection-iterations/sha256/unary.json")["top"][0]
    assert unary["formula"] == formulas[1]
    gains = [fragment["estimated_cycles_saved"], unary["estimated_cycles_saved"]]

    columns, selected, cached, cache_hashes = archive.cached_features(formulas)
    paths.update(cache_hashes)
    metadata = document("models/base/model.json")
    fitting = document("results/feature-comparison/rows.json")
    assert metadata["training_provenance"]["fit_indices"] == [r["development_index"] for r in fitting]
    feature_path = "results/feature-comparison/inputs.npz"
    paths[feature_path] = digest((ROOT / feature_path).read_bytes())
    feature_cols = document("results/feature-comparison/columns.json")
    with np.load(ROOT / feature_path) as packed:
        train = packed["x"][:, [feature_cols.index(n) for n in selected]]
    inputs = document("results/cpu-node-pace/setup/tools.json")
    diagnostics = []
    for i, formula in enumerate(formulas):
        selected_matches = None
        if formula in cached:
            vector = [cached[formula][columns.index(n)] for n in selected]
            selected_matches = int(np.all(train == vector, axis=1).sum())
        diagnostics.append({
            **rows[i], "estimated_saved_cycles": gains[i], "resource_features": vectors[i].tolist(),
            "resource_full_fit_isolated_lut4": isolated[i],
            "resource_full_fit_integrated_delta_lut4": isolated[i] + offset,
            "resource_sha_excluded_isolated_lut4": heldout[i],
            "resource_sha_excluded_integrated_delta_lut4": heldout[i] + offset,
            "legacy_original_isolated_point": fragment["original_isolated_point"] if i == 0 else None,
            "base_training_formula_matches": sum(r["formula"] == formula for r in fitting),
            "cached_full336": formula in cached, "base_training_selected217_matches": selected_matches,
        })

    cap = protocol["integrated_lut4_cap"]
    def pick(points):
        feasible = [i for i, point in enumerate(points) if point <= cap]
        return max(feasible, key=lambda i: gains[i])
    decisions = {name: rows[pick(points)]["candidate_id"] for name, points in (
        ("cycle_only", [0, 0]), ("full_fit_screen_then_cycles", isolated + offset),
        ("sha_excluded_screen_then_cycles", heldout + offset))}
    return {"scope": "Post-freeze comparison of exactly two identified candidates. No new hardware outcomes.",
            "rows": diagnostics, "resource_columns": RESOURCE_COLUMNS,
            "full_fit_training_formulas": model.training_formula_count,
            "sha_excluded_training_formulas": fold["train_formula_count"],
            "offset_cores": len(pairs), "offset_lut4": offset, "cap_lut4": cap,
            "base_fitting_rows": len(fitting), "base_frozen_tool": metadata["frozen_tool"],
            "pace_yosys_sha256": inputs["executables"]["oss-cad-suite/libexec/yosys"]["sha256"],
            "decision_candidate_ids": decisions, "distinct_winners": len(set(decisions.values())),
            "input_sha256": paths}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, allow_nan=False))
