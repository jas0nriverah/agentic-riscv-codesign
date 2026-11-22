"""Resolve complete frozen feature vectors by exact candidate identity, without Yosys."""

import argparse
import csv
from hashlib import sha256
import json
import lzma
from math import isfinite
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

import predict
import replay_hardware_shortlist as shortlist
from isaforge.features import candidate_id, parse_formula

ARCHIVE = "b64716a2b94b332fdbced677869620bb949c073d"
PANELS = "48981ad99471ecb2dcaeff44dba6d6a732f8c678"
SOURCES = (
    *(f"{ARCHIVE}:{path}" for path in (
        "results/2026-10-14-v6/corpus/consumed-features.json",
        "results/2026-10-14-v6/corpus/test/features.json",
        "results/2026-10-16-v11d-frozen-predictions/features/attempt-0000/features.json",
    )),
    *(f"{PANELS}:results/{panel}/features.json" for panel in (
        "research-baselines", "arithmetic-stress", "selection-validation", "application-transfer",
    )),
)


def digest(data):
    return sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, allow_nan=False) + "\n").encode()


def need(condition, message):
    if not condition:
        raise ValueError(message)


def index_features(documents, columns, source_keys):
    """Validate every cache record before exposing any formula."""
    index = {}
    for name, document in documents:
        need(document["columns"] == columns, f"Full ordered feature schema differs: {name}")
        for row in document["records"]:
            formula, vector = row["formula"], row["values"]
            need(parse_formula(formula).canonical() == formula, f"Noncanonical cached formula: {name}")
            need(isinstance(vector, list) and len(vector) == len(columns)
                 and all(type(value) in (int, float) and isfinite(value) and value >= 0 for value in vector),
                 f"Invalid feature row: {name} {formula}")
            need(all(row[field] == expected for field, expected in source_keys(formula, row).items()),
                 f"Feature cache key does not bind formula and frozen tool: {name} {formula}")
            if formula in index:
                need(vector == index[formula], f"Conflicting full feature vector: {name} {formula}")
            else:
                index[formula] = vector
    return index


def load_index(model):
    payloads = [(ref, subprocess.check_output(["git", "show", ref], cwd=ROOT, timeout=30)) for ref in SOURCES]
    columns = list(model.feature_columns)
    with TemporaryDirectory(prefix="isaforge-frozen-cache-key-") as temp:
        # Only the key functions run. Their contexts include the frozen tool and
        # runtime sources. No feature extraction or executable discovery occurs.
        extractor = predict.runtime.FeatureExtractor(temp, frozen_tool=model.frozen_tool)

        def source_keys(formula, row):
            return {
                "original_cache_key": extractor.graph.key(formula)[1],
                "normalized_cache_key": extractor.graph.key(row["normalized_formula"])[1],
                "sog_cache_key": extractor.base.sog.key(formula)[1],
            }

        index = index_features(((ref, json.loads(data)) for ref, data in payloads), columns, source_keys)
    return columns, index, {ref: digest(data) for ref, data in payloads}


def validate_requests(rows):
    """Validate explicit, canonical workload identities before inference or extraction."""
    need(isinstance(rows, list), "Candidate requests must be an ordered JSON array")
    seen = set()
    for row in rows:
        need(isinstance(row, dict), "Candidate requests must be JSON objects")
        formula, identity = row["formula"], row["candidate_id"]
        need(parse_formula(formula).canonical() == formula
             and candidate_id(row["benchmark"], formula) == identity, f"Invalid candidate identity: {identity}")
        need(identity not in seen, f"Duplicate candidate identity: {identity}")
        seen.add(identity)


def resolve(rows, columns, index):
    """Keep request order and fail closed on stale IDs, duplicates, or any miss."""
    validate_requests(rows)
    records, missing = [], []
    for row in rows:
        formula, identity = row["formula"], row["candidate_id"]
        if formula in index:
            records.append({"candidate_id": identity, "formula": formula, "values": index[formula]})
        else:
            missing.append(formula)
    need(not missing, f"No exact release descriptor for {len(missing)} request(s): " + ", ".join(missing))
    return {"columns": columns, "records": records}


def candidate(program, formula):
    return {"benchmark": program, "candidate_id": candidate_id(program, formula), "formula": formula}


def inventory_refs():
    return ROOT / "results/cpu-node-pace/discovery/controls.json"


