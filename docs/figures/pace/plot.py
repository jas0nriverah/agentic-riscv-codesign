"""Render PACE figures from committed measurement and replay receipts."""

import argparse
import json
from pathlib import Path
from statistics import geometric_mean

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter


HERE = Path(__file__).resolve().parent
RECORDS = HERE.parents[2] / "results" / "cpu-node-pace"
INK = "#172a3a"
MUTED = "#465b6e"
GRID = "#dde5ed"
STOCK = "#526779"
LUT = "#ae560c"
CARRY = "#007f78"
BLUE = "#285ca0"
POLICIES = {
    "point": ("Fixed point order", STOCK),
    "point_with_bound": ("Point order with cycle bound", BLUE),
    "empirical_gain": ("Expected improvement", CARRY),
}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "text.color": INK,
    "axes.labelcolor": INK,
    "axes.edgecolor": "#9aabbb",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.titleweight": "bold",
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "grid.color": GRID,
    "axes.axisbelow": True,
    "pdf.fonttype": 42,
    "svg.fonttype": "none",
    "svg.hashsalt": "isaforge-pace",
})


def record(path):
    return json.loads((RECORDS / path).read_text(encoding="utf-8"))


def save(fig, output, stem):
    fig.savefig(output / f"{stem}.png", dpi=220)
    fig.savefig(output / f"{stem}.svg", metadata={"Date": None})
    fig.savefig(output / f"{stem}.pdf", metadata={
        "CreationDate": None,
        "ModDate": None,
    })
    plt.close(fig)


def carry_outcomes(output):
    policy = record("hard-carry/policy-outcomes.json")
    validation = record("hard-carry/validation.json")
    old_matmult = record("software/matmult-two-column.json")
    workloads = {
        "matmult-four-column-typed": "Four-column matmult",
        "edn-fir-unrolled": "FIR-unrolled EDN",
        "edn": "Original EDN control",
        "h264": "H.264 invocation",
    }
    physical_cores = [
        ("stock", "stock", "Stock", STOCK, "s"),
        ("lut-carry", "lut_serial", "LUT carry", LUT, "D"),
        ("hard-carry", "hard_carry", "Dedicated carry", CARRY, "o"),
    ]
    fig, (ax, baseline) = plt.subplots(
        1, 2, figsize=(11.5, 4.95), gridspec_kw={"width_ratios": [1.52, 1]}
    )
    fig.subplots_adjust(left=.168, right=.97, bottom=.19, top=.72, wspace=.42)
    fig.text(.04, .944, "Measured speedup of the signed 16-bit multiplier",
             fontsize=17, weight="bold")
    cap = policy["cap_integrated_lut4"]
    fig.text(.04, .89, f"PicoRV32 on iCE40 HX8K • +{cap} integrated LUT4 cap",
             fontsize=10.5, color=MUTED)

    handles = []
    for (core, physical_key, name, color, marker), offset in zip(
        physical_cores, [-.23, 0, .23]
    ):
        delta = validation[physical_key]["lut_delta"]
        handles.append(Line2D([], [], color=color, marker=marker, linestyle="none",
                              label=f"{name} (+{delta} LUT4)"))
        for i, workload in enumerate(workloads):
            row = policy["workloads"][workload]
            speedup = 1.0 if core == "stock" else (
                row["verified_outcomes"][core]["timing_adjusted_speedup"]
            )
            y = i + offset
            chosen = row["selected"] == core
            if chosen:
                ax.scatter(speedup, y, s=108, facecolors="white", edgecolors=INK,
                           linewidths=1.1, zorder=3)
            ax.scatter(speedup, y, s=35, c=color, marker=marker, zorder=4)
            if core != "stock" or chosen:
                ax.annotate(f"{speedup:.4f}×", (speedup, y), (9, 0),
                            textcoords="offset points", va="center", fontsize=8.5,
                            color=INK if chosen else color,
                            weight="bold" if chosen else "normal")
    handles.append(Line2D([], [], color=INK, marker="o", markerfacecolor="white",
                          linestyle="none", label="Selected by cached policy"))
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(.036, .857),
               ncol=4, frameon=False, handletextpad=.3, columnspacing=1.5)

    ax.set_title("A   Each workload’s matched stock baseline", loc="left", pad=12)
    ax.set_yticks(range(len(workloads)), workloads.values())
    ax.set_ylim(3.48, -.48)
    ax.set_xlim(.68, 1.64)
    ax.set_xticks([.75, 1, 1.25, 1.5])
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f×"))
    ax.set_xlabel("Timing-adjusted speedup")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(axis="x")
    ax.axvline(1, color=STOCK, linewidth=1.2)
    ax.axvline(1.25, color=MUTED, linestyle="--", linewidth=.9)
    ax.text(1.255, 3.41, "1.25× target", color=MUTED, fontsize=8, va="bottom")
    for row_boundary in [.5, 1.5, 2.5]:
        ax.axhline(row_boundary, color=GRID, linewidth=.8)

    matmult_key = "matmult-four-column-typed"
    matched_stock = validation["workloads"][matmult_key]["stock"]["window_cycles"]
    original_stock = old_matmult["rows"]["stock"]["stock_cpu"]["window_cycles"]
    software_speedup = original_stock / matched_stock
    combined = software_speedup * policy["workloads"][matmult_key]["verified_best_speedup"]
    scores = [1.0, software_speedup, combined]
    baseline.barh(range(3), scores, height=.45, color=[STOCK, BLUE, CARRY])
    for i, (name, score) in enumerate(zip(
        ["Unblocked stock", "Four-column stock", "Four-column + dedicated carry"], scores
    )):
        baseline.text(.02, i - .27, name, fontsize=8.7, va="bottom")
        baseline.annotate(f"{score:.4f}×", (score, i), (5, 0), va="center",
                          textcoords="offset points", fontsize=8.5, weight="bold")
    baseline.set_title("B   Matmult vs unblocked stock", loc="left", pad=12)
    baseline.set_ylim(2.5, -.64)
    baseline.set_xlim(0, 2.19)
    baseline.set_xticks([0, .5, 1, 1.5, 2])
    baseline.xaxis.set_major_formatter(FormatStrFormatter("%.1f×"))
    baseline.set_yticks([])
    baseline.set_xlabel("Timing-adjusted speedup")
    baseline.grid(axis="x")
    baseline.spines["left"].set_visible(False)
    fig.text(.04, .054,
             "Speedup = stock cycles / candidate cycles × clamped ratio of median routed clocks (10 seeds).",
             color=MUTED, fontsize=9)
    save(fig, output, "carry-outcomes")


