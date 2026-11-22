"""Audit exact core reuse in the frozen shortlist and staged policy replays."""

import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.engine.route_gate import SEEDS, feasible_score
from hw.isaforge.features import candidate_id
from scripts.replay_staged_routing import replay

ENGINE = ROOT / "hw/engine/results"
SWEEP = ENGINE / "sweep-top10-placeable.csv"
STOCK = ROOT / "hw/results/baseline.csv"
STAGED = ROOT / "results/selection-iterations/routing/decisions.json"
FIXED = ROOT / "results/pace-targeted-area/decisions.json"
ADAPTIVE = ROOT / "results/selection-iterations/headroom/replay.json"
BOUNDED = ROOT / "results/cpu-node-pace/stock-shifts/headroom.json"


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def audit_sweep(stock):
    groups = defaultdict(list)
    reports = {}
    for row in read_csv(SWEEP):
        program, formula = row["program"], row["formula"]
        core = Path(row["build"]).name
        assert core == hashlib.sha256(json.dumps([formula]).encode()).hexdigest()[:12]
        if core not in reports:
            reports[core] = json.loads((ENGINE / "builds" / f"{core}.json").read_text())
        report = reports[core]
        assert report["id"] == core and report["priority"] == [formula]
        assert row["status"] == "ok" and not row["problems"]
        assert all(row[field] == "True" for field in ("verified", "stock_unchanged", "micro_ok"))
        assert set(stock) == set(report["programs"])
        assert all(proof["stock_unchanged"] for proof in report["programs"].values())
        (result,) = (r for r in report["rows"] if r["benchmark"] == program)
        identity = candidate_id(program, formula)
        assert result["candidate_id"] == identity
        area, clock = report["luts"], report["fmax_mhz"]
        assert (area["engine"], area["delta"]) == (int(row["luts"]), int(row["lut_delta"]))
        assert all(clock[field] == float(row[f"fmax_{field}"]) for field in ("min", "median", "max"))
        assert clock["min"] == min(clock["per_seed"].values())
        assert clock["max"] == max(clock["per_seed"].values())
        assert result["speedup"] == float(row["speedup"])
        feasible_score(report, stock[program], program, area["delta"])
        proof = report["programs"][program]
        assert proof["cycles_saved"] == int(row["cycle_delta"]) == proof["baseline_cycles"] - proof["cycles"]
        groups[core].append(dict(program=program, candidate_id=identity, cycles=proof["cycles"],
                                 stock_cycles=proof["baseline_cycles"], speedup=result["speedup"]))

    members = [member for group in groups.values() for member in group]
    assert len({member["candidate_id"] for member in members}) == len(members)
    shared = [dict(core=core, formula=reports[core]["priority"][0],
                   luts=reports[core]["luts"], fmax_mhz=reports[core]["fmax_mhz"], memberships=group)
              for core, group in sorted(groups.items()) if len(group) > 1]
    shared_with_different_cycles = sum(len({m["cycles"] for m in core["memberships"]}) > 1 for core in shared)
    return reports, dict(memberships=len(members), unique_cores=len(groups), shared_cores=len(shared),
                         duplicate_memberships=len(members) - len(groups),
                         shared_cores_with_different_program_cycles=shared_with_different_cycles,
                         no_reuse=dict(mappings=len(members), seed_routes=len(members) * len(SEEDS)),
                         shared=dict(mappings=len(groups), seed_routes=len(groups) * len(SEEDS)),
                         shared_receipts=shared)


def cost(mappings, routes, simulations):
    return dict(mappings=mappings, seed_routes=routes, program_simulations=simulations)


def scenario(row):
    return row["program"], row["cap"], row.get("allowance", row.get("build_allowance"))


def policy_sources(stock, reports, staged):
    fixed, adaptive, bounded = (json.loads(path.read_text()) for path in (FIXED, ADAPTIVE, BOUNDED))
    assert {fixed["configuration"], adaptive["configuration"], bounded["configuration"]} == {staged["configuration"]}
    ids = {r["candidate_id"]: core for core, report in reports.items() for r in report["rows"]}
    fixed_rows = {scenario(row): row["after"] for row in fixed["decisions"]}
    changes = {scenario(row): row for row in bounded["changed_archive_decisions"]}
    results = {"fixed": [], "adaptive": [], "bounded_adaptive": []}
    histories = (adaptive["decisions"], staged["archive_decisions"], staged["adaptive_decisions"])
    assert len({len(rows) for rows in histories}) == 1
    for row, fixed_stage, prior_stage in zip(*histories):
        key = scenario(row)
        assert key == scenario(fixed_stage) == scenario(prior_stage)
        program, cap, allowance = key
        assert row["stock_cycles"] == int(stock[program]["cycles"])
        fixed_source = fixed_rows.pop(key)
        previous = row["adaptive"]
        change = changes.pop(key, None)
        if change:
            assert change["before"] == previous
        current = change["after"] if change else previous
        assert current["speedup"] == previous["speedup"]
        assert fixed_source["attempted"] == [
            {field: a[field] for field in ("candidate_id", "formula", "outcome")}
            for a in row["current"]["attempted"]
        ]
        assert fixed_source["speedup"] == row["current"]["speedup"]
        assert fixed_source["selected"] == row["current"]["selected"]
        for name, source, archived in (("fixed", fixed_source, fixed_stage),
                                       ("adaptive", previous, prior_stage),
                                       ("bounded_adaptive", current, None)):
            prefix = source["attempted"]
            verified_prefix = row["current"]["attempted"] if name == "fixed" else prefix
            requests = [(a["candidate_id"], ids[a["candidate_id"]]) for a in prefix]
            assert all(a.get("build", core) == core for a, (_, core) in zip(prefix, requests))
            result = replay(program, cap, stock[program], requests, reports.__getitem__,
                            lambda _, report, seed: report["fmax_mhz"]["per_seed"][str(seed)], rounded=True)
            assert result["best"] == source["speedup"]
            assert len(prefix) == len(result["attempts"])
            assert [r["after"] for r in result["attempts"]] == [a["best_verified_so_far"] for a in verified_prefix]
            result.update(allowance=allowance, full_routing_best=source["speedup"])
            if archived is not None:
                assert result == archived
            results[name].append(result)
        prior_hardware = [a for a in prior_stage["attempts"] if a["opened_lut_delta"] is not None]
        bounded_hardware = [a for a in results["bounded_adaptive"][-1]["attempts"]
                            if a["opened_lut_delta"] is not None]
        assert prior_hardware == bounded_hardware
    assert not fixed_rows and not changes
    return results, bounded["staged_costs"]


