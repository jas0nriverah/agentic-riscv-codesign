"""Read-only diagnostics of frozen area predictions, training support and hardware decisions."""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
CAPS = (32, 64, 128)


def read(path):
    return json.loads(path.read_text())


def stats(errors):
    if not errors:
        return {"n": 0}
    delta = np.asarray(errors)
    absolute = abs(delta)
    return {
        "n": len(delta),
        "mae": float(absolute.mean()),
        "mean_pred_minus_actual": float(delta.mean()),
        "p90_abs": float(np.percentile(absolute, 90)),
        "worst_under": float(max(0, -delta.min())),
        "worst_over": float(max(0, delta.max())),
        "total_abs": float(absolute.sum()),
    }


def support_inputs():
    folder = R / "feature-comparison"
    rows = read(folder / "rows.json")
    metadata = read(ROOT / "models/base/model.json")
    names = metadata["mapping_columns"]
    cols = read(folder / "columns.json")
    with np.load(folder / "inputs.npz") as data:
        x = data["x"][:, [cols.index(k) for k in names]]
        y = data["y"]
    if list(y) != [r["lut4_count"] for r in rows] or len(names) != 217:
        raise ValueError("Training matrix/label alignment")
    by_vec = defaultdict(list)
    for v, target in zip(x, y):
        by_vec[tuple(v)].append(float(target))
    conflicts = [vals for vals in by_vec.values() if min(vals) != max(vals)]
    support = {
        "rows": len(y),
        "unique_vectors": len(by_vec),
        "unique_formulas": len({r["formula"] for r in rows}),
        "different_labels_same_vector": len(conflicts),
        "rows_in_conflicts": sum(map(len, conflicts)),
        "largest_within_vector_lut_difference": max((max(v) - min(v) for v in conflicts), default=0),
        "empirical_min_train_mae_for_217": sum(abs(a - median(v)) for v in conflicts for a in v) / len(y),
        "min_unavoidable_training_cap_errors": {
            cap: sum(min(sum(a <= cap for a in v), sum(a > cap for a in v)) for v in conflicts)
            for cap in CAPS
        },
    }
    return rows, names, x, by_vec, support


def panels():
    for name in ("research-baselines", "application-transfer", "arithmetic-stress", "selection-validation"):
        folder = R / name
        features = read(folder / "features.json")
        if name == "selection-validation":
            points = read(folder / "predictions.json")
            if len(points["candidate_ids"]) != len(points["models"]["mapping217"]):
                raise ValueError("Mismatched selection-validation points")
            lookup = dict(zip(points["candidate_ids"], points["models"]["mapping217"]))
            obs = [
                {
                    "id": r["candidate_id"],
                    "formula": r["formula"],
                    "group": r["template"],
                    "measured_lut4": r["lut4"],
                    "predictions": {"base": lookup[r["candidate_id"]]},
                }
                for r in read(folder / "labels.json")
            ]
        else:
            obs = read(folder / "observations.json")["rows"]
        yield name, features, obs


