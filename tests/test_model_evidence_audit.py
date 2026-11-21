"""Check the isolation of the transfer control and the link from predictions to build requests."""

import csv
import hashlib
import json
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as selection

RESULTS = ROOT / "results"
AUDIT = RESULTS / "model-evidence-audit"


def load(path):
    return json.loads(path.read_text())


def test_transfer_split_excludes_workloads_and_inventory():
    receipt = load(AUDIT / "transfer-predictions.json")
    folds = load(RESULTS / "feature-comparison/folds.json")
    rows = load(RESULTS / "feature-comparison/rows.json")
    with (ROOT / "hw/engine/results/placeability.csv").open() as stream:
        inventory = {r["formula"] for r in csv.DictReader(stream)}
    blocked = set(receipt["blocked_groups"])
    indices = [i for i, r in enumerate(folds) if r["group"] not in blocked]
    assert len(indices) == receipt["fit_rows"] == 746
    assert len({folds[i]["group"] for i in indices}) == receipt["fit_group_count"]
    assert hashlib.sha256(json.dumps(indices).encode()).hexdigest() == receipt["train_index_sha256"]
    assert all(rows[i]["stratum"] != "workload" and rows[i]["formula"] not in inventory for i in indices)
    predicted = set(receipt["isolated_lut4_by_formula"])
    assert predicted <= inventory and inventory - predicted == set(receipt["missing_vectors"])


def test_counterfactual_uses_archived_oracle_and_original_attempts():
    historical = load(RESULTS / "pace-cycle-selection/decisions.json")["decisions"]
    by_key = {
        (r["program"], r["cap"], r["allowance"]): r for r in historical if r["policy"] == "integrated_cycle"
    }
    audited = load(AUDIT / "diagnostics.json")["hardware"]["decisions"]
    assert {(r["program"], r["cap"], r["builds"]) for r in audited} == set(by_key)
    for row in audited:
        prior = by_key[row["program"], row["cap"], row["builds"]]
        outcomes = row["modes"]
        assert outcomes["resource_no_probe"]["attempted"] == [a["candidate_id"] for a in prior["attempted"]]
        assert outcomes["resource_no_probe"]["best"] == prior["speedup"]
        assert outcomes["joint_oracle"]["best"] == prior["oracle_speedup"]
        assert all(1 <= m["best"] <= prior["oracle_speedup"] for m in outcomes.values())


def test_shadow_receipt_identity_and_partial_coverage(tmp_path):
    receipt = load(AUDIT / "ud-base-predictions.json")
    rows = receipt["predictions"]
    pool = [
        selection.archive.Candidate("ud", r["formula"], r["candidate_id"], 1, 1, 1, None, 2) for r in rows
    ]
    removed = rows.pop()
    receipt["candidate_count"] -= 1
    path = tmp_path / "partial.json"
    path.write_text(json.dumps(receipt))
    points, fingerprint = selection.base_shadow_points(path, "ud", pool)
    assert fingerprint == hashlib.sha256(path.read_bytes()).hexdigest()
    assert removed["candidate_id"] not in points
    assert selection.corrected(pool, points, 46)[-1].integrated_prediction is None
    rows[0]["candidate_id"] = removed["candidate_id"]
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="Invalid base prediction"):
        selection.base_shadow_points(path, "ud", pool)


def test_ud_predictions_to_requests(tmp_path):
    path = AUDIT / "ud-base-predictions.json"
    receipt = load(path)
    placement = RESULTS / "pace-targeted-area/ud-placement.csv"
    candidates = [
        {
            "benchmark": "ud",
            "candidate_id": selection.archive.candidate_id("ud", r["formula"]),
            "formula": r["formula"],
        }
        for r in selection.archive.rows(placement)
        if int(r["placeable_sites_executed"])
    ]
    cache_ref = load(AUDIT / "transfer-predictions.json")["feature_cache"]
    cache = json.loads(subprocess.check_output(["git", "show", cache_ref], cwd=ROOT))
    values = {r["formula"]: r["values"] for r in cache["records"]}
    features = {
        "columns": cache["columns"],
        "records": [{**r, "values": values[r["formula"]]} for r in candidates],
    }
    assert selection.archive.digest(json.dumps(candidates).encode()) == receipt["candidate_sha256"]
    assert selection.archive.digest(json.dumps(features).encode()) == receipt["features_sha256"]
    for method in ("v1", "resource"):
        ref = f"{selection.MODEL_REV}:results/2026-10-13-prospective/transfer/inference/{method}.json"
        (tmp_path / method).write_bytes(subprocess.check_output(["git", "show", ref], cwd=ROOT))
    selection.rank(
        Namespace(
            placement=placement,
            program="ud",
            original_points=tmp_path / "v1",
            resource_points=tmp_path / "resource",
            base_shadow_predictions=path,
            cap=250,
            builds=3,
            stock_cycles=19017620,
            output=tmp_path / "requests.json",
        )
    )
    assert (tmp_path / "requests.json").read_bytes() == (AUDIT / "ud-shadow-requests.json").read_bytes()
