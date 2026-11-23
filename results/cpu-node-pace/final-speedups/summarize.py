"""Summarize the committed PACE speedup receipts without rerunning measurements."""

import argparse
import csv
from dataclasses import asdict, dataclass, replace
import json
from math import isclose
from pathlib import Path
from statistics import geometric_mean, mean, median


HERE = Path(__file__).resolve().parent
PACE = HERE.parent


@dataclass(frozen=True)
class Measurement:
    program: str
    baseline: str
    selected: str
    cap_lut4: int
    delta_lut4: int
    stock_cycles: int
    selected_cycles: int
    stock_mhz: float
    selected_mhz: float
    source: str

    @property
    def score(self):
        return (self.stock_cycles / self.selected_cycles
                * min(1.0, self.selected_mhz / self.stock_mhz))

    def row(self):
        return {
            **asdict(self),
            "stock_ms_at_median_mhz": self.stock_cycles / (1000 * self.stock_mhz),
            "selected_ms_at_median_mhz": self.selected_cycles / (1000 * self.selected_mhz),
            "cycle_speedup": self.stock_cycles / self.selected_cycles,
            "timing_adjusted_speedup": self.score,
        }


def read(path):
    return json.loads((PACE / path).read_text(encoding="utf-8"))


def fastest(rows):
    return max(
        (row for row in rows if row.delta_lut4 <= row.cap_lut4),
        key=lambda row: (row.score, -row.delta_lut4),
    )


def shared_core():
    source = "hard-carry/policy-outcomes.json"
    policy = read(source)
    protocol = read("hard-carry/protocol.json")
    names = {
        "matmult-four-column-typed": ("Matmult-int", "Four-column typed stock"),
        "edn-fir-unrolled": ("EDN", "FIR-unrolled stock"),
        "h264": ("H.264", "Unmodified decoder, complete invocation"),
    }
    assert set(protocol["primary_workloads"]) == set(names) - {"h264"}
    results = []
    for key, (program, baseline) in names.items():
        workload = policy["workloads"][key]
        stock_cycles = workload["workload"]["stock_cycles"]
        clocks = {row["core"]: row for row in workload["ranking"]}
        options = [
            Measurement(program, baseline, core, policy["cap_integrated_lut4"],
                        row["integrated_lut4_delta"], stock_cycles,
                        stock_cycles if core == "stock" else
                        workload["verified_outcomes"][core]["window_cycles"],
                        clocks["stock"]["median_mhz"], row["median_mhz"], source)
            for core, row in clocks.items()
        ]
        winner = fastest(options)
        assert winner.selected == workload["verified_selection"]
        assert isclose(winner.score, workload["verified_best_speedup"], rel_tol=1e-12)
        results.append(winner.row())
    return results