def audit_area():
    rows, names, x, by_vec, support = support_inputs()
    raw = {r["formula"] for r in rows}
    low, high = x.min(axis=0), x.max(axis=0)
    valid = high != low
    scale = x[:, valid].std(axis=0)
    scaled = x[:, valid] / scale
    output, panel_formulas = {}, {}
    for name, features, observations in panels():
        features_by_id = {f["candidate_id"]: f for f in features["records"]}
        if set(features_by_id) != {r["id"] for r in observations}:
            raise ValueError("Mismatched feature IDs")
        columns = [features["columns"].index(n) for n in names]
        groups, matches, signed, diag = defaultdict(list), defaultdict(list), [], []
        for r in observations:
            f = features_by_id[r["id"]]
            if f["formula"] != r["formula"]:
                raise ValueError("Mismatched formula")
            v = np.asarray(f["values"])[columns]
            same = tuple(v) in by_vec
            exact = r["formula"] in raw
            p, y = r["predictions"]["base"], r["measured_lut4"]
            key = ("seen_formula" if exact else "new_formula") + ("_seen_vector" if same else "_new_vector")
            matches[key].append(p - y)
            for g in r.get("families", [r.get("group", "all")]):
                groups[g].append(p - y)
            signed.append(p - y)
            delta = scaled - v[valid] / scale
            distance = math.sqrt(float(np.min(np.mean(delta * delta, axis=1))))
            diag.append(
                {
                    "id": r["id"],
                    "formula": r["formula"],
                    "pred": p,
                    "actual": y,
                    "error": p - y,
                    "distance": distance,
                    "outside_range": bool(np.any((v < low) | (v > high))),
                    "cap_margin": min(abs(p - cap) for cap in CAPS),
                    "cap_error": any((p <= cap) != (y <= cap) for cap in CAPS),
                }
            )
        n = len(diag)
        count = math.ceil(n / 5)
        acquisitions = {}
        for k in ("cap_margin", "distance"):
            sample = sorted(diag, key=lambda r: (r[k] if k == "cap_margin" else -r[k], r["id"]))[:count]
            acquisitions[k] = {
                "queried": count,
                "distinct_cap_errors_found": sum(r["cap_error"] for r in sample),
                "mean_abs_error_in_sample": mean(abs(r["error"]) for r in sample),
            }
        panel_formulas[name] = {r["formula"] for r in diag}
        output[name] = {
            "base": stats(signed),
            "training_match": {k: stats(v) for k, v in matches.items()},
            "groups": {k: stats(v) for k, v in groups.items()},
            "any_cap_error": sum(r["cap_error"] for r in diag),
            "cap_errors": {
                cap: {
                    "FA": sum(r["pred"] <= cap < r["actual"] for r in diag),
                    "FR": sum(r["actual"] <= cap < r["pred"] for r in diag),
                }
                for cap in CAPS
            },
            "outside_training_range": stats([r["error"] for r in diag if r["outside_range"]]),
            "inside_training_range": stats([r["error"] for r in diag if not r["outside_range"]]),
            "fixed_20pct_query": acquisitions,
            "random_expected_errors": count * sum(r["cap_error"] for r in diag) / n,
            "top_abs_errors": sorted(diag, key=lambda r: -abs(r["error"]))[:3],
        }
    return support, output, raw, panel_formulas


def compare_picks(pool, cap, n, area, order):
    def key(c):
        cost = c[area] if c[area] is not None else 0
        if order == "merit":
            priority = (-c["placeable_saved"], -c["estimated_cycles_saved"])
        elif order == "estimated_cycles":
            priority = (-c["estimated_cycles_saved"],)
        elif order == "actual_cycles":
            priority = (-c["actual_cycles_saved"],)
        else:
            priority = (-c["speedup"],)
        return (max(0, cost - cap), *priority, c["formula"])

    opened = sorted(pool, key=key)[:n]
    return {
        "attempted": [c["candidate_id"] for c in opened],
        "best": max([1.0] + [c["speedup"] for c in opened if c["lut_delta"] <= cap]),
    }


