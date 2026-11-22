"""Rank Cubic's committed linked-library stock sites with frozen pre-build models."""

import argparse
from array import array
from collections import Counter, defaultdict
import json
import lzma
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from hw.engine.cycle_cost import cycles_per_fusion
import replay_cycle_selection as selection
import replay_hardware_shortlist as archive

CUBIC = ROOT / "results/cpu-node-pace/cubic"
LOSS = "library code outside the assembly rewrite scope"
RESOURCE = "results/2026-10-13-prospective/final/inference/resource.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def stock_counts(stock):
    observer = stock["stock_observer"]
    compressed = (CUBIC / observer["retained_trace_file"]).read_bytes()
    payload = lzma.decompress(compressed)
    require(archive.digest(compressed) == observer["retained_trace_sha256"]
            and archive.digest(payload) == observer["roi_pcs_sha256"],
            "Retained stock PC trace hash differs")
    pcs = array("I")
    pcs.frombytes(payload)
    if sys.byteorder != "little":
        pcs.byteswap()
    require(pcs.itemsize == 4 and len(pcs) == stock["stock"]["instret"] - 1
            and stock["stock"] == observer["stock"], "Stock PC trace counts differ")
    return Counter(pcs)


def frozen_area(stock, qualification, formulas):
    ref = f"{stock['historical_git_revision']}:{RESOURCE}"
    payload = subprocess.check_output(["git", "show", ref], cwd=ROOT)
    digest = archive.digest(payload)
    require(digest == qualification["point_inputs_sha256"]["resource"]["archived"],
            "Frozen structural point file hash differs")
    points = {}
    for point in json.loads(payload):
        formula = point["formula"]
        if point["benchmark"] != "cubic" or formula not in formulas:
            continue
        require(formula not in points
                and point["candidate_id"] == archive.candidate_id("cubic", formula)
                and point["model"] == "resource_ridge"
                and point["target"] == "isolated iCE40 mapped SB_LUT4 count"
                and math.isfinite(point["predicted_lut4"]) and point["predicted_lut4"] >= 0,
                f"Unexpected frozen point for {formula}")
        points[formula] = point["predicted_lut4"]

    offset, calibration = selection.overhead_fold(
        "cubic", formulas, archive.rows(archive.RESULTS / "sweep-top10-placeable.csv"),
        selection.isolated_training_labels(),
    )
    requests = json.loads((CUBIC / "requests-1.json").read_text())
    require(offset == requests["median_offset"]
            and [row["build"] for row in calibration] == requests["calibration_builds"],
            "Frozen area correction differs")
    return points, {
        "frozen_resource_ref": ref, "frozen_resource_sha256": digest,
        "matched_formulas": len(points), "median_integration_offset_lut4": offset,
        "calibration_builds": len(calibration),
    }


def timing(stock_cycles, saved):
    require(0 <= saved < stock_cycles, "Projected savings outside the stock cycle window")
    return {
        "estimated_cycles_saved": saved,
        "stock_clock_speedup": stock_cycles / (stock_cycles - saved),
        "break_even_clock_ratio": 1 - saved / stock_cycles,
    }