def policy_cost(decisions, stock):
    workload_costs = []
    for allowance, cap in sorted({(r["allowance"], r["cap"]) for r in decisions}):
        workload = sorted((r for r in decisions if (r["allowance"], r["cap"]) == (allowance, cap)),
                          key=lambda r: r["program"])
        assert [r["program"] for r in workload] == sorted(stock)
        mapped = {}
        hits = []
        simulations = mappings = routes = 0
        for decision in workload:
            program = decision["program"]
            attempts = decision["attempts"]
            assert len({a["core"] for a in attempts}) == len(attempts)
            for attempt in attempts:
                assert attempt["simulated_cycles"] is not None
                simulations += 1
                clocks = attempt["opened_seed_mhz"]
                if attempt["opened_lut_delta"] is None:
                    assert not clocks
                    continue
                core = attempt["core"]
                mappings += 1
                routes += len(clocks)
                if core in mapped:
                    owner, cached_clocks = mapped[core]
                    assert program != owner
                    overlap = min(len(clocks), len(cached_clocks))
                    assert clocks[:overlap] == cached_clocks[:overlap]
                    hits.append(dict(program=program, core=core, first_mapped_by=owner,
                                     saved_seed_routes=overlap))
                    if len(clocks) > len(cached_clocks):
                        mapped[core] = (owner, clocks)
                else:
                    mapped[core] = (program, clocks)
        workload_costs.append(dict(allowance=allowance, cap=cap, endpoints_reproduced=len(workload),
                                   no_reuse=cost(mappings, routes, simulations),
                                   reuse=cost(len(mapped), sum(len(v[1]) for v in mapped.values()), simulations),
                                   cross_program_mapping_hits=hits))
    totals = {str(allowance): {
        mode: {field: sum(w[mode][field] for w in workload_costs if w["allowance"] == allowance)
               for field in cost(0, 0, 0)}
        for mode in ("no_reuse", "reuse")}
        for allowance in sorted({w["allowance"] for w in workload_costs})}
    return dict(totals_by_allowance=totals, workloads=workload_costs)


def main():
    stock = {row["benchmark"]: row for row in read_csv(STOCK)}
    assert all(row["match"] == "True" for row in stock.values())
    staged = json.loads(STAGED.read_text())
    reports, sweep = audit_sweep(stock)
    policies, published = policy_sources(stock, reports, staged)
    costs = {name: policy_cost(decisions, stock) for name, decisions in policies.items()}
    for allowance, stages in published.items():
        for name, key in (("adaptive", "before"), ("bounded_adaptive", "after")):
            expected = stages[key]
            assert costs[name]["totals_by_allowance"][allowance]["no_reuse"] == cost(
                expected["mappings"], expected["seeds_opened"], expected["charged_attempts"]
            )
    result = dict(
        configuration=staged["configuration"],
        inputs=[str(path.relative_to(ROOT)) for path in (SWEEP, STOCK, STAGED, FIXED, ADAPTIVE, BOUNDED, ENGINE / "builds")],
        protocol=dict(
            archive="One actual build receipt per core. Program sweep rows repeat its LUT count and clock summaries. The ten seed values are shared measurements without independent cross-program replicates.",
            workload="Each policy, allowance and cap starts cold and processes the programs in lexicographic order. The matched baseline resets cache for every program. Both replays use the same recorded candidate order, stage decisions and logical seed prefixes. Reused prefixes fill the same requests, and any additional seeds extend the cached prefix.",
            policy_sources="Fixed requests use the targeted-area after-prefix. The prior adaptive requests use the committed headroom replay. Bounded adaptive substitutes the published changed prefixes and verifies that all mapped attempts and their exact seed prefixes agree with the prior adaptive replay.",
            cache_identity="Archive build ID hashes the ordered formula list within one archived protocol. Across build sessions, reuse requires matching generated and base RTL, slot layout, core configuration, device/package, synthesis and routing tool binaries and flags, timing/pin constraints and seed schedule. Each cached route also binds the mapped netlist and seed. Integrated LUT delta binds the stock area reference. Archive receipts lack integrated tool binary hashes, so the evidence applies within this archive.",
            cost_scope="Counts are integrated mappings, seed routes and candidate-program simulation attempts. The simulator binary and core microtests can also be shared for an identical simulator build. Rewriting, fused image execution and output, stock-equivalence and cycle verification remain program-specific. The archive already deduplicated core builds. Policy counts are retrospective and elapsed time was unmeasured.",
        ),
        sweep=sweep,
        staged_policies=costs,
    )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