def bridge(candidates, transfer):
    """Compare area estimates on identical labeled formulas, retaining their split provenance."""
    import subprocess

    targets = json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                "225b9d9fa5f0114a120e5e23bb08566cc181d994:results/2026-10-13/synthesis-metrics.json",
            ],
            cwd=ROOT,
        )
    )
    labels = {r["formula"]: int(r["ice40_lut4_count"]) for r in targets}
    folds = {k: v["median_offset"] for k, v in read(R / "pace-cycle-selection/folds.json").items()}
    oof = {r["formula"]: r for r in read(R / "feature-comparison/predictions.json")}
    preds = transfer["isolated_lut4_by_formula"]
    points = {r["candidate_id"]: r for r in read(R / "pace-cycle-selection/points.json")}
    comparisons = []
    for c in candidates:
        f = c["formula"]
        p = points[c["candidate_id"]]
        if f in oof and oof[f]["actual_lut4"] != labels[f]:
            raise ValueError("Archive isolated labels differ")
        comparisons.append(
            {
                "program": c["program"],
                "formula": f,
                "actual_isolated": labels.get(f),
                "actual_delta": c["lut_delta"],
                "offset": folds[c["program"]],
                "v1": p["original_isolated_point"],
                "resource": p["resource_isolated_point"],
                "base_group_oof": oof[f]["predicted_lut4"]["mapping217"] if f in oof else None,
                "workload_excluded": preds.get(f),
            }
        )

    def scores(subset, methods):
        common = [
            r for r in subset if r["actual_isolated"] is not None and all(r[m] is not None for m in methods)
        ]
        out = {}
        for m in methods:
            by_formula = defaultdict(list)
            for r in common:
                by_formula[r["formula"]].append(abs(r[m] - r["actual_isolated"]))
            if not common:
                continue
            out[m] = {
                "memberships": len(common),
                "cores": len(by_formula),
                "core_macro_mae": mean(mean(v) for v in by_formula.values()),
                "row_mae": mean(abs(r[m] - r["actual_isolated"]) for r in common),
                "signed_bias": mean(r[m] - r["actual_isolated"] for r in common),
                "budget_errors_by_cap": {
                    cap: {
                        "FA": sum(r[m] + r["offset"] <= cap < r["actual_delta"] for r in common),
                        "FR": sum(r["actual_delta"] <= cap < r[m] + r["offset"] for r in common),
                    }
                    for cap in (100, 250, 500, 750)
                },
            }
        return out

    modes = ("v1", "resource", "workload_excluded")
    return {
        "oof_join": scores(comparisons, (*modes, "base_group_oof")),
        "archive_join": scores(comparisons, modes),
        "perfect_isolated_plus_fold_offset": scores(comparisons, ("actual_isolated",)),
        "outside_base_training": scores([r for r in comparisons if r["base_group_oof"] is None], modes),
        "rows": comparisons,
    }


def additional_measurements(candidates):
    with (ROOT / "hw/engine/results/placeability.csv").open() as f:
        inv = {
            (r["program"], r["formula"]): r for r in csv.DictReader(f) if int(r["placeable_sites_executed"])
        }
    with (ROOT / "hw/results/baseline.csv").open() as f:
        stock = {r["benchmark"]: r for r in csv.DictReader(f)}
    known = {(r["program"], r["formula"]) for r in candidates}
    extras = []
    for path in sorted((ROOT / "hw/engine/results/builds").glob("*.json")):
        b = read(path)
        if len(b["slots"]) != 1 or b["problems"]:
            continue
        for r in b["rows"]:
            k = (r["benchmark"], r["formula"])
            if k not in inv or k in known:
                continue
            proof = b["programs"][k[0]]
            base = stock[k[0]]
            t = inv[k]
            assert b["id"] == path.stem and b["priority"] == [k[1]]
            assert (
                proof["verified"]
                and proof["stock_unchanged"]
                and all(v["ok"] for v in b["microtest"]["runs"].values())
            )
            assert proof["instret_saved"] == int(t["placeable_saved"])
            assert proof["per_formula"][k[1]]["fused_sites_executed"] == int(t["placeable_sites_executed"])
            assert r["baseline_cycles"] == int(base["cycles"]) and r["candidate_cycles"] == proof["cycles"]
            assert b["luts"]["delta"] == r["luts"] - int(base["luts"])
            assert set(map(int, b["fmax_mhz"]["per_seed"])) == set(range(1, 11))
            assert r["candidate_period_ns"] >= r["baseline_period_ns"]
            reproduced = (r["baseline_cycles"] / r["candidate_cycles"]) * (
                r["baseline_period_ns"] / r["candidate_period_ns"]
            )
            # Both period columns and the published speedup were rounded to four decimals.
            assert abs(reproduced - r["speedup"]) < 0.00006
            extras.append(
                {
                    "program": k[0],
                    "formula": k[1],
                    "finder_rank": int(t["rank"]),
                    "build": b["id"],
                    "candidate_id": r["candidate_id"],
                    "speedup": r["speedup"],
                    "lut_delta": b["luts"]["delta"],
                }
            )
    return extras


