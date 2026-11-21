"""Inventory workload discovery, placement and prediction coverage without candidate outcomes."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

from collect_embench_placement import REV as EMBENCH_REV
from collect_embench_placement import ROOT

sys.path.insert(0, str(ROOT))
from hw.engine.cycle_cost import estimated_cycles_saved

GUARDED_REV = "ce86917bbcbbd2aa89c810d262cc4ebf6d67a403"
PACE = ROOT / "results/selection-iterations/workloads"
APP = ROOT / "benchmarks/application-v8"
OLD = ROOT / "results"


def json_file(path):
    return json.loads(path.read_bytes())


def git_file(revision, path):
    return subprocess.check_output(
        ["git", "show", f"{revision}:{path}"], cwd=ROOT, timeout=20
    )


def git_json(revision, path):
    return json.loads(git_file(revision, path))


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def csv_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def projected_raw(record):
    """Illustrative cycle projection if every size-matched finder site were placed."""
    amount = record["saved"]
    if amount % (record["size"] - 1):
        return None
    try:
        return estimated_cycles_saved(record["formula"], record["size"], amount)
    except ValueError:
        return None


def overlap(formulas, seen):
    unique = set(formulas)
    return {key: len(unique & values) for key, values in seen.items()}


def embench(seen):
    metadata = "results/2026-10-13-prospective"
    for cohort in ("transfer", "final"):
        folder = f"{metadata}/{cohort}"
        bench = git_json(EMBENCH_REV, f"{folder}/benchmarks.json")
        resource = git_json(EMBENCH_REV, f"{folder}/inference/resource.json")
        for r in bench["benchmarks"]:
            program = r["benchmark"]
            payload = git_file(EMBENCH_REV, f"{folder}/candidates/{program}.json")
            rows = json.loads(payload)
            if (
                len(rows) != r["candidate_count"]
                or sha(payload) != r["candidate_sha256"]
            ):
                raise ValueError(f"Finder inventory mismatch: {program}")
            formulas = {entry["formula"] for entry in rows}
            if len(formulas) != len(rows):
                raise ValueError(f"Duplicate finder formula: {program}")
            projections = [
                (projected_raw(entry), entry["formula"], entry["saved"])
                for entry in rows
            ]
            hot = max((p for p in projections if p[0] is not None), default=None)
            stock_receipt = {
                "ud": "results/pace-targeted-area/ud-stock.json",
                "qrduino": "results/pace-cycle-selection/native/stock.json",
                "picojpeg": "results/selection-iterations/workloads/picojpeg-stock-and-sites.json",
                "sglib-combined": "results/selection-iterations/workloads/sglib-combined-stock-and-sites.json",
            }.get(program)
            yield {
                "program": program,
                "family": r["family"],
                "prior_role": f"October 13 isolated-area {cohort}",
                "spike_roi_retired_instructions": r["instret_delta"],
                "raw_finder_rows": len(rows),
                "raw_finder_top_saved": rows[0]["saved"] if rows else None,
                "all_finder_hits_projection": (
                    {"cycles": hot[0], "formula": hot[1], "raw_saved": hot[2]}
                    if hot
                    else None
                ),
                "archived_spike_trace_sha256": r["trace_sha256"],
                "archived_spike_trace_bytes_restored": False,
                "finder_inventory_sha256": sha(payload),
                "finder_max_size": r["max_size"],
                "historical_isolated_resource_coverage": sum(
                    p["benchmark"] == program and p["formula"] in formulas
                    for p in resource
                ),
                "exact_formula_overlap": overlap(formulas, seen),
                "pace_stock_and_executed_placement_receipt": stock_receipt
                if stock_receipt and (ROOT / stock_receipt).exists()
                else None,
            }


def applications(seen):
    manifest = json_file(APP / "cohort-preflight.json")
    archive_manifest = json_file(APP / "evidence/retained-inputs.manifest.json")
    archive = APP / "evidence/retained-inputs.zip"
    if sha(archive.read_bytes()) != archive_manifest["archive"]["sha256"]:
        raise ValueError("Portable application archive hash mismatch")
    overlap_names = {
        "bitcount": "TACLeBench bitcount and BEEBS popcount have additional historical exposure",
        "ndes": "DES/NDES also appears in guarded selection design",
        "isqrt": "Related MiBench basicmath source control",
    }
    with zipfile.ZipFile(archive) as retained:
        for name, r in manifest["programs"].items():
            report = {
                "program": name,
                "family": r["family"],
                "source_role": r["role"],
                "status": r["status"],
                "prior_role": "Archived application V8 input qualification and isolated-area study",
                "pace_stock_and_executed_placement_receipt": None,
                "related_family_evidence": overlap_names.get(name),
            }
            if "all_roi_candidates" in r:
                data = retained.read(r["all_roi_candidates"]["path"])
                if sha(data) != r["all_roi_candidates"]["sha256"]:
                    raise ValueError(f"Archived finder mismatch: {name}")
                candidates = json.loads(data)
                if len(candidates) != r["all_roi_count"]:
                    raise ValueError(f"Archived all-ROI count mismatch: {name}")
                report.update(
                    {
                        "trace_and_o2_elf_retained": True,
                        "raw_finder_rows": len(candidates),
                        "spike_roi_retired_instructions": r["trace_instruction_count"],
                        "max_overlap_safe_discovery_saved": max(
                            (c["overlapSafeSaved"] for c in candidates), default=None
                        ),
                        "exact_formula_overlap": overlap(
                            (c["formula"] for c in candidates), seen
                        ),
                    }
                )
            else:
                report["trace_and_o2_elf_retained"] = False
                report["observed_error"] = r["observed_error"]
            yield report


PRIOR_CAMPAIGNS = {
    "aha-compress": "2026-10-21-blind-campaign",
    "ndes": "2026-10-21-blind-campaign",
    "nettle-md5": "2026-10-21-blind-campaign",
    "bitcount": "2026-10-22-bitcount-campaign",
    "g723_enc": "2026-10-25-g723-campaign",
    "lift": "2026-10-26-lift-selection-campaign",
    "ascon128v13": "2026-10-27-ascon-selector-chat-run-v5",
    "countnegative": "2026-10-28-countnegative-v2-selection-r1",
    "mibench-stringsearch-small": "2026-10-28-mibench-stringsearch-v2-selection-r1",
    "nanocobs": "2026-10-28-nanocobs-v2-selection-r1",
    "pulpino-sudoku": "2026-10-28-pulpino-sudoku-selection-r4",
    "tiny-regex-fixed-suite": "2026-10-28-tiny-regex-c-selection-r2",
}


def guarded(seen):
    # The label-free qualification receipts predate the old campaigns. The
    # presence of named campaign paths records design exposure without opening them.
    tree = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", GUARDED_REV, "results"],
        cwd=ROOT,
        text=True,
        timeout=20,
    ).splitlines()
    paths = set(tree)
    old_context_note = (
        "Historical guarded PicoRV32 RV32I/-Os context with an 8 KiB memory design"
    )
    for path in tree:
        if (
            path.count("/") != 2
            or "qualification" not in path
            or not path.endswith("/qualification.json")
        ):
            continue
        report = git_json(GUARDED_REV, path)
        folder = path.rsplit("/", 1)[0]
        default_name = folder.removeprefix("results/")[11:].split("-qualification", 1)[
            0
        ]
        records = report.get("records") or [report | {"workload": default_name}]
        for r in records:
            name = r["workload"]
            record = {
                "program": name,
                "family": r.get("family", name),
                "qualification_path": path,
                "status": r["status"],
                "failed_phase": r.get("failed_phase", report.get("failed_phase")),
                "context_id": r.get("context_id"),
                "protocol": old_context_note,
                "previous_selection_design_path": f"results/{PRIOR_CAMPAIGNS[name]}"
                if name in PRIOR_CAMPAIGNS
                else None,
                "pace_stock_and_executed_placement_receipt": None,
            }
            if record["status"] != "accepted":
                yield record
                continue
            archive_path = next(
                (
                    base
                    for base in (folder, f"{folder}/{name}")
                    if f"{base}/raw.tar.gz" in paths
                ),
                None,
            )
            if archive_path is None:
                yield record
                continue
            meta = git_json(GUARDED_REV, f"{archive_path}/archive-manifest.json")
            data = git_file(GUARDED_REV, f"{archive_path}/raw.tar.gz")
            if sha(data) != meta["sha256"] or len(data) != meta["bytes"]:
                raise ValueError(f"Archive fingerprint differs: {archive_path}")
            by_name = {f["path"]: f for f in meta["files"]}
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                public_data = archive.extractfile("public.json").read()
                public_meta = by_name["public.json"]
                if sha(public_data) != public_meta["sha256"]:
                    raise ValueError(f"Public prebuild rows differ: {archive_path}")
                members = set(archive.getnames())
            public = json.loads(public_data)
            formulas = [r["formula"] for r in public]
            ordered = sorted(public, key=lambda r: (-r["saved"], r["formula"]))
            cycle_order = sorted(
                public,
                key=lambda r: (
                    -r["latency_features"]["estimated_saved_cycles"],
                    r["formula"],
                ),
            )
            top = cycle_order[0]
            latency = top["latency_features"]
            record.update(
                {
                    "public_rows": len(public),
                    "retains_stock_elf": "discovery/attempt-000/original/firmware.elf"
                    in members,
                    "retains_stock_profile": "discovery/attempt-000/profile/simulation.json"
                    in members,
                    "retains_stock_routing_receipt": "measurements/baseline/measurement.json"
                    in members,
                    "best_projection_older_config": {
                        "formula": top["formula"],
                        "stock_cycles": latency["baseline_cycles"],
                        "estimated_cycle_reduction": latency[
                            "estimated_cycle_reduction"
                        ],
                        "timed_replacements": latency["region_custom_instructions"],
                    },
                    "frequency_and_cycle_projection_first_two_differ_older_config": (
                        [r["formula"] for r in ordered[:2]]
                        != [r["formula"] for r in cycle_order[:2]]
                    ),
                    "exact_formula_overlap": overlap(formulas, seen),
                }
            )
            yield record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    training = {r["formula"] for r in json_file(OLD / "feature-comparison/rows.json")}
    placed = {
        r["formula"] for r in csv_rows(ROOT / "hw/engine/results/placeability.csv")
    }
    apps = json_file(OLD / "application-transfer/candidates.json")
    seen = {
        "base_training": training,
        "pace_archive_inventory": placed,
        "application_transfer_panel": {r["formula"] for r in apps},
    }
    output = {
        "comparison": {"cap_extra_integrated_lut4": 250, "attempts_per_policy": 2},
        "source_revisions": {
            "embench_reports": EMBENCH_REV,
            "guarded_qualifications": GUARDED_REV,
        },
        "embench": list(embench(seen)),
        "portable_application_traces": list(applications(seen)),
        "guarded_qualifications": list(guarded(seen)),
        "published_application_transfer_programs": sorted(
            {p for r in apps for p in r["programs"]}
        ),
        "scope": "Only archived discovery, historical public candidate information, placement, area predictions and stock evidence.",
        "comparison_basis": (
            "Discovery counts describe opportunity before rewriting. Guarded projections and profiles use their "
            "original firmware and core. PACE policies require matched RV32IM placement, stock cycles and area points."
        ),
    }
    with args.output.open("x") as stream:
        json.dump(output, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
