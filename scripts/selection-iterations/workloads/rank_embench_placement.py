"""Rank two attempts at +250 LUT4 using matched Embench stock-only evidence."""

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import numpy as np
import predict
import replay_cycle_selection as study
from replay_hardware_shortlist import Candidate, candidate_id, shortlist

from hw.engine.cycle_cost import estimated_cycles_saved

REV = "b64716a2b94b332fdbced677869620bb949c073d"
RESULT = ROOT / "results/selection-iterations/workloads"
PROGRAMS = ("picojpeg", "sglib-combined")
CAP = 250
ATTEMPTS = 2
FEATURES = (
    "results/2026-10-14-v6/corpus/consumed-features.json",
    "results/2026-10-14-v6/corpus/test/features.json",
    "results/2026-10-16-v11d-frozen-predictions/features/attempt-0000/features.json",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def historic(path):
    return subprocess.check_output(
        ["git", "show", f"{REV}:{path}"], cwd=ROOT, timeout=20
    )


def cached_features(formulas):
    columns = list(predict.runtime.columns())
    used_columns = json.loads((ROOT / "models/base/model.json").read_text())[
        "mapping_columns"
    ]
    indices = [columns.index(name) for name in used_columns]
    cache = {}
    sources = {}
    documents = [(f"{REV}:{path}", historic(path)) for path in FEATURES]
    for panel in (
        "research-baselines",
        "arithmetic-stress",
        "selection-validation",
        "application-transfer",
    ):
        path = f"results/{panel}/features.json"
        documents.append((path, (ROOT / path).read_bytes()))
    for path, payload in documents:
        document = json.loads(payload)
        if document["columns"] != columns:
            raise ValueError(f"Unexpected full feature schema: {path}")
        sources[path] = digest(payload)
        for record in document["records"]:
            formula = record["formula"]
            if formula not in formulas:
                continue
            vector = record["values"]
            if formula in cache and any(
                cache[formula][i] != vector[i] for i in indices
            ):
                raise ValueError(f"Conflicting selected feature values: {formula}")
            cache.setdefault(formula, vector)
    return columns, used_columns, cache, sources


def training_overlap(formulas, vectors, names):
    folder = ROOT / "results/feature-comparison"
    rows = json.loads((folder / "rows.json").read_text())
    columns = json.loads((folder / "columns.json").read_text())
    index = [columns.index(name) for name in names]
    with np.load(folder / "inputs.npz") as payload:
        train_vectors = {tuple(vector) for vector in payload["x"][:, index]}
    training = {r["formula"] for r in rows}
    return {
        "pool_formulas_in_base_training": len(set(formulas) & training),
        "pool_formulas_with_exact_217_vector_in_base_training": sum(
            tuple(vectors[f]) in train_vectors for f in formulas
        ),
        "training_rows": len(rows),
    }


def rank(program, output, base_output):
    placement = RESULT / f"{program}-placement.csv"
    receipt = json.loads((RESULT / f"{program}-stock-and-sites.json").read_text())
    if (
        receipt["placement_sha256"] != digest(placement.read_bytes())
        or receipt["unmatched_static_legal_sites_have_unknown_runs"]
        or not receipt["stock_observer"]["reproduced_all_archived_finder_records"]
    ):
        raise ValueError("Need the full matched stock and placement receipts")
    with placement.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    inventory = [
        Candidate(
            program,
            r["formula"],
            candidate_id(program, r["formula"]),
            int(r["rank"]),
            int(r["placeable_sites_executed"]),
            int(r["placeable_saved"]),
            None,
            int(r["size"]),
        )
        for r in rows
    ]
    formulas = {c.formula for c in inventory}
    columns, selected, features, sources = cached_features(formulas)
    input_rows = [
        {"benchmark": program, "candidate_id": c.identity, "formula": c.formula}
        for c in inventory
        if c.formula in features
    ]
    feature_rows = [
        {
            "candidate_id": r["candidate_id"],
            "formula": r["formula"],
            "values": features[r["formula"]],
        }
        for r in input_rows
    ]
    all_features = {"columns": columns, "records": feature_rows}
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        candidates = scratch / "candidates.json"
        feature_file = scratch / "features.json"
        candidates.write_text(json.dumps(input_rows) + "\n")
        feature_file.write_text(json.dumps(all_features) + "\n")
        study_input = scratch / "base.json"
        model = predict.run(candidates, feature_file, "base", study_input, None)
        model["feature_cache_source_sha256"] = sources
        model["missing_formulas"] = sorted(formulas - features.keys())
        feature_index = [columns.index(name) for name in selected]
        covered_eligible = [
            c.formula for c in inventory if c.executed_sites and c.formula in features
        ]
        model["eligible_workload_overlap"] = training_overlap(
            covered_eligible,
            {f: [features[f][i] for i in feature_index] for f in covered_eligible},
            selected,
        )
        top = shortlist(inventory)[program]
        covered_top = [c.formula for c in top if c.formula in features]
        model["shortlist_overlap"] = training_overlap(
            covered_top,
            {f: [features[f][i] for i in feature_index] for f in covered_top},
            selected,
        )
        with base_output.open("x") as stream:
            json.dump(model, stream, indent=2, allow_nan=False)
            stream.write("\n")
        original = scratch / "v1.json"
        resource = scratch / "resource.json"
        for name, path in (("v1", original), ("resource", resource)):
            path.write_bytes(
                historic(f"results/2026-10-13-prospective/final/inference/{name}.json")
            )
        tmp_output = scratch / "requests.json"
        study.rank(
            SimpleNamespace(
                program=program,
                placement=placement,
                original_points=original,
                resource_points=resource,
                base_shadow_predictions=base_output,
                cap=CAP,
                builds=ATTEMPTS,
                stock_cycles=receipt["stock"]["window_cycles"],
                output=tmp_output,
            )
        )
        result = json.loads(tmp_output.read_text())
        training = {
            row["formula"]
            for row in json.loads(
                (ROOT / "results/feature-comparison/rows.json").read_text()
            )
        }
        result["isolated_point_sources_sha256"] = {
            "v1": digest(original.read_bytes()),
            "resource": digest(resource.read_bytes()),
        }
        result["placement_sha256"] = receipt["placement_sha256"]
        result["placement_counts_complete_for_archived_pool"] = True
        builds = ROOT / "hw/engine/results/builds"
        selected_formulas = {
            row["formula"] for policy in result["policies"].values() for row in policy
        }
        result["ordered_candidate_identity_checks"] = {
            formula: {
                "build_id": study.singleton_id(formula),
                "has_prior_integrated_archive_receipt": (
                    builds / f"{study.singleton_id(formula)}.json"
                ).is_file(),
                "in_base_training": formula in training,
            }
            for formula in sorted(selected_formulas)
        }
        if {study.singleton_id(f) for f in formulas} & set(
            result["calibration_builds"]
        ):
            raise ValueError("Calibration used a candidate identity from this workload")
        result["pool_counts"] = {
            "finder": len(inventory),
            "eligible": sum(c.executed_sites > 0 for c in inventory),
            "shortlist": len(top),
        }
        result["same_first_two_order_all_policies"] = (
            len(
                {
                    tuple(c["candidate_id"] for c in policy)
                    for policy in result["policies"].values()
                }
            )
            == 1
        )
        resource_points = study.public_points(resource, program, inventory)
        candidates = study.corrected(top, resource_points, result["median_offset"])
        estimated_cycle_diagnostic = sorted(
            (
                c
                for c in candidates
                if c.integrated_prediction is not None
                and c.integrated_prediction <= CAP
            ),
            key=lambda c: (
                -estimated_cycles_saved(c.formula, c.size, c.saved),
                c.formula,
            ),
        )[:ATTEMPTS]
        result["separate_cycles_first_diagnostic_predicted_fits"] = [
            c.formula for c in estimated_cycle_diagnostic
        ]
        with output.open("x") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", choices=PROGRAMS, default="picojpeg")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-output", type=Path, required=True)
    args = parser.parse_args()
    rank(args.program, args.output, args.base_output)