def routing_stability(cores, by_program, stocks):
    """Fixed odd/even split, using the same seed subset for stock and candidate."""

    def ranks(values):
        ordered = sorted(values)
        return [(ordered.index(v) + (ordered.count(v) - 1) / 2) for v in values]

    groups = [[str(n) for n in range(1, 11) if n % 2 == parity] for parity in (1, 0)]
    clocks = [[median(core["clocks"][s] for s in seeds) for core in cores.values()] for seeds in groups]
    rho = float(np.corrcoef(ranks(clocks[0]), ranks(clocks[1]))[0, 1])
    split_rows = []
    for program, pool in by_program.items():
        for cap in (100, 250, 500, 750):
            winners = []
            split_scores = []
            for seeds in groups:
                base = median(stocks[s] for s in seeds)
                candidates = [(1.0, "stock")]
                for r in pool:
                    if r["lut_delta"] <= cap:
                        clk = median(cores[r["build"]]["clocks"][s] for s in seeds)
                        speed = r["cycle_only"] * min(1, clk / base)
                        if speed > 1:
                            candidates.append((speed, r["formula"]))
                split_scores.append({formula: speed for speed, formula in candidates})
                speed, formula = min(candidates, key=lambda t: (-t[0], t[1]))
                winners.append({"formula": formula, "speed": speed})
            split_rows.append(
                {
                    "program": program,
                    "cap": cap,
                    "odd_even_winners": winners,
                    "even_regret_from_odd_choice": winners[1]["speed"]
                    - split_scores[1].get(winners[0]["formula"], 1.0),
                }
            )
    return {
        "odd_even_median_clock_rank_correlation": rho,
        "different_odd_even_winners": sum(
            x["odd_even_winners"][0]["formula"] != x["odd_even_winners"][1]["formula"] for x in split_rows
        ),
        "nonempty_program_caps": len(split_rows),
        "winners": split_rows,
    }


def hardware(raw, panel_formulas, transfer):
    points = {r["candidate_id"]: r for r in read(R / "pace-cycle-selection/points.json")}
    candidates = read(R / "pace-hardware-selection/candidates.json")
    cores = {}
    by_program = defaultdict(list)
    with (ROOT / "hw/dryrun/critical_paths.csv").open() as stream:
        stocks = {r["seed"]: float(r["fmax_mhz"]) for r in csv.DictReader(stream) if r["core"] == "stock"}
    if set(stocks) != set(map(str, range(1, 11))) or abs(median(stocks.values()) - 61.48) > 0.011:
        raise ValueError("Archive stock routing identities")
    seed_wins = Counter()
    for r in candidates:
        p = points[r["candidate_id"]]
        if (r["formula"], r["program"], r["build"]) != (p["formula"], p["program"], p["build"]) or not r[
            "verified"
        ]:
            raise ValueError("Hardware identities")
        core = r["build"]
        if core not in cores:
            receipt = read(ROOT / f"hw/engine/results/builds/{core}.json")
            clocks = receipt["fmax_mhz"]["per_seed"]
            arcs = sum(z["unit_on_arc"] == "True" for z in receipt["critical_path"]["rows"])
            cores[core] = {
                "clocks": clocks,
                "arcs": arcs,
                "mhz": median(clocks.values()),
                "span_mhz": max(clocks.values()) - min(clocks.values()),
            }
        clocks = cores[core]["clocks"]
        if stocks.keys() != clocks.keys():
            raise ValueError("Seed coverage")
        wins = sum(r["cycle_only"] * min(1, clocks[s] / stocks[s]) > 1 for s in stocks)
        seed_wins["all" if wins == 10 else "none" if wins == 0 else "mixed"] += 1
        by_program[r["program"]].append({**p, **r})
    modes = {
        "current": ("screen", "merit"),
        "exact_area_only": ("lut_delta", "merit"),
        "resource_no_probe": ("integrated_point", "merit"),
        "workload_excluded": ("control", "merit"),
        "cycle_first": ("screen", "estimated_cycles"),
        "exact_cycles": ("screen", "actual_cycles"),
        "exact_time": ("screen", "speedup"),
        "joint_oracle": ("lut_delta", "speedup"),
    }
    decisions = []
    for base in read(R / "pace-targeted-area/decisions.json")["decisions"]:
        p, cap, n = base["program"], base["cap"], base["build_allowance"]
        pool = []
        for r in by_program[p]:
            receipt = base["probes"].get(r["formula"], {})
            area = r["integrated_point"]
            if receipt.get("status") == "ok":
                area = receipt["isolated_lut4"] + base["median_overhead"]
            point = transfer["isolated_lut4_by_formula"].get(r["formula"])
            pool.append(
                {
                    **r,
                    "screen": area,
                    "control": point + base["median_overhead"] if point is not None else None,
                }
            )
        picks = {k: compare_picks(pool, cap, n, *v) for k, v in modes.items()}
        if (
            picks["current"]["attempted"] != [a["candidate_id"] for a in base["after"]["attempted"]]
            or picks["current"]["best"] != base["after"]["speedup"]
        ):
            raise ValueError("Failed to reproduce the existing selector")
        decisions.append({"program": p, "cap": cap, "builds": n, "modes": picks})
    formulas = {r["formula"] for r in candidates}
    return {
        "area_bridge": bridge(candidates, transfer),
        "extra_receipts": additional_measurements(candidates),
        "split_seeds": routing_stability(cores, {p: pool for p, pool in by_program.items() if pool}, stocks),
        "archive_rows": len(candidates),
        "distinct_cores": len(cores),
        "in_base_training_formulas": len(formulas & raw),
        "in_base_training_rows": sum(r["formula"] in raw for r in candidates),
        "hardware_formulas_in_curated_panels": {k: len(v & formulas) for k, v in panel_formulas.items()},
        "stock_mhz_by_seed": stocks,
        "mixed_seed_outcomes": dict(seed_wins),
        "routing": {
            "total_arcs": 10 * len(cores),
            "arcs_containing_unit": sum(r["arcs"] for r in cores.values()),
            "cores_with_unit_on_any_arc": sum(r["arcs"] > 0 for r in cores.values()),
            "median_within_core_ten_seed_span_mhz": median(r["span_mhz"] for r in cores.values()),
        },
        "decisions": decisions,
    }


