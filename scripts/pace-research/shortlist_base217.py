"""Test frozen cache-only base217 ordering on the measured PicoRV32 shortlist."""

import argparse
from collections import Counter
import json
from math import exp, log
import os

from crc32_mixed_rank import COMPARISON, read
from exact_source_sha import exact_cache, json_sha, np, predict, require, runtime, sha
import replay_cycle_selection as selection

ROOT = exact_cache.ROOT
ARCHIVE = selection.archive
FROZEN = ROOT / "results/pace-cycle-selection"


def overlap(rows, matrix, columns):
    fit = read(COMPARISON / "rows.json")
    metadata = read(ROOT / "models/base/model.json")["training_provenance"]
    require([r["development_index"] for r in fit] == metadata["fit_indices"], "Base fitting rows differ")
    names = read(COMPARISON / "columns.json")
    selected = list(runtime.mapping_indices())
    with np.load(COMPARISON / "inputs.npz") as packed:
        train = packed["x"][:, [names.index(column) for column in columns]]
    require(len(train) == len(fit), "Base fitting rows and features disagree")
    trained_formulas = {r["formula"] for r in fit}
    full = {json_sha(v.astype(float).tolist()) for v in train}
    mapped = {json_sha(v.astype(float).tolist()) for v in train[:, selected]}
    return {row["candidate_id"]: dict(
        formula=row["formula"] in trained_formulas,
        full336=json_sha(v.astype(float).tolist()) in full,
        selected217=json_sha(v[selected].astype(float).tolist()) in mapped,
    ) for row, v in zip(rows, matrix, strict=True)}


def summary(trials):
    return dict(scenarios=len(trials), attempts=sum(row["spent"] for row in trials),
                over_cap_attempts=sum(row["infeasible"] for row in trials),
                verified_faster=sum(row["speedup"] > 1 for row in trials),
                matches_oracle=sum(row["gap"] == 0 for row in trials),
                geomean_speedup=round(exp(sum(log(row["speedup"]) for row in trials) / len(trials)), 6))


def summarize_groups(attempts, field, keys):
    return {str(key): {str(n): {
        name: summary([r for r in attempts if (r[field], r["allowance"], r["comparator"]) == (key, n, name)])
        for name in ("frequency", "resource_ridge", "base217_cache_only")}
        for n in (1, 3)} for key in keys}


def cycle_prefix(pool, cap, allowance):
    def priority(c):
        overshoot = max(0, c.integrated_prediction - cap) if c.integrated_prediction is not None else 0
        return overshoot, -selection.estimated_cycles_saved(c.formula, c.size, c.saved), -c.saved, c.formula

    return tuple(sorted(pool, key=priority)[:allowance])


def reveal_prefix(prefix, outcomes, cap):
    attempts = [dict(candidate_id=c.identity, status=ARCHIVE.status(outcomes[c.identity], cap)) for c in prefix]
    winner = ARCHIVE.best([outcomes[c.identity] for c in prefix], cap)
    cycle_winner = ARCHIVE.best([outcomes[c.identity] for c in prefix], cap, "cycle_only")
    return dict(attempts=attempts, winner=winner["candidate_id"] if winner else None,
                score=winner["speedup"] if winner else 1.0,
                best_at_stock_clock=cycle_winner["cycle_only"] if cycle_winner else 1.0)


def cycle_first_rows(outcomes, frozen, stock_mhz, program):
    result = []
    # Exercise the reveal step with modified hidden areas, clocks, and scores.
    altered = {i: {**row, "lut_delta": row["lut_delta"] + 1000, "fmax_mhz": stock_mhz,
                   "speedup": row["cycle_only"]} for i, row in outcomes.items()}
    for (cap, allowance), (retired, cycle) in frozen.items():
        retired_outcome = reveal_prefix(retired, outcomes, cap)
        cycle_outcome = reveal_prefix(cycle, outcomes, cap)
        for prefix, observed in ((retired, retired_outcome), (cycle, cycle_outcome)):
            changed = reveal_prefix(prefix, altered, cap)
            require([a["candidate_id"] for a in changed["attempts"]] ==
                    [a["candidate_id"] for a in observed["attempts"]], "Outcomes altered a frozen prefix")
            require(all(a["status"] == "over_budget" for a in changed["attempts"]),
                    "Hidden-outcome perturbation did not force area rejection")
        a, b = retired_outcome["score"], cycle_outcome["score"]
        ab = "cycle_first" if b > a else "retired_first" if a > b else "tie"
        result.append(dict(program=program, cap=cap, allowance=allowance, sequence_changed=retired != cycle,
                           first_pick_changed=retired[:1] != cycle[:1], better=ab,
                           retired_first=retired_outcome, cycle_first=cycle_outcome))
    return result