def build_allowance(output):
    replay = record("build-acquisition/decisions.json")
    by_allowance = {
        allowance: [
            row for program in replay["programs"].values()
            for row in program["decisions"] if row["allowance"] == allowance
        ]
        for allowance in (1, 3)
    }
    # These primary policy endpoints match at both reported allowances.
    scores = [1.]
    request_counts = {}
    for allowance, rows in by_allowance.items():
        for row in rows:
            assert len({row[policy]["incumbent"] for policy in POLICIES}) == 1
        scores.append(geometric_mean(row["point"]["incumbent"] for row in rows))
        request_counts[allowance] = [
            sum(row[policy]["spent"] for row in rows) for policy in POLICIES
        ]

    caps = sorted({row["cap"] for row in by_allowance[3]})
    programs = len(replay["programs"])
    scenarios = len(by_allowance[3])
    best_matches = replay["totals"]["3"]["point"]["oracle_matches"]
    fig, (ax, requests) = plt.subplots(1, 2, figsize=(10.5, 4.7))
    fig.subplots_adjust(left=.108, right=.975, bottom=.27, top=.72, wspace=.32)
    fig.text(.04, .94, "Verified speedup and request cost by build allowance",
             fontsize=17, weight="bold")
    fig.text(.04, .882,
             f"Retrospective replay • {programs} programs × {len(caps)} integrated LUT4 caps "
             f"({', '.join(f'+{cap}' for cap in caps)})",
             fontsize=10.5, color=MUTED)

    ax.set_title("A   Same verified scores for all three policies", loc="left", pad=12)
    ax.axhline(1, color=STOCK, linewidth=1)
    ax.plot([0, 1, 3], scores, "o--", color=BLUE, linewidth=1.6, markersize=6)
    for allowance, score in zip([0, 1, 3], scores):
        ax.annotate(f"{score:.4f}×", (allowance, score), (0, 10),
                    textcoords="offset points", ha="center", fontsize=9, weight="bold")
    ax.set_xlim(-.23, 3.23)
    ax.set_ylim(.991, max(scores) + .013)
    ax.set_xticks([0, 1, 3])
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f×"))
    ax.set_xlabel("Allowed requests per program and cap")
    ax.set_ylabel("Geometric mean speedup vs stock")
    ax.grid(axis="y")
    ax.text(.98, .055, f"{best_matches}/{scenarios} best feasible at allowance 3",
            transform=ax.transAxes, ha="right", fontsize=8.5, color=MUTED)

    requests.set_title("B   Requests actually spent", loc="left", pad=12)
    for i, (policy, (name, color)) in enumerate(POLICIES.items()):
        heights = [request_counts[allowance][i] for allowance in (1, 3)]
        bars = requests.bar([j + (i - 1) * .23 for j in range(2)], heights,
                            width=.19, color=color, label=name)
        requests.bar_label(bars, padding=3, fontsize=9)
    requests.set_xticks([0, 1], [1, 3])
    requests.set_xlabel("Allowed requests per program and cap")
    requests.set_ylabel(f"Total across {scenarios} trials")
    requests.set_ylim(0, 100)
    requests.set_yticks([0, 20, 40, 60, 80, 100])
    requests.grid(axis="y")
    handles, labels = requests.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(.55, .093),
               ncol=3, frameon=False, columnspacing=1.2, handletextpad=.5, fontsize=9)
    fig.text(.04, .038,
             "At zero requests every trial uses stock. At higher allowances stock stays available at 1.0×.",
             color=MUTED, fontsize=9)
    save(fig, output, "build-allowance")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    carry_outcomes(args.output)
    build_allowance(args.output)


if __name__ == "__main__":
    main()