def figure(result, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    matplotlib.rcParams["svg.hashsalt"] = "ISAForge-evidence"
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.2), layout="constrained")
    panels = result["panels"]
    groups = panels["research-baselines"]["groups"]
    labels = sorted(groups, key=lambda g: groups[g]["total_abs"])
    shares = [
        100 * groups[g]["total_abs"] / panels["research-baselines"]["base"]["total_abs"] for g in labels
    ]
    axes[0].barh([g.replace("_", " ") for g in labels], shares, color="#327783")
    axes[0].set(
        title="Where the 192-circuit test accumulates error",
        xlabel="Share of absolute LUT4 error (%)",
        xlim=(0, 52),
    )
    for i, value in enumerate(shares):
        axes[0].text(value + 0.45, i, f"{value:.0f}%", va="center", fontsize=9)
    names = ["research-baselines", "application-transfer", "arithmetic-stress", "selection-validation"]
    positions = np.arange(len(names))
    for k, shift, color, label in (
        ("cap_margin", -0.18, "#327783", "Closest to a budget"),
        ("distance", 0.18, "#d99242", "Most distant from training"),
    ):
        values = [
            100 * panels[p]["fixed_20pct_query"][k]["distinct_cap_errors_found"] / panels[p]["any_cap_error"]
            for p in names
        ]
        axes[1].barh(positions + shift, values, height=0.34, color=color, label=label)
    axes[1].set(
        yticks=positions,
        yticklabels=["Synthetic 192", "Applications 327", "Arithmetic 32", "Fresh features 40"],
        title="Which errors a 20% labeling budget uncovers",
        xlabel="Circuits with a budget error recovered (%)",
        xlim=(0, 105),
    )
    axes[1].legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), fontsize=8, ncol=2)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, metadata={"Date": None})
    plt.close(fig)
    if path.suffix.lower() == ".svg":
        path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--transfer", type=Path, default=R / "model-evidence-audit/transfer-predictions.json")
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()
    support, panels_result, raw, panel_formulas = audit_area()
    result = {
        "training": support,
        "panels": panels_result,
        "hardware": hardware(raw, panel_formulas, read(args.transfer)),
    }
    args.output.write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    if args.figure:
        figure(result, args.figure)


if __name__ == "__main__":
    main()
