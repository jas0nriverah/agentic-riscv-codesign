"""Count first-demand physical operations across frozen acquisition trials."""

import json
from collections import Counter, defaultdict

from acquisition_stage_costs import ROOT, archive, costs
from core_reuse_audit import ENGINE, STOCK, audit_sweep, read_csv
from hw.engine.route_gate import SEEDS
from hw.engine.units import plan

STUDY = ROOT / "results/cpu-node-pace"
INPUTS = STUDY / "build-acquisition"
OPERATIONS = ("simulations", "maps", "individual_routes")


def demands(program, row):
    for attempt in row["stages"]:
        core, action, routes = attempt["core"], attempt["action"], attempt["routes"]
        if action not in ("stop_cycles", "stop_area", "stop_clock", "verify"):
            raise ValueError(f"Unsupported archive action {action}")
        yield "simulations", (program, core)
        if action != "stop_cycles":
            yield "maps", (core,)
        elif routes:
            raise ValueError("A cycle-stopped attempt reached routing")
        if routes > len(SEEDS):
            raise ValueError("Invalid seed prefix")
        for seed in SEEDS[:routes]:
            yield "individual_routes", (core, seed)


def account(trials):
    scopes = {
        "cold": lambda program, cap: (program, cap),
        "shared_programs_only": lambda program, cap: (cap,),
        "shared_caps_only": lambda program, cap: (program,),
        "shared_caps_and_programs": lambda program, cap: (),
    }
    totals, ledger = {}, []
    seen = {name: set() for name in scopes}
    for program, cap, row in trials:
        events = list(demands(program, row))
        cold = Counter(kind for kind, _ in events)
        if any(cold[kind] != row[kind] for kind in OPERATIONS):
            raise ValueError("Stage accounting differs from the frozen receipt")
        first_calls = {kind: [] for kind in OPERATIONS}
        seed_calls = defaultdict(list)
        for name, scope in scopes.items():
            count = totals.setdefault(name, dict.fromkeys(OPERATIONS, 0))
            for kind, identity in events:
                key = scope(program, cap), kind, identity
                if key in seen[name]:
                    continue
                seen[name].add(key)
                count[kind] += 1
                if name == "shared_caps_and_programs":
                    if kind == "individual_routes":
                        seed_calls[identity[0]].append(identity[1])
                    else:
                        first_calls[kind].append(identity[-1])
        first_calls["individual_routes"] = {
            core: [seeds[0], seeds[-1]] for core, seeds in seed_calls.items()
        }
        ledger.append(dict(program=program, cap=cap, best=row["best"],
                           charged=row["simulations"], first_calls=dict(first_calls)))
    return dict(trials=len(trials), charged=sum(row["simulations"] for _, _, row in trials),
                totals=totals, first_demand_ledger=ledger)


def run():
    decision_path = INPUTS / "decisions.json"
    stage_path = INPUTS / "stage-costs.json"
    decision = json.loads(decision_path.read_bytes())
    staged = json.loads(stage_path.read_bytes())
    cold = costs(decision_path)
    if json.loads(json.dumps(cold)) != staged or decision["workload"] != archive.CONFIG:
        raise ValueError("Could not reproduce the frozen staging receipt and configuration")
    reports, _ = audit_sweep({r["benchmark"]: r for r in read_csv(STOCK)})
    earlier_path = STUDY / "stock-seed-order.json"
    earlier = json.loads(earlier_path.read_bytes())["totals"]["base217_cycle_first"]["by_allowance"]
    output, used_cores = {}, set()
    for n, policies in staged["totals"].items():
        output[n] = {}
        for policy, expected in policies.items():
            trials = sorted((program, case["cap"], case[policy])
                            for program, cases in staged["programs"].items()
                            for case in cases if case["allowance"] == int(n))
            for program, _, row in trials:
                for attempt in row["stages"]:
                    core = attempt["core"]
                    if program not in reports[core]["programs"]:
                        raise ValueError("Candidate missing a verified program receipt")
                    used_cores.add(core)
            result = account(trials)
            if result["totals"]["cold"] != {key: expected[key] for key in OPERATIONS}:
                raise ValueError("Cold counts differ from the published stage totals")
            if policy == "point":
                prior = earlier[n]["ascending"]
                shared = result["totals"]["shared_caps_and_programs"]
                if (shared["maps"], shared["individual_routes"]) != (
                        prior["distinct_cores_mapped"], prior["distinct_core_seed_pairs_opened"]):
                    raise ValueError("Fixed policy differs from prior core/seed union")
            output[n][policy] = result

    for core in sorted(used_cores):
        report = reports[core]
        slot, = report["slots"]
        generated = plan([{"formula": report["priority"][0], "size": slot["size"],
                           "benchmark": slot["source"]}], allowMul=True)
        if generated["id"] != core or generated["slots"] != report["slots"]:
            raise ValueError("Archive slot layout disagrees with the engine planner")
        if set(report["fmax_mhz"]["per_seed"]) != set(map(str, SEEDS)):
            raise ValueError("Incomplete archive seed schedule")

    return dict(
        configuration=archive.CONFIG,
        scope=("Cold at the start of each policy and allowance. Process programs lexicographically, "
               "caps in numeric order, then paid requests and numeric seed demands in frozen order. "
               "Separate caches count core maps, core/seed routes, and program/core simulations. "
               "Cache hits answer only the requested logical stage and never expose other results. "
               "The stage replay fixes every paid request, gate action, prefix and endpoint. "
               "The first-demand ledger stores new core IDs (simulation program is the trial's) "
               "and inclusive ranges of newly routed seeds. "
               "Stock and verification overhead are excluded."),
        identity=("Each archived core is one build receipt with its ordered formula, generated slot "
                  "manifest, integrated area and ten seed clocks under this configuration. The receipt "
                  "and sweep are cross-checked. This archive lacks integrated tool binary and mapped "
                  "netlist hashes, so reuse is conditional on exact build inputs within this campaign. "
                  "The receipt hash binds archive evidence, not native cache inputs."),
        inputs_sha256={str(path.relative_to(ROOT)): archive.digest(path.read_bytes())
                       for path in (decision_path, stage_path, earlier_path, STOCK, ENGINE / "sweep-top10-placeable.csv")},
        build_receipt_sha256={core: archive.digest((ENGINE / "builds" / f"{core}.json").read_bytes())
                             for core in sorted(used_cores)},
        by_allowance=output,
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, allow_nan=False))
