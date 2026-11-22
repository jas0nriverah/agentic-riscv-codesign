"""Rank the frozen CRC32 placement fixture using base217 mixed diagnostics."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from exact_source_sha import exact_cache, json_sha, np, require, score_requests, sha
import replay_cycle_selection as selection

ROOT = exact_cache.ROOT
FIXTURE = ROOT / "results/cpu-node-pace/retained-crc32-rank.json"
COMPARISON = ROOT / "results/feature-comparison"
ARCHIVE = selection.archive


def read(path):
    return json.loads(path.read_text())


def training_overlap(diagnostics):
    fit = read(COMPARISON / "rows.json")
    metadata = read(ROOT / "models/base/model.json")
    require([row["development_index"] for row in fit] == metadata["training_provenance"]["fit_indices"],
            "Wrong frozen base fitting rows")
    names = read(COMPARISON / "columns.json")
    runtime_columns = list(exact_cache.predict.runtime.columns())
    require(len(set(names)) == len(names) and set(runtime_columns) <= set(names), "Missing frozen feature columns")
    with np.load(COMPARISON / "inputs.npz") as packed:
        vectors = packed["x"][:, [names.index(column) for column in runtime_columns]]
    require(len(vectors) == len(fit), "Wrong frozen training matrix")
    by_hash = {}
    for row, vector in zip(fit, vectors):
        by_hash.setdefault(json_sha(vector.astype(float).tolist()), []).append(row["development_index"])
    return [{
        "candidate_id": row["candidate_id"],
        "exact_fit_formula_indices": [i["development_index"] for i in fit if i["formula"] == row["formula"]],
        "exact_fit_full336_indices": by_hash.get(row["descriptor_sha256"], []),
    } for row in diagnostics]


def rankings(fixture, diagnostics):
    placements = fixture["placements"]
    archive_rows = [r for r in ARCHIVE.rows(ARCHIVE.RESULTS / "placeability.csv") if r["program"] == "crc32"]
    inventory = []
    for place, source in zip(placements, archive_rows, strict=True):
        formula = source["formula"]
        identity = ARCHIVE.candidate_id("crc32", formula)
        require((formula, identity) == (place["formula"], place["candidate_id"]), "Misaligned CRC32 candidate")
        require((place["default_sites"], place["default_saved"]) ==
                (int(source["placeable_sites_executed"]), int(source["placeable_saved"])), "Wrong default placement")
        inventory.append(ARCHIVE.Candidate("crc32", formula, identity, int(source["rank"]), place["default_sites"],
                                           place["default_saved"], None, int(source["size"])))
    old_points = selection.model_points()
    sweep = ARCHIVE.rows(ARCHIVE.RESULTS / "sweep-top10-placeable.csv")
    offset, support = selection.overhead_fold("crc32", {c.formula for c in inventory}, sweep,
                                             selection.isolated_training_labels())
    require((offset, len(support)) == (fixture["median_offset"], fixture["calibration_cores_excluding_program_formulas"]),
            "Held-out offset or support differs from placement fixture")
    release_points = {r["candidate_id"]: r["release_reference_isolated_lut4"] for r in diagnostics
                      if r["release_reference_isolated_lut4"] is not None}
    mixed_points = {r["candidate_id"]: r["diagnostic_isolated_lut4"] for r in diagnostics}
    results = {}
    for mode in ("default", "retained"):
        candidates = [replace(c, executed_sites=p[f"{mode}_sites"], saved=p[f"{mode}_saved"])
                      for c, p in zip(inventory, placements)]
        shortlist = ARCHIVE.shortlist(candidates)["crc32"]
        results[mode] = {}
        for name, points in (("archived_resource_ridge", old_points), ("base217_cache_only", release_points),
                             ("base217_mixed", mixed_points)):
            pool = selection.corrected(shortlist, points, offset)
            decisions = {}
            for cap in ARCHIVE.CAPS:
                prefix = []
                for c in ARCHIVE.ranking(pool, "integrated_cycle", cap)[:3]:
                    prefix.append(dict(candidate_id=c.identity, formula=c.formula, saved=c.saved,
                                       estimated_cycles_saved=selection.estimated_cycles_saved(c.formula, c.size, c.saved),
                                       integrated_point=c.integrated_prediction))
                if name == "archived_resource_ridge":
                    require(prefix == fixture["first_three_requests"][mode][str(cap)]["integrated_cycle"],
                            "Archive ranking differs from frozen placement fixture")
                decisions[str(cap)] = prefix
            results[mode][name] = decisions
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cad", type=Path, help="Pinned exact-source Yosys installation for a native replay")
    mode.add_argument("--mixed-receipt", type=Path, help="Replay an existing mixed inference or ranking receipt")
    args = parser.parse_args()
    fixture = read(args.fixture)
    placements = fixture["placements"]
    requests = [exact_cache.candidate("crc32", row["formula"]) for row in placements]
    require(len(requests) == fixture["all_candidate_rows"] == fixture["stock_marked_images_equal"] == 17
            and fixture["configuration"] == ARCHIVE.CONFIG, "Wrong CRC32 fixture")
    with TemporaryDirectory(prefix="isaforge-crc32-mixed-") as scratch:
        request = Path(scratch) / "requests.json"
        request.write_text(json.dumps(requests))
        mixed = score_requests(request, args.cad.resolve()) if args.cad else read(args.mixed_receipt)
        mixed = mixed.get("point_provenance", mixed)
        require(sha(request) == mixed["request_sha256"], "Mixed receipt has a different candidate request")
    diagnostics = mixed["diagnostics"]
    require([{key: row[key] for key in ("benchmark", "candidate_id", "formula")} for row in diagnostics] == requests,
            "Mixed inference changed candidate identity or order")
    require(mixed["linux_cold_formula_count"] == sum(r["release_reference_isolated_lut4"] is None for r in diagnostics),
            "Mixed provenance does not reconcile with release coverage")
    print(json.dumps({
        "scope": "Pre-build comparisons using the frozen base217 isolated points and the 48-core held-out offset. "
                 "Cache-only and mixed differ solely in cold point availability. All policies use the stock shortlist "
                 "formation and integrated-cycle sort. Each row is a three-attempt prefix with the first entry used "
                 "at one attempt. No labels were created and target hardware feasibility or speedup is unmeasured.",
        "missing_controls": "A cold point has no release-vector or release-model parity comparator. The base model "
                            "and additive offset provide no calibrated integrated area interval. Cache hits do not imply "
                            "training holdout. These are research diagnostics outside release selection.",
        "fixture_sha256": sha(args.fixture),
        "synthetic_or_hardware_labels_created": 0,
        "integrated_offset": fixture["median_offset"],
        "offset_calibration_cores": fixture["calibration_cores_excluding_program_formulas"],
        "cache_hits": len(diagnostics) - mixed["linux_cold_formula_count"],
        "fit_row_sources_sha256": {
            name: sha(COMPARISON / name) for name in ("rows.json", "columns.json", "inputs.npz")
        },
        "fit_overlap": training_overlap(diagnostics),
        "point_provenance": mixed,
        "three_request_prefixes": rankings(fixture, diagnostics),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
