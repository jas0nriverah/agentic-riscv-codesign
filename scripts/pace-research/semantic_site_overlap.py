"""Bound alias-group retirement savings using archived stock member PCs."""

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "hw/engine/results"


@dataclass(frozen=True)
class Site:
    formula: str
    pcs: frozenset
    runs: int

    @property
    def saved(self):
        return (len(self.pcs) - 1) * self.runs


def archive_sites(targets):
    receipts = defaultdict(set)
    sites = defaultdict(dict)
    receipt_hashes = {}
    for path in sorted((ENGINE / "builds").glob("*.json")):
        data = path.read_bytes()
        document = json.loads(data)
        if document["problems"]:
            continue
        for program, result in document["programs"].items():
            if not (result["verified"] and result["stock_unchanged"]
                    and result["instret_saved"] == result["instret_saved_predicted"]):
                continue
            for row in result["sites"]:
                formula = row["formula"]
                key = program, formula
                if key not in targets or row["status"] != "fused" or not row["runs"]:
                    continue
                pcs = frozenset(int(pc, 16) for pc in row["pcs"])
                if len(pcs) != int(targets[key]["size"]) or row["runs"] < 1:
                    raise ValueError(f"Invalid member count or run count in {path} for {key}")
                site = Site(formula, pcs, row["runs"])
                if sites[key].setdefault(pcs, site) != site:
                    raise ValueError(f"Conflicting archived run counts for {key} at {pcs}")
                receipts[key].add(path.stem)
                receipt_hashes[path.stem] = sha256(data).hexdigest()
    return sites, receipts, receipt_hashes


def maximum_disjoint_saved(sites, neighbors):
    """Solve each connected component of the known member-PC overlap graph."""
    remaining = set(range(len(sites)))

    @lru_cache(None)
    def best(component):
        if not component:
            return 0
        pivot = max(sorted(component), key=lambda i: len(neighbors[i] & component))
        others = component - {pivot}
        return max(best(others), sites[pivot].saved + best(others - neighbors[pivot]))

    total = 0
    while remaining:
        todo = {min(remaining)}
        component = set()
        while todo:
            site = todo.pop()
            component.add(site)
            todo.update(neighbors[site] - component)
        remaining -= component
        total += best(frozenset(component))
    return total


def group_bound(program, targets, archived, receipts):
    known = []
    rows = []
    for target in targets:
        key = program, target["target"]
        sites = sorted(archived[key].values(), key=lambda s: tuple(sorted(s.pcs)))
        dynamic = sum(site.saved for site in sites)
        if len(sites) > target["sites"] or dynamic > target["saved"]:
            raise ValueError(f"Archived PC coverage exceeds singleton counts for {key}")
        if (len(sites) == target["sites"]) != (dynamic == target["saved"]):
            raise ValueError(f"Archived PC counts and dynamic savings disagree for {key}")
        rows.append({
            **target,
            "known_executed_sites": len(sites),
            "known_singleton_saved": dynamic,
            "receipts": sorted(receipts[key]),
        })
        known.extend(sites)
    missing = sum(row["saved"] - row["known_singleton_saved"] for row in rows)

    previous = defaultdict(set)
    neighbors = [set() for _ in known]
    overlap_pcs = set()
    for index, site in enumerate(known):
        for pc in site.pcs:
            for other in previous[pc]:
                neighbors[index].add(other)
                neighbors[other].add(index)
                if known[other].formula != site.formula:
                    overlap_pcs.add(pc)
            previous[pc].add(index)

    blocked = Counter()
    selected = Counter()
    claimed = set()
    rank_saved = 0
    for index, site in enumerate(known):
        if any(known[j].formula != site.formula for j in neighbors[index]):
            blocked[site.formula] += 1
        if not claimed.intersection(site.pcs):
            selected[site.formula] += 1
            claimed.update(site.pcs)
            rank_saved += site.saved
    for row in rows:
        row["known_sites_conflicting_with_another_target"] = blocked[row["target"]]
        row["known_sites_kept_by_rank_pc_filter"] = selected[row["target"]]
    optimal = maximum_disjoint_saved(known, neighbors)
    best_singleton = max(row["saved"] for row in rows)
    upper = optimal + missing
    return {
        "targets": rows,
        "executed_pc_coverage": "partial" if missing else "complete",
        "cross_target_overlap_pcs": [hex(pc) for pc in sorted(overlap_pcs)],
        "known_rank_pc_filter_saved": rank_saved,
        "missing_pc_membership_saved": missing,
        "best_singleton_saved": best_singleton,
        "joint_saved_upper_bound": upper,
        "additional_saved_upper_bound_over_best_singleton": max(0, upper - best_singleton),
    }


def audit(catalog_bytes):
    catalog = json.loads(catalog_bytes)
    table = ENGINE / "placeability.csv"
    data = table.read_bytes()
    if sha256(data).hexdigest() != catalog["inventory_sha256"]:
        raise ValueError("Census and archive use different placeability inventories")
    inventory = {(r["program"], r["formula"]): r for r in csv.DictReader(data.decode().splitlines())}
    groups = {}
    targets = {}
    for program, row in catalog["by_program"].items():
        for core, group in row["multi_target_cores"].items():
            groups[program, core] = group
            for target in group["target_candidates"]:
                key = program, target["target"]
                item = inventory[key]
                expected = (int(item[k]) for k in ("rank", "size", "placeable_sites_executed", "placeable_saved"))
                if tuple(target[k] for k in ("rank", "size", "sites", "saved")) != tuple(expected):
                    raise ValueError(f"Census and inventory disagree for {key}")
                targets[key] = item
    archived, receipts, hashes = archive_sites(targets)
    results = defaultdict(dict)
    coverage = Counter()
    for (program, core), group in sorted(groups.items()):
        targets = sorted(group["target_candidates"], key=lambda row: (row["rank"], row["target"]))
        row = group_bound(program, targets, archived, receipts)
        results[program][core] = {"implementation": group["implementation"], **row}
        coverage[row["executed_pc_coverage"]] += 1
    return {
        "catalog_sha256": sha256(catalog_bytes).hexdigest(),
        "inventory_sha256": catalog["inventory_sha256"],
        "group_pc_coverage": dict(coverage),
        "receipt_sha256_by_build": hashes,
        "by_program": results,
        "scope": (
            "Retrospective within the archived placeability inventory. The rank PC filter is "
            "hypothetical and uses only archived executed sites. The upper bound maximizes "
            "PC-disjoint known saved instructions and adds all missing membership savings. "
            "It assumes stock retirement counts and the singleton site universe. Static "
            "unexecuted sites and joint liveness can reduce actual placement. Joint rewriting, "
            "program validation, integrated area, cycles and clock were not measured."
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.catalog.read_bytes()), indent=2))
