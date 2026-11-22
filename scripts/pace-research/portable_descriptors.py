"""Compare the frozen descriptor cache with a separately pinned Linux extractor."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results/cpu-node-pace/portable-inference"
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "scripts/selection-iterations/workloads")]
for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np

from isaforge import area_model_v6 as runtime
from isaforge.area_model import _versions
from isaforge.masterrtl_baseline import tool_identity
import predict
from rank_embench_placement import cached_features


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_sha(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def linked_library_hashes(executable):
    output = subprocess.run(["ldd", str(executable)], capture_output=True, text=True, check=True).stdout
    libraries = {}
    for line in output.splitlines():
        fields = line.split()
        if not fields or fields[0].startswith("linux-vdso."):
            continue
        if len(fields) >= 3 and fields[1] == "=>":
            name, path = fields[0], Path(fields[2])
        else:
            path = Path(fields[0])
            name = path.name
        require(path.is_absolute() and path.is_file() and name not in libraries,
                f"Unexpected ldd result: {line}")
        libraries[name] = sha(path)
    require(bool(libraries), "Missing linked library identities")
    return libraries


def verify_tool(cad, pin):
    for relative, expected in pin["files_sha256"].items():
        require(sha(cad / relative) == expected, f"Linux descriptor tool file differs: {relative}")
    folder = cad / "share/yosys"
    files = [(p.relative_to(folder).as_posix(), sha(p)) for p in sorted(folder.rglob("*")) if p.is_file()]
    require(
        {"files": len(files), "relative_files_and_hashes_sha256": json_sha(files)} == pin["share_yosys"],
        "Linux descriptor share/yosys content differs",
    )
    require(not (os.getenv("YOSYS_DATDIR") or os.getenv("LD_PRELOAD")), "Unexpected tool environment override")
    if "ldd_sha256" in pin:
        require(linked_library_hashes(cad / "bin/yosys") == pin["ldd_sha256"],
                "Linked runtime differs from the source-build receipt")
    actual = tool_identity(str(cad / "bin/yosys"))
    expected = pin["frozen_tool"]
    require(Path(actual["executable"]) == (cad / "bin/yosys").resolve()
            and {key: actual[key] for key in expected} == expected, "Linux descriptor tool identity differs")
    return expected


def frozen_panel(protocol):
    rows, archived, sources = [], {}, {}
    columns = list(runtime.columns())
    for name, control in protocol["controls"].items():
        path = ROOT / control["path"]
        sources[control["path"]] = sha(path)
        require(sources[control["path"]] == control["sha256"], f"{name} feature cache differs")
        panel = json.loads(path.read_text())
        require(panel["columns"] == columns, f"{name} feature schema differs")
        for index, formula in zip(control["zero_based_rows"], control["formulas"], strict=True):
            record = panel["records"][index]
            require(record["formula"] == formula, f"{name} control formula differs")
            rows.append({"panel": name, "archive_index": index, "formula": formula})
            archived[formula] = record["values"]

    fragment, sum1 = (protocol[key]["formula"] for key in ("archive_control", "unseen"))
    archive_cols, selected, extra, extra_sources = cached_features({fragment, sum1})
    require(archive_cols == columns and list(runtime.mapping_columns()) == selected, "Frozen feature views differ")
    require(fragment in extra, "Exact SHA-256 fragment cache entry missing")
    require(sum1 not in extra, "The prospective Sum1 no longer has the preregistered missing-cache status")
    sources.update(extra_sources)
    archived.update(extra)
    rows.extend({"panel": name, "formula": formula} for name, formula in (("sha-fragment", fragment), ("sha-sum1", sum1)))
    require(len({r["formula"] for r in rows}) == len(rows), "Repeated control formulas")
    return rows, archived, sources


def vector_changes(before, after, columns, selected):
    diff = np.flatnonzero(before != after)
    retained = frozenset(selected)
    return [{
        "column": columns[i], "frozen": float(before[i]), "linux": float(after[i]),
        "selected217": i in retained,
    } for i in diff]


def extract_linux(rows, protocol, cad, descriptors):
    """Run the unchanged extractor with a cold cache and a separate tool pin."""
    require(len(os.sched_getaffinity(0)) == 1, "Pin the entire process and child tools to one CPU")
    tool = verify_tool(cad, protocol["tool"])
    original_path = os.environ["PATH"]
    try:
        os.environ["PATH"] = os.pathsep.join((str(cad / "bin"), original_path))
        with TemporaryDirectory(prefix="isaforge-portable-descriptors-") as temp:
            _, proof = runtime.FeatureExtractor(temp, frozen_tool=tool).matrix(rows, workers=1)
    finally:
        os.environ["PATH"] = original_path
    require(verify_tool(cad, protocol["tool"]) == tool, "Linux descriptor environment changed during execution")
    with descriptors.open("x") as stream:
        json.dump({
            "scope": "Separately pinned Linux diagnostic descriptors. Not the original release extractor.",
            "tool": tool, "columns": list(runtime.columns()),
            "records": [{k: v for k, v in r.items() if k != "cache_hit"} for r in proof],
        }, stream, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def audit(protocol, cad, descriptors):
    require(len(os.sched_getaffinity(0)) == 1, "Pin the entire process and child tools to one CPU")
    controls, archived, sources = frozen_panel(protocol)
    models = {k: predict.load(k) for k in predict.MODELS}
    tool = protocol["tool"]["frozen_tool"]
    require(all(model.frozen_tool != tool for model in models.values()), "Expected separate descriptor identity")
    rows = [{"formula": r["formula"]} for r in controls]
    if cad is not None:
        extract_linux(rows, protocol, cad, descriptors)
    diagnostic = json.loads(descriptors.read_text())
    require(diagnostic["tool"] == tool, "Descriptor receipt is for a different tool pin")
    fresh = predict.matrix(rows, diagnostic)
    columns = list(runtime.columns())
    selected = runtime.mapping_indices()
    paired_positions = [i for i, row in enumerate(rows) if row["formula"] in archived]
    paired_rows = [rows[i] for i in paired_positions]
    cached = predict.matrix(paired_rows, {"columns": columns, "records": [
        {**row, "values": archived[row["formula"]]} for row in paired_rows
    ]})
    comparison = ROOT / "results/feature-comparison"
    train_path = comparison / "inputs.npz"
    train_columns = comparison / "columns.json"
    train_rows = comparison / "rows.json"
    for path in (train_path, train_columns, train_rows):
        sources[str(path.relative_to(ROOT))] = sha(path)
    names = json.loads(train_columns.read_text())
    fit_rows = json.loads(train_rows.read_text())
    metadata = json.loads((ROOT / "models/base/model.json").read_text())
    require([row["development_index"] for row in fit_rows] == metadata["training_provenance"]["fit_indices"],
            "Frozen base-fitting rows differ")
    with np.load(train_path) as archive:
        training = archive["x"][:, [names.index(columns[i]) for i in selected]]
    require(len(training) == len(fit_rows), "Frozen training matrix and identity rows differ")
    observation = []
    for i, row in enumerate(controls):
        item = {**row, "linux_features_sha256": json_sha(fresh[i].tolist()),
                "frozen_features_sha256": None, "differing_columns": None, "predictions": {},
                "base_fitting_formula_matches": sum(f["formula"] == row["formula"] for f in fit_rows),
                "base_fitting_selected217_linux_matches": int(np.all(training == fresh[i, selected], axis=1).sum()),
                "base_fitting_selected217_frozen_matches": None}
        if i in paired_positions:
            before = cached[paired_positions.index(i)]
            item["frozen_features_sha256"] = json_sha(before.tolist())
            item["differing_columns"] = vector_changes(before, fresh[i], columns, selected)
            item["base_fitting_selected217_frozen_matches"] = int(np.all(training == before[selected], axis=1).sum())
        observation.append(item)

    prediction_summary = {}
    for name in protocol["models"]:
        linux, routes = predict.predict(rows, fresh, name, models)
        old, old_routes = predict.predict(paired_rows, cached, name, models)
        require([routes[i] for i in paired_positions] == old_routes, "Formula-only scoped routes differ")
        absolute = []
        for i, item in enumerate(observation):
            after = linux[i]["predicted_lut4"]
            before = old[paired_positions.index(i)]["predicted_lut4"] if i in paired_positions else None
            delta = after - before if before is not None else None
            if delta is not None:
                absolute.append(abs(delta))
            item["predictions"][name] = {
                "frozen_lut4": before, "linux_lut4": after, "linux_minus_frozen_lut4": delta,
                "linux_source_model": routes[i]["source_model"],
                "linux_outside_training_ranges": linux[i]["outside_training_feature_ranges"],
            }
        prediction_summary[name] = {
            "exact_points": sum(delta == 0 for delta in absolute),
            "maximum_absolute_lut4_delta": max(absolute),
        }
    return {
        "schema": "isaforge-pace-portable-descriptors-result-v1",
        "protocol_sha256": sha(RESULTS / "protocol.json"),
        "original_extractor_tool": models["base"].frozen_tool,
        "linux_extractor_tool": tool,
        "numerical_versions": _versions(),
        "frozen_cache_source_sha256": sources,
        "linux_descriptors_sha256": sha(descriptors),
        "workers": 1, "target_maps": 0, "fits": 0,
        "matched_controls": len(paired_positions),
        "exact_full336_vectors": sum(observation[i]["differing_columns"] == [] for i in paired_positions),
        "exact_selected217_vectors": sum(not any(c["selected217"] for c in observation[i]["differing_columns"])
                                        for i in paired_positions),
        "prediction_summary": prediction_summary, "rows": observation,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cad", type=Path, help="Run cold extraction with the selected pinned installation")
    mode.add_argument("--replay", action="store_true", help="Read retained Linux descriptors without invoking Yosys")
    parser.add_argument("--exact-source", action="store_true", help="Use the independent exact-source build receipt")
    parser.add_argument("--descriptors", required=True, type=Path, help="Linux diagnostic feature JSON")
    args = parser.parse_args()
    protocol = json.loads((RESULTS / "protocol.json").read_text())
    cad = args.cad.resolve() if args.cad else None
    if args.exact_source:
        plan_path = RESULTS / "exact-source/protocol.json"
        build_path = RESULTS / "exact-source/build.json"
        plan = json.loads(plan_path.read_text())
        pin = json.loads(build_path.read_text())["pin"]
        require(sha(RESULTS / "protocol.json") == plan["panel_protocol_sha256"], "Changed control panel")
        require(pin["source_commit"] == plan["source_commit"] and bool(pin["ldd_sha256"])
                and pin["files_sha256"]["bin/yosys"] == pin["frozen_tool"]["executable_sha256"],
                "Incomplete or inconsistent exact-source tool pin")
        protocol["tool"] = pin
    result = audit(protocol, cad, args.descriptors)
    if args.exact_source:
        result["exact_source_protocol_sha256"] = sha(plan_path)
        result["exact_source_build_sha256"] = sha(build_path)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