def inventory_bytes(rows):
    return json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def recreate_inventories(stock_root, objdump, output):
    """Replay the Python finder on retained elf/PC pairs without building software."""
    need(len(os.sched_getaffinity(0)) == 1, "Pin discovery replay to one CPU")
    tools = json.loads((ROOT / "results/cpu-node-pace/setup/tools.json").read_text())
    pin = tools["executables"]["riscv-none-elf-objdump"]["sha256"]
    need(digest(objdump.read_bytes()) == pin, "Stock decoder objdump differs from PACE pin")
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/selection-iterations")]
    from candidates import extractCandidates, readProgram
    from discover_unary_cones import trace_counts

    output.mkdir(exist_ok=False)
    references = json.loads(inventory_refs().read_text())["programs"]
    for ref in references:
        program = ref["program"]
        if program == "nettle-sha256":
            elf = stock_root / "measurement-work/generated/hw/programs/nettle-sha256.elf"
            binary = elf.with_suffix(".bin")
            trace = ROOT / "results/selection-iterations/sha256/stock-window-pcs.u32.xz"
            pc_bytes = lzma.decompress(trace.read_bytes())
        else:
            folder = stock_root / "controls" / program
            elf, binary = folder / "stock.elf", folder / "stock.bin"
            pc_bytes = (folder / "pcs.u32").read_bytes()
        need(digest(binary.read_bytes()) == ref["stock_image_sha256"]
             and digest(pc_bytes) == ref["stock_roi_pc_sha256"], f"Stock firmware or ROI trace differs: {program}")
        code = readProgram(elf, str(objdump))
        runs, starts = trace_counts(pc_bytes)
        for mode, bound in (("base", None), ("extended", 11)):
            raw = inventory_bytes(extractCandidates(code, runs, starts, maxSize=5, unaryMaxSize=bound))
            need(digest(raw) == ref[f"{mode}_inventory_sha256"], f"Finder fingerprint differs: {program} {mode}")
            (output / f"{program}-{mode}.json").write_bytes(raw)