def outcome_details(pool, outcomes, fit, stock_mhz):
    return {c.identity: dict(
        formula=c.formula, core=outcomes[c.identity]["build"], retired_saved=c.saved,
        forecast_cycles_saved=selection.estimated_cycles_saved(c.formula, c.size, c.saved),
        predicted_lut_delta=c.integrated_prediction, measured_lut_delta=outcomes[c.identity]["lut_delta"],
        measured_cycles_saved=outcomes[c.identity]["baseline_cycles"] - outcomes[c.identity]["cycles"],
        measured_cycle_only=outcomes[c.identity]["cycle_only"], measured_fmax_mhz=outcomes[c.identity]["fmax_mhz"],
        stock_fmax_mhz=stock_mhz, measured_speedup=outcomes[c.identity]["speedup"], fit_overlap=fit.get(c.identity),
    ) for c in pool}


def cycle_summary(rows):
    return dict(scenarios=len(rows), first_pick_changes=sum(r["first_pick_changed"] for r in rows),
                changed_sequences=sum(r["sequence_changed"] for r in rows),
                **{name: sum(r["better"] == name for r in rows)
                   for name in ("retired_first", "cycle_first", "tie")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycle-first", action="store_true", help="Replay the alternative prebuild tie-break")
    args = parser.parse_args()
    require(len(os.sched_getaffinity(0)) == 1, "Pin the replay to one CPU")
    inventory = ARCHIVE.public_inventory()
    pools = ARCHIVE.shortlist(inventory)
    requests = [exact_cache.candidate(c.program, c.formula) for pool in pools.values() for c in pool]
    model = predict.load("base")
    columns, index, archive_hashes = exact_cache.load_index(model)
    hits = [r for r in requests if r["formula"] in index]
    matrix = predict.matrix(hits, exact_cache.resolve(hits, columns, index))
    raw, _ = predict.predict(hits, matrix, "base", {"base": model})
    points = {r["candidate_id"]: r["predicted_lut4"] for r in raw}
    fit = overlap(hits, matrix, columns)
    folds = read(FROZEN / "folds.json")
    raw_archive = read(FROZEN / "decisions.json")
    published = {(r["program"], r["cap"], r["allowance"], r["policy"]): r for r in raw_archive["decisions"]}
    baseline = {r["benchmark"]: r for r in ARCHIVE.rows(ROOT / "hw/results/baseline.csv")}
    sweep = ARCHIVE.rows(ARCHIVE.RESULTS / "sweep-top10-placeable.csv")
    lookup = {(r["program"], r["formula"]): r for r in sweep}
    ridge = selection.model_points()
    labels = selection.isolated_training_labels()
    attempts, differences, screen_examples, cycle_results = [], [], [], []
    details = {}
    screen = {str(cap): Counter() for cap in ARCHIVE.CAPS}
    for program, candidates in pools.items():
        excluded = {r.formula for r in inventory if r.program == program}
        offset, support = selection.overhead_fold(program, excluded, sweep, labels)
        require(offset == folds[program]["median_offset"] and support == folds[program]["training_cores"],
                "Held-out fold differs from the published fold")
        base_pool = selection.corrected(candidates, points, offset)
        ridge_pool = selection.corrected(candidates, ridge, offset)

        def outcome(candidate):
            return ARCHIVE.open_build(candidate, lookup[candidate.program, candidate.formula], baseline)

        methods = {"frequency": (candidates, "frequency"), "resource_ridge": (ridge_pool, "integrated_cycle"),
                   "base217_cache_only": (base_pool, "integrated_cycle")}
        # Freeze all policies' request prefixes before revealing any outcome for this benchmark.
        frozen_prefixes = {(cap, n, name): [c.identity for c in ARCHIVE.ranking(pool, policy, cap)[:n]]
                           for cap in ARCHIVE.CAPS for n in (1, 3)
                           for name, (pool, policy) in methods.items()}
        if args.cycle_first:
            candidates_by_id = {c.identity: c for c in base_pool}
            cycle_frozen = {(cap, n): (
                tuple(candidates_by_id[i] for i in frozen_prefixes[cap, n, "base217_cache_only"]),
                cycle_prefix(base_pool, cap, n),
            ) for cap in ARCHIVE.CAPS for n in (1, 3)}
        comparisons = {}
        for cap in ARCHIVE.CAPS:
            for allowance in (1, 3):
                trials = {name: ARCHIVE.trial(pool, policy, cap, allowance, outcome)
                          for name, (pool, policy) in methods.items()}
                for name, trial in trials.items():
                    require([a["candidate_id"] for a in trial["attempted"]] == frozen_prefixes[cap, allowance, name],
                            "Opening outcomes changed a request prefix")
                for name in ("frequency", "resource_ridge"):
                    trial = trials[name]
                    comparator = published[program, cap, allowance, trial["policy"]]
                    require(all(comparator[k] == v for k, v in trial.items()), "Published trial differs")
                comparisons[cap, allowance] = trials

        outcomes = {c.identity: outcome(c) for c in candidates}
        if args.cycle_first:
            stock_mhz = float(baseline[program]["fmax_mhz"])
            cycle_results.extend(cycle_first_rows(outcomes, cycle_frozen, stock_mhz, program))
            details[program] = outcome_details(base_pool, outcomes, fit, stock_mhz)
        for cap in ARCHIVE.CAPS:
            for name, pool in (("base217_cache_only", base_pool), ("resource_ridge", ridge_pool)):
                for c in pool:
                    measurement = outcomes[c.identity]
                    measured = measurement["lut_delta"] > cap
                    if c.integrated_prediction is None:
                        screen[str(cap)][name + "_missing"] += 1
                    elif (c.integrated_prediction > cap) != measured:
                        label = "_false_feasible" if measured else "_false_over_cap"
                        screen[str(cap)][name + label] += 1
                        screen_examples.append(dict(program=program, cap=cap, model=name, formula=c.formula,
                                                    candidate_id=c.identity, predicted_lut_delta=c.integrated_prediction,
                                                    actual_lut_delta=measurement["lut_delta"],
                                                    measured_speedup=measurement["speedup"], fit_overlap=fit.get(c.identity)))
        for (cap, allowance), trials in comparisons.items():
            winner = ARCHIVE.best(outcomes.values(), cap)
            oracle = winner["speedup"] if winner else 1.0
            for name, trial in trials.items():
                attempts.append(dict(program=program, cap=cap, allowance=allowance, comparator=name,
                                     oracle_speedup=oracle, gap=round(oracle - trial["speedup"], 4), **trial))
            mixed = trials["base217_cache_only"]
            for name in ("frequency", "resource_ridge"):
                other = trials[name]
                if mixed["speedup"] != other["speedup"]:
                    differences.append(dict(program=program, cap=cap, allowance=allowance, comparator=name,
                                            base217=mixed["speedup"], other=other["speedup"],
                                            base217_candidate=mixed["selected"], other_candidate=other["selected"],
                                            base217_attempts=mixed["attempted"], other_attempts=other["attempted"]))
    if args.cycle_first:
        before = read(ROOT / "results/cpu-node-pace/base217-shortlist.json")
        require([r for r in attempts if r["comparator"] == "base217_cache_only"] == before["base217_decisions"],
                "Published retired-first baseline changed")
        print(json.dumps(dict(
            scope="Archived shortlist. Compare retired-first and cycle-first under the same frozen base217 points, "
                  "program-and-formula-held-out additive offsets, and zero predicted overshoot for missing points. "
                  "Both policies rank overshoot first. Outcomes are opened after freezing both request prefixes. "
                  "Routed Fmax and verified speedups come from the original archive.",
            model_sha256=predict.MODELS["base"][0], baseline_sha256=sha(ROOT / "results/cpu-node-pace/base217-shortlist.json"),
            decisions_by_program={p: [r for r in cycle_results if r["program"] == p] for p in pools},
            candidate_details_by_program=details,
            hidden_outcome_checks=len(cycle_results) * 2,
            totals_by_program={p: cycle_summary([r for r in cycle_results if r["program"] == p]) for p in pools},
            totals_by_allowance={n: cycle_summary([r for r in cycle_results if r["allowance"] == n]) for n in (1, 3)},
            totals=cycle_summary(cycle_results),
        ), indent=2, allow_nan=False))
        return

    first_pick_changes = []
    firsts = {(r["program"], r["cap"], r["comparator"]): r["attempted"][0]
              for r in attempts if r["allowance"] == 1 and r["attempted"]}
    for (program, cap, name), pick in firsts.items():
        base = firsts[program, cap, "base217_cache_only"]
        if pick["candidate_id"] != base["candidate_id"]:
            first_pick_changes.append(dict(program=program, cap=cap, comparator=name,
                                           base217={**base, "fit_overlap": fit.get(base["candidate_id"])},
                                           other={**pick, "fit_overlap": fit.get(pick["candidate_id"])}))
    unique = {r["formula"]: fit[r["candidate_id"]] for r in hits}
    print(json.dumps(dict(
        scope="Seven nonempty and one empty benchmark shortlist, four reused caps, stock fallback 1.0x. "
              "Target outcomes are opened only through charged attempts and then for the shortlist oracle. "
              "The offset excludes the held-out workload and its formulas. The frozen base model itself is not held out.",
        configuration=ARCHIVE.CONFIG, published_folds_sha256=sha(FROZEN / "folds.json"),
        published_decisions_sha256=sha(FROZEN / "decisions.json"), model_sha256=predict.MODELS["base"][0],
        cache_source_sha256=archive_hashes,
        fits=0, native_extractions=0, builds=0,
        coverage=dict(memberships=len(requests), cache_hits=len(hits),
                      unique_formulas=len({r["formula"] for r in requests}), unique_cache_hits=len(unique),
                      misses=[r for r in requests if r["candidate_id"] not in points]),
        fitting_overlap={name: dict(memberships=sum(r[name] for r in fit.values()),
                                   unique_formulas=sum(r[name] for r in unique.values()))
                         for name in ("formula", "full336", "selected217")},
        base217_decisions=[r for r in attempts if r["comparator"] == "base217_cache_only"],
        totals_by_program=summarize_groups(attempts, "program", pools),
        totals_by_cap=summarize_groups(attempts, "cap", ARCHIVE.CAPS),
        first_pick_changes=first_pick_changes, score_differences=differences, integrated_screen_disagreements=screen,
        integrated_screen_examples=screen_examples,
    ), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
