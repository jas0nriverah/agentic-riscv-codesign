"""Count direct-input alternatives in a singleton placement inventory."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from isaforge.software_dominance import alternative_at_fused_site, direct_input


def report(placements: list[dict], shortlist: list[dict], receipt: dict | None = None) -> dict:
    counts = Counter(dict.fromkeys((
        "inventory_rows", "rows_with_executed_fusion_placements", "shortlist_rows", "direct_input_rows",
        "direct_input_rows_with_executed_fusion_placements", "direct_input_shortlist_rows",
    ), 0))
    shortlist_identities = {(row["program"], row["formula"]) for row in shortlist}
    opportunities = []
    for row in placements:
        program, formula = row["program"], row["formula"]
        executed = int(row["placeable_sites_executed"])
        shortlisted = (program, formula) in shortlist_identities
        projection = direct_input(formula)
        counts["inventory_rows"] += 1
        counts["rows_with_executed_fusion_placements"] += int(executed > 0)
        counts["shortlist_rows"] += int(shortlisted)
        if projection is None:
            continue

        counts["direct_input_rows"] += 1
        counts["direct_input_rows_with_executed_fusion_placements"] += int(executed > 0)
        counts["direct_input_shortlist_rows"] += int(shortlisted)
        opportunities.append({
            "program": program,
            "finder_rank": int(row["rank"]),
            "formula": formula,
            "direct_input": projection,
            "finder_saved": int(row["finder_saved"]),
            "executed_fusion_placements": executed,
            "placeable_saved": int(row["placeable_saved"]),
            "placement_gap": row["gap_reasons"],
            "shortlisted": shortlisted,
        })

    result = {"counts": dict(counts), "opportunities": opportunities}
    if receipt is not None:
        if len(receipt["slots"]) != 1 or receipt["problems"]:
            raise ValueError("Expected a clean singleton receipt")
        formula = receipt["slots"][0]["formula"]
        sites = []
        for program, outcome in receipt["programs"].items():
            for site in outcome["sites"]:
                if site["formula"] != formula:
                    raise ValueError("Site formula differs from the singleton slot")
                alternative = alternative_at_fused_site(site)
                if alternative is not None:
                    sites.append({
                        "program": program,
                        "function": site["function"],
                        "member_pcs": site["pcs"],
                        "runs": site["runs"],
                        "source": alternative.source,
                        "destination": alternative.destination,
                        "local_replacement": alternative.operation,
                    })
        result["receipt"] = {"id": receipt["id"], "formula": formula, "sites": sites}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--placement", type=Path, default=Path("hw/engine/results/placeability.csv"))
    parser.add_argument("--shortlist", type=Path, default=Path("results/pace-hardware-selection/candidates.json"))
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    with args.placement.open(newline="") as source:
        placements = list(csv.DictReader(source))
    shortlist = json.loads(args.shortlist.read_text())
    receipt = json.loads(args.receipt.read_text()) if args.receipt else None
    print(json.dumps(report(placements, shortlist, receipt), indent=2))


if __name__ == "__main__":
    main()