def audit(model, columns, index, cache_hashes, inventories):
    from affine_lut_bound import bound

    workload_root = ROOT / "results/selection-iterations/workloads"
    sha = "nettle-sha256"
    placements = {
        sha: ROOT / "hw/engine/results/placeability.csv",
        **{name: workload_root / f"{name}-placement.csv" for name in ("picojpeg", "sglib-combined")},
    }
    outputs, input_hashes = {}, {}

    def report(path):
        data = path.read_bytes()
        input_hashes[str(path.relative_to(ROOT))] = digest(data)
        return json.loads(data)

    discovery = report(inventory_refs())
    extended = {row["program"]: row for row in discovery["programs"]}
    bounded = abstained = 0
    bound_path = Path(__file__).with_name("affine_lut_bound.py")
    input_hashes[str(bound_path.relative_to(ROOT))] = digest(bound_path.read_bytes())
    for program, placement in placements.items():
        input_hashes[str(placement.relative_to(ROOT))] = digest(placement.read_bytes())
        with placement.open(newline="") as stream:
            pool = [row for row in csv.DictReader(stream) if row["program"] == program]
        rows = [candidate(program, row["formula"]) for row in pool]
        eligible = [r for r in pool if int(r["placeable_sites_executed"])]
        discovery_row = extended[program]
        entry = {
            "archived_placement_candidates": len(rows),
            "archived_placement_exact": sum(row["formula"] in index for row in rows),
            "executed_candidates": len(eligible),
            "executed_exact": sum(row["formula"] in index for row in eligible),
            "shortlist_exact": sum(row["formula"] in index for row in eligible[:10]),
            "pace_original_finder_candidates": discovery_row["base_formulas"],
            "pace_extended_finder_candidates": discovery_row["extended_formulas"],
        }
        formula_sets = {}
        for mode, label in (("base", "original"), ("extended", "extended")):
            raw = (inventories / f"{program}-{mode}.json").read_bytes()
            fingerprint = digest(raw)
            need(fingerprint == discovery_row[f"{mode}_inventory_sha256"], f"Finder fingerprint differs: {program} {mode}")
            formulas = formula_sets[mode] = {row["formula"] for row in json.loads(raw)}
            need(len(formulas) == discovery_row[f"{mode}_formulas"], f"Finder count differs: {program} {mode}")
            entry[f"pace_{label}_finder_sha256"] = fingerprint
            entry[f"pace_{label}_finder_exact"] = len(formulas & index.keys())
            entry[f"pace_{label}_finder_missing"] = sorted(formulas - index.keys())
        need(formula_sets["base"] <= formula_sets["extended"], f"Finder dropped a legacy formula: {program}")
        additions = formula_sets["extended"] - formula_sets["base"]
        entry["documented_new_formulas"] = len(additions)
        entry["documented_new_formulas_missing"] = sorted(additions - index.keys())
        proofs = {formula: bound(formula) for formula in entry["pace_extended_finder_missing"]}
        covered = sum(proof["lut4_bound"] is not None for proof in proofs.values())
        bounded += covered
        abstained += len(proofs) - covered
        entry["cache_miss_constructive_analysis"] = proofs
        if program != sha:
            features = resolve(rows, columns, index)
            points, routes = predict.predict(rows, predict.matrix(rows, features), "base", {"base": model})
            original = report(workload_root / f"{program}-base-predictions.json")
            matrix_matches = digest(encoded(features)) == original["features_sha256"]
            request_matches = digest(encoded(rows)) == original["candidate_sha256"]
            need(matrix_matches and request_matches and points == original["predictions"]
                 and routes == original["routes"], f"Archived prediction parity differs for {program}")
            requests = report(workload_root / f"{program}-requests.json")
            point_by_id = {r["candidate_id"]: r["predicted_lut4"] for r in points}
            offset = requests["median_offset"]
            candidates = [
                shortlist.Candidate(
                    program, row["formula"], row["candidate_id"], int(site["rank"]),
                    int(site["placeable_sites_executed"]), int(site["placeable_saved"]), None,
                    int(site["size"]), max(0, point_by_id[row["candidate_id"]] + offset),
                )
                for row, site in zip(rows, pool, strict=True)
            ]
            chosen = shortlist.ranking(shortlist.shortlist(candidates)[program], "integrated_cycle", requests["cap"])
            chosen = [c.identity for c in chosen[: requests["allowance"]]]
            need(chosen == [r["candidate_id"] for r in requests["policies"]["base217_shadow"]],
                 f"Archived request selection differs for {program}")
            entry.update(archived_matrix_exact=matrix_matches, archived_prediction_rows_exact=len(points),
                         ordered_shadow_picks_unchanged=True, shadow_pick_ids=chosen)
        outputs[program] = entry

    protocol = report(ROOT / "results/cpu-node-pace/protocol.json")
    fragment, sum1 = [candidate(sha, policy["formula"]) for policy in protocol["policies"]]
    try:
        resolve([fragment, sum1], columns, index)
    except ValueError as exc:
        need(str(exc).startswith("No exact release descriptor") and sum1["formula"] not in index, "Unexpected SHA pair error")
        pair_error = str(exc)
    else:
        raise ValueError("Expected the previously unseen Sum1 miss")
    features = resolve([fragment], columns, index)
    point, _ = predict.predict([fragment], predict.matrix([fragment], features), "base", {"base": model})
    controls = report(ROOT / "results/cpu-node-pace/portable-inference/comparison.json")
    frozen_fragment = next(row for row in controls["rows"] if row["panel"] == "sha-fragment")
    fragment_hash = digest(json.dumps([float(v) for v in index[fragment["formula"]]], separators=(",", ":")).encode())
    need(fragment_hash == frozen_fragment["frozen_features_sha256"]
         and point[0]["predicted_lut4"] == frozen_fragment["predictions"]["base"]["frozen_lut4"],
         "SHA fragment vector or point differs from frozen descriptor comparison")
    return {
        "schema": "isaforge-release-exact-cache-audit-v1", "cache_sources_sha256": cache_hashes,
        "input_receipts_sha256": input_hashes, "distinct_validated_cache_formulas": len(index),
        "feature_columns": len(columns), "workloads": outputs,
        "sha_pair": {"cache_hits": 1, "candidates": 2, "fragment_frozen_vector_exact": True,
                     "fragment_base_lut4": point[0]["predicted_lut4"],
                     "sum1_base_lut4": None, "strict_resolution": pair_error},
        "selection_changed": False,
        "constructive_miss_summary": {
            "bounded": bounded, "abstained": abstained,
            "scope": (
                "Independent analytic upper bounds for isolated combinational LUT4 constructions. "
                "Exact release descriptors and frozen points remain unavailable for the misses. "
                "Bounds do not enter inference or ranking."
            ),
        },
        "scope": (
            "Exact coverage of full hash-matched PACE original and extended finder inventories, and archived "
            "placement pools. No Yosys, target labels, model fits or cache-miss fallback."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--candidates", type=Path, help="Ordered candidate rows for production --features mode")
    modes.add_argument("--audit", action="store_true")
    modes.add_argument("--replay-stock", type=Path, help="PACE scratch root with retained stock ELF and ROI PCs")
    parser.add_argument("--objdump", type=Path, help="Pinned PACE objdump for --replay-stock")
    parser.add_argument("--inventories", type=Path, help="Scratch inventory directory to create or read")
    args = parser.parse_args()
    try:
        if args.replay_stock is not None:
            if args.objdump is None or args.inventories is None:
                parser.error("--replay-stock requires --objdump and --inventories")
            recreate_inventories(args.replay_stock, args.objdump.resolve(), args.inventories)
            return
        model = predict.load("base")
        columns, index, hashes = load_index(model)
        if args.audit:
            if args.inventories is None:
                parser.error("--audit requires --inventories from --replay-stock")
            result = audit(model, columns, index, hashes, args.inventories)
        else:
            result = resolve(json.loads(args.candidates.read_text()), columns, index)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Exact descriptor cache: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