def portfolio_transfers():
    protocol = read("optimized-transfer/protocol.json")
    source = "optimized-transfer/crc32.json"
    crc = read(source)["cores"]
    stock, cycle_first = crc["stock"], crc["cycle_first"]
    crc_row = Measurement(
        "CRC32", "Optimized CRC32 stock", "Constant multiplier",
        protocol["caps"]["crc32"], cycle_first["lut_delta"],
        stock["optimized_run"]["window_cycles"],
        cycle_first["optimized_run"]["window_cycles"],
        stock["stock_mhz_convention"], cycle_first["archive_median_mhz"], source,
    )
    assert crc_row.score > crc["frequency"]["score"]["archive_clock_vs_optimized_stock"]
    assert round(crc_row.score, 4) == (
        cycle_first["score"]["archive_rounded_stock_convention_vs_optimized_stock"]
    )
    original_crc = replace(
        crc_row, baseline="Original unoptimized CRC32 stock",
        stock_cycles=stock["original_control"]["window_cycles"],
        stock_mhz=stock["archive_median_mhz"],
    )
    assert isclose(original_crc.score,
                   cycle_first["score"]["archive_clock_vs_original_stock"], rel_tol=1e-12)

    source = "optimized-transfer/aha-mont64.json"
    aha = read(source)
    archive = aha["archive"]
    aha_row = Measurement(
        "AHA-Mont64", "Optimized AHA-Mont64 stock", "Shift-add with early capture",
        protocol["caps"]["aha-mont64"], archive["luts"]["delta"],
        aha["runs"]["optimized_stock"]["window_cycles"],
        aha["runs"]["optimized_early_capture"]["window_cycles"],
        archive["stock_median_mhz"], archive["engine_fmax_mhz"]["median"], source,
    )
    assert isclose(aha_row.score, aha["archival_clock_transfer"]["same_core"]
                   ["optimized_early_capture"]["archived_clock_score_vs_optimized_stock"],
                   rel_tol=1e-12)

    source = "measurement/validation.json"
    sha = read(source)
    stock, sum1 = sha["stock"], sha["cores"]["sum1"]
    sha_row = Measurement(
        "Nettle-SHA256", "Matched benchmark stock", "Full Sum1",
        read("protocol.json")["integrated_lut4_cap"], sum1["lut_delta"],
        stock["cycles"], sum1["cycles"], stock["median_mhz"], sum1["median_mhz"], source,
    )
    assert isclose(sha_row.score, sum1["timing_adjusted_speedup"], rel_tol=1e-12)

    source = "build-acquisition/qr-simulator-replay.json"
    qr = read(source)
    qr_row = Measurement(
        "QRduino", "Optimized table-based stock", "Bit extraction",
        read("build-acquisition/qr-simulator-protocol.json")["nominal_integrated_lut4_cap"],
        qr["reused_integrated_lut4_delta"],
        qr["simulations"]["table_stock"]["observed"]["window_cycles"],
        qr["simulations"]["table_fused"]["observed"]["window_cycles"],
        qr["reused_routes"]["stock"]["median_mhz"],
        qr["reused_routes"]["candidate"]["median_mhz"], source,
    )
    assert isclose(qr_row.score, qr["scores"]["archived_clock_adjusted_speedup_vs_table_stock"],
                   rel_tol=1e-12)
    rows = [crc_row, aha_row, sha_row, qr_row]
    assert all(row.delta_lut4 <= row.cap_lut4 and row.score >= 1 for row in rows)
    return [row.row() for row in rows], original_crc.row()


def replay_rows():
    source = "build-acquisition/decisions.json"
    rows = []
    for program, record in read(source)["programs"].items():
        row, = [row for row in record["decisions"]
                if row["cap"] == 250 and row["allowance"] == 3]
        fixed = row["point"]
        assert row["oracle"] == fixed["incumbent"] == (
            row["point_with_bound"]["incumbent"]
        ) == row["empirical_gain"]["incumbent"]
        rows.append({
            "program": program,
            "baseline": "Original archive stock",
            "selected": fixed["winner"] or "stock",
            "cap_lut4": row["cap"],
            "request_allowance": row["allowance"],
            "source": source,
            "timing_adjusted_speedup": fixed["incumbent"],
        })
    return rows


def summarize(rows):
    assert len({row["program"] for row in rows}) == len(rows)
    scores = [row["timing_adjusted_speedup"] for row in rows]
    return {
        "programs": len(rows),
        "maximum": max(scores),
        "arithmetic_mean": mean(scores),
        "geometric_mean": geometric_mean(scores),
        "median": median(scores),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    args = parser.parse_args()
    results = shared_core()
    transfers, original_crc = portfolio_transfers()
    matmult, edn, h264 = results
    crc, aha, sha, qr = transfers
    portfolio = [crc, matmult, edn, aha, sha, qr]
    summaries = {
        "shared_core_two_primary": summarize(results[:2]),
        "shared_core_three_distinct": summarize(results),
        "mixed_cap_portfolio_six": summarize(portfolio),
        "mixed_cap_portfolio_seven": summarize(portfolio + [h264]),
        "archive_250_lut4_three_requests": summarize(replay_rows()),
    }
    comparisons = {"crc32_over_original_stock": original_crc}
    report = {"cohorts": summaries, "separate_comparisons": comparisons}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                              encoding="utf-8")

    csv_rows = [
        {"cohort": name, **row}
        for name, cohort in summaries.items() for row in cohort["rows"]
    ] + [{"cohort": name, **row} for name, row in comparisons.items()]
    fields = list(dict.fromkeys(key for row in csv_rows for key in row))
    with (args.output / "programs.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(csv_rows)


if __name__ == "__main__":
    main()