def replay():
    candidate_path = CUBIC / "cubic-local-candidates.json"
    placement_path = CUBIC / "cubic-placement.csv"
    records = json.loads(candidate_path.read_text())
    stock = json.loads((CUBIC / "cubic-stock-and-sites.json").read_text())
    qualification = json.loads((CUBIC / "qualification.json").read_text())
    object_audit = json.loads((CUBIC / "library-object-identity.json").read_text())
    loss = stock["local_placement_losses"][LOSS]
    counts = stock_counts(stock)
    stock_cycles = stock["stock"]["window_cycles"]
    require(stock["stock"] == qualification["stock"] and stock["stock"]["exit_word"] == 1
            and stock["stock"]["error"] is None
            and archive.digest(placement_path.read_bytes()) == stock["placement_sha256"],
            "Verified stock or placement receipt differs")
    placement = {row["formula"]: row for row in archive.rows(placement_path)}
    formulas = {row["formula"] for row in records}
    require(len(records) == len(formulas) == len(placement) == 195 and formulas == placement.keys(),
            "Expected identical 195-formula candidate and placement inventories")
    points, area = frozen_area(stock, qualification, formulas)

    site_counts, site_runs = Counter(), Counter()
    placed_pcs = {
        (formula, frozenset(int(pc, 16) for pc in site["pcs"])): site["runs"]
        for formula, sites in stock["verified_placement_detail"].items()
        for site in sites if site["status"] == "fused"
    }
    audited_pcs = {frozenset(int(pc, 16) for pc in site["pcs"]): site["stock_executions"]
                   for site in object_audit["sites"]}
    observed_audited_pcs = {}
    function_sites = {}
    pc_formulas = defaultdict(set)
    rows = []
    for rank, candidate in enumerate(records, 1):
        formula, size = candidate["formula"], candidate["size"]
        placed = placement[formula]
        require(tuple(map(int, (placed["rank"], placed["size"], placed["finder_saved"], placed["finder_sites"])))
                == (rank, size, candidate["saved"], candidate["places"]),
                f"Finder and placement rows disagree for {formula}")
        per_execution = cycles_per_fusion(formula, size)
        occurrences = candidate["occurrences"]
        seen = set()
        runs_by_function = Counter()
        sites_by_function = Counter()
        total_runs = 0
        for site in occurrences:
            pcs = frozenset(int(pc, 16) for pc in site["pcs"])
            runs = site["blockRuns"]
            require(len(pcs) == site["size"] == size and len(site["symbols"]) == 1
                    and site["selectedForSavings"] and seen.isdisjoint(pcs)
                    and runs > 0 and all(counts[pc] == runs for pc in pcs | {int(site["blockStart"], 16)}),
                    f"Invalid, overlapping or unverified stock occurrence for {formula}")
            seen.update(pcs)
            total_runs += runs
            function = site["symbols"][0]
            site_counts[function] += 1
            site_runs[function] += runs
            if function in loss["functions"]:
                runs_by_function[function] += runs
                sites_by_function[function] += 1
                for pc in pcs:
                    pc_formulas[pc].add(formula)
                if formula == object_audit["formula"] and function == object_audit["function"]:
                    observed_audited_pcs[pcs] = runs
            else:
                require(placed_pcs.pop((formula, pcs), None) == runs,
                        f"Application placement did not verify exact occurrence for {formula}")
        library_sites = sum(sites_by_function.values())
        library_runs = sum(runs_by_function.values())
        require(candidate["places"] == len(occurrences)
                and candidate["runs"] == total_runs
                and candidate["saved"] == (size - 1) * candidate["runs"] == candidate["overlapSafeSaved"]
                and len(occurrences) - library_sites == int(placed["placeable_sites_executed"])
                and (candidate["runs"] - library_runs) * (size - 1) == int(placed["placeable_saved"]),
                f"Library and application scope do not reconcile for {formula}")
        function_sites[formula] = [
            {"symbol": symbol, "sites": sites_by_function[symbol], "stock_executions": runs,
             **timing(stock_cycles, runs * per_execution)}
            for symbol, runs in sorted(runs_by_function.items(), key=lambda item: (-item[1], item[0]))
        ]
        isolated = points.get(formula)
        rows.append({
            "formula": formula, "finder_saved_rank": rank, "size": size,
            "finder_saved_instructions": candidate["saved"],
            "library_sites": library_sites, "library_stock_executions": library_runs,
            "library_saved_instructions": (size - 1) * library_runs,
            "estimated_cycles_per_fusion": per_execution,
            **timing(stock_cycles, library_runs * per_execution),
            "all_stock_sites_estimated_cycles_saved": candidate["runs"] * per_execution,
            "frozen_isolated_lut4": isolated,
            "frozen_integrated_lut4_delta": (
                max(0, isolated + area["median_integration_offset_lut4"]) if isolated is not None else None
            ),
        })

    require(not placed_pcs, "Unreconciled verified application sites")
    library_functions = set(loss["functions"])
    library_summary = {
        "site_memberships": sum(site_counts[f] for f in library_functions),
        "execution_memberships": sum(site_runs[f] for f in library_functions),
        "instruction_savings_memberships": sum(row["library_saved_instructions"] for row in rows),
        "symbols": len(library_functions),
        "distinct_member_pcs": len(pc_formulas),
        "member_pcs_shared_by_multiple_formulas": sum(len(names) > 1 for names in pc_formulas.values()),
    }
    require((library_summary["site_memberships"], library_summary["execution_memberships"],
             library_summary["instruction_savings_memberships"]) ==
            (loss["sites"], loss["dynamic_memberships"], loss["finder_instruction_savings"]),
            "Site audit differs from the verified linked-library loss totals")
    rows.sort(key=lambda row: (-row["estimated_cycles_saved"], row["finder_saved_rank"]))
    leader = rows[0]
    by_function = function_sites[leader["formula"]]
    audited = next(row for row in by_function if row["symbol"] == object_audit["function"])
    require(object_audit["formula"] == leader["formula"]
            and object_audit["stock_pc_trace_sha256"] == stock["stock_observer"]["roi_pcs_sha256"]
            and object_audit["stock_binary_sha256"] == stock["stock_image_sha256"]
            and observed_audited_pcs == audited_pcs
            and audited["sites"] == object_audit["matching_object_sites"]
            and audited["stock_executions"] == object_audit["matching_object_stock_executions"],
            "Leader scope differs from archived object audit")

    caps = []
    for cap in archive.CAPS:
        within = [row for row in rows if row["library_sites"] and row["frozen_integrated_lut4_delta"] is not None
                  and row["frozen_integrated_lut4_delta"] <= cap]
        caps.append({"cap_lut4": cap, "formulas_within_point_cap": len(within),
                     "best_formula": within[0]["formula"] if within else None})
    best_symbol = max(
        ((row["formula"], site) for row in rows for site in function_sites[row["formula"]]),
        key=lambda entry: entry[1]["estimated_cycles_saved"],
    )
    return {
        "schema": "isaforge.cubic_library_opportunity.v1",
        "scope": [
            "Each row projects one formula covering all its observed linked-library sites. The verified application site contributes zero library cycles.",
            "Sites are disjoint within each formula in this snapshot. Different formulas share original member PCs, so their estimates cannot be added.",
            "The existing model uses uniform shift latency for input-dependent shifts. These stock-clock projections assume full placement and omit integration and timing effects.",
            "The frozen area points screen singleton candidates only. Library replacement, candidate correctness, timing and resource fit remain unmeasured.",
        ],
        "stock_window_cycles": stock_cycles, "stock_image_sha256": stock["stock_image_sha256"],
        "stock_pc_trace_sha256": stock["stock_observer"]["roi_pcs_sha256"],
        "candidate_inventory_sha256": archive.digest(candidate_path.read_bytes()),
        "placement_sha256": stock["placement_sha256"], "formulas_ranked": len(rows),
        "library": library_summary, "area": area, "point_cap_leaders": caps,
        "saved_instruction_leader_is_cycle_leader": leader["finder_saved_rank"] == 1,
        "leader_by_linked_symbol": by_function,
        "best_single_linked_symbol": {"formula": best_symbol[0], **best_symbol[1]},
        "leader_audited_archive_member": {"object": object_audit["object"], **audited},
        "new_hardware_opportunities_charged": 0, "new_model_fits": 0,
        "ranking_by_library_cycles": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write JSON to this path instead of stdout")
    args = parser.parse_args()
    report = replay()
    if args.output:
        selection.write_json(args.output, report)
    else:
        print(json.dumps(report, indent=1, allow_nan=False))


if __name__ == "__main__":
    main()
