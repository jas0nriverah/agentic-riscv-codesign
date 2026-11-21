"""One fixed ExtraTrees transfer control. Writes pre-build predictions without opening test labels."""

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import numpy as np
from audit_model_evidence import ROOT, R, read
from sklearn.ensemble import ExtraTreesRegressor

sys.path.insert(0, str(ROOT))
from isaforge.semantic_features_v7 import normalize_formula

REV = "b64716a2b94b332fdbced677869620bb949c073d"
FEATURES = "results/2026-10-14-v6/corpus/consumed-features.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fit():
    meta = read(ROOT / "models/base/model.json")
    software = {p: version(p) for p in ("scikit-learn", "numpy", "scipy", "joblib", "z3-solver")}
    for package in ("scikit-learn", "numpy", "scipy", "joblib"):
        if software[package] != meta["versions"][package]:
            raise ValueError(f"Expected the recorded base version of {package}")
    rows = read(R / "feature-comparison/rows.json")
    folds = read(R / "feature-comparison/folds.json")
    with (ROOT / "hw/engine/results/placeability.csv").open() as f:
        inventory = {r["formula"] for r in csv.DictReader(f)}
    blob = subprocess.check_output(["git", "show", f"{REV}:{FEATURES}"], cwd=ROOT)
    feat = json.loads(blob)
    columns = meta["mapping_columns"]
    indices = [feat["columns"].index(c) for c in columns]
    evaluation = {
        r["formula"]: np.asarray(r["values"])[indices] for r in feat["records"] if r["formula"] in inventory
    }
    vectors = {tuple(v) for v in evaluation.values()}
    normalized = {normalize_formula(f) for f in sorted(inventory)}
    blocked = set()
    train_cols = read(R / "feature-comparison/columns.json")
    with np.load(R / "feature-comparison/inputs.npz") as inputs:
        x = inputs["x"][:, [train_cols.index(c) for c in columns]]
        y = inputs["y"]
    for i, (r, fold) in enumerate(zip(rows, folds, strict=True)):
        f = r["formula"]
        if (
            i != fold["row_index"]
            or r["development_index"] != fold["development_index"]
            or r["lut4_count"] != y[i]
        ):
            raise ValueError("Unaligned development inputs")
        if f in evaluation and not np.array_equal(x[i], evaluation[f]):
            raise ValueError("Inconsistent joined representation")
        if (
            r["stratum"] == "workload"
            or f in inventory
            or r["normalized_formulas"]["combined"] in normalized
            or tuple(x[i]) in vectors
        ):
            blocked.add(fold["group"])
    train = [i for i, f in enumerate(folds) if f["group"] not in blocked]
    model = ExtraTreesRegressor(**meta["configuration"]).fit(x[train], y[train])
    formulas = sorted(evaluation)
    test = np.asarray([evaluation[f] for f in formulas])
    values = model.predict(test)
    values[test[:, columns.index("original_gate_count")] == 0] = 0
    return {
        "feature_cache": f"{REV}:{FEATURES}",
        "feature_cache_sha256": digest(blob),
        "versions": software,
        "python": platform.python_version(),
        "parameters": meta["configuration"],
        "fits": 1,
        "fit_rows": len(train),
        "fit_group_count": len({folds[i]["group"] for i in train}),
        "fit_strata": dict(Counter(rows[i]["stratum"] for i in train)),
        "blocked_groups": sorted(blocked),
        "train_index_sha256": digest(json.dumps(train).encode()),
        "inventory_formulas": len(inventory),
        "missing_vectors": sorted(inventory - evaluation.keys()),
        "isolated_lut4_by_formula": dict(zip(formulas, values.tolist(), strict=True)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path for an independent fit.")
    result = fit()
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=1, allow_nan=False)
        stream.write("\n")
