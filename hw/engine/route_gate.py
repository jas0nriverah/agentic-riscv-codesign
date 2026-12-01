"""Request the next measurement for one PicoRV32 candidate under the ten-seed clamped-clock rule."""

import argparse
import csv
import json
import math
import os
import signal
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.isaforge.features import candidate_id, parse_formula
from hw.scripts.baseline import countLuts, readFmax

SEEDS = range(1, 11)
HALF_SCORE_UNIT = Fraction(1, 20_000)


def competitive_stage(stock_cycles, stock_mhz, incumbent, cap, cycles, lut_delta, clocks, rounded_mhz=False):
    """clocks contains only the opened prefix. incumbent is a feasible published four-decimal score."""
    if type(stock_cycles) is not int or stock_cycles <= 0 or Fraction(str(stock_mhz)) <= 0:
        raise ValueError("Invalid stock measurements")
    score = Fraction(str(incumbent))
    if score < 1 or (score * 10_000).denominator != 1 or cap < 0:
        raise ValueError("Expected the published incumbent or stock and a nonnegative LUT cap")
    if cycles is None:
        return "simulate"
    if type(cycles) is not int or cycles <= 0:
        raise ValueError("Invalid simulated cycles")
    ratio = Fraction(stock_cycles, cycles)
    guaranteed = max(1, score - HALF_SCORE_UNIT)
    if ratio <= guaranteed:
        return "stop_cycles"
    if lut_delta is None:
        return "map"
    if lut_delta > cap:
        return "stop_area"
    if len(clocks) > len(SEEDS):
        raise ValueError("Too many seed reports")
    upper_mhz = sorted(Fraction(str(v)) + (Fraction(1, 200) if rounded_mhz else 0) for v in clocks)
    if any(Fraction(str(v)) <= 0 for v in clocks):
        raise ValueError("Invalid seed frequency")
    if len(clocks) == len(SEEDS):
        return "verify"
    if len(clocks) >= 6:
        # With all missing clocks above the observations, median(10) is the
        # mean of the 5th and 6th smallest observed values.
        median_limit = (upper_mhz[4] + upper_mhz[5]) / 2
        if ratio * min(1, median_limit / Fraction(str(stock_mhz))) <= guaranteed:
            return "stop_clock"
    return "route"


def read(path):
    return json.loads(path.read_text())


def read_stock_baseline(path, program):
    """Load the verified benchmark row shared by staged measurement and selection."""
    with path.open(newline="") as stream:
        matches = [row for row in csv.DictReader(stream) if row.get("benchmark") == program]
    if len(matches) != 1:
        raise ValueError("Expected exactly one baseline row for this program")
    row = matches[0]
    try:
        cycles, mhz = int(row["cycles"]), float(row["fmax_mhz"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Stock baseline requires cycle and clock measurements") from error
    if row.get("match") != "True" or cycles <= 0 or not math.isfinite(mhz) or mhz <= 0:
        raise ValueError("Expected positive, verified stock cycle and clock measurements")
    return row


def feasible_score(report, baseline, program, cap):
    """Validate a completed, same-protocol incumbent against the selected stock baseline."""
    p = report["programs"][program]
    rows = [r for r in report["rows"] if r["benchmark"] == program]
    area = report["luts"]
    if (
        len(rows) != 1
        or report["problems"]
        or not (p["verified"] and p["stock_unchanged"])
        or not report["microtest"]["runs"]
        or not all(r["ok"] for r in report["microtest"]["runs"].values())
        or set(report["fmax_mhz"]["per_seed"]) != {str(s) for s in SEEDS}
        or len(report["slots"]) != 1
        or p["baseline_instret"] != int(baseline["instret"])
        or report["period_rule"]["rule"] != "T_fused = max(T_base, T_fused_measured)"
    ):
        raise ValueError("Incumbent needs a verified ten-seed singleton build for this program")
    row = rows[0]
    if (
        int(baseline["luts"]) != area["baseline"]
        or area["engine"] != row["luts"]
        or area["delta"] != row["luts"] - int(baseline["luts"])
        or area["delta"] > cap
        or p["baseline_cycles"] != row["baseline_cycles"]
        or row["baseline_cycles"] != int(baseline["cycles"])
        or p["cycles"] != row["candidate_cycles"]
        or row["baseline_period_ns"] != round(1000 / float(baseline["fmax_mhz"]), 4)
        or row["candidate_period_ns"] < row["baseline_period_ns"]
        or row["candidate_period_ns"] != report["period_rule"]["candidate_period_ns"]
        or row["formula"] != report["slots"][0]["formula"]
    ):
        raise ValueError("Incumbent does not match the program, baseline or cap")
    # Check consistency to the precision of the serialized periods and score.
    period_min = row["candidate_period_ns"] - 0.00005
    period_max = row["candidate_period_ns"] + 0.00005
    base_period = 1000 / float(baseline["fmax_mhz"])
    clocks = list(report["fmax_mhz"]["per_seed"].values())
    if any(not (0 < mhz < float("inf")) for mhz in clocks):
        raise ValueError("Invalid incumbent seed clocks")
    mhz = median(clocks)
    routed = report["period_rule"]["routed_period_ns"]
    if (
        not 1000 / (mhz + 0.005) - 0.00005 <= routed <= 1000 / (mhz - 0.005) + 0.00005
        or abs(max(base_period, routed) - row["candidate_period_ns"]) > 0.000051
    ):
        raise ValueError("Incumbent period does not reconcile with its ten seed clocks")
    gain = p["baseline_cycles"] / p["cycles"]
    if not (
        gain * base_period / period_max - 0.00005
        <= row["speedup"]
        <= gain * base_period / period_min + 0.00005
    ):
        raise ValueError("Incumbent score does not reconcile with cycles and clock")
    return max(1, row["speedup"])


def next_measurement(build, baseline, program, cap, incumbent, ensure=None):
    """Use the existing engine run directory. Return its next make target or a terminal reason."""
    if not program or Path(program).name != program:
        raise ValueError("Expected a program name")
    manifest = read(build / "manifest.json")
    if len(manifest["slots"]) != 1 or baseline["match"] != "True":
        raise ValueError("Expected a singleton build and verified stock measurements")
    cycles, area, clocks = None, None, []
    while True:
        step = competitive_stage(
            int(baseline["cycles"]), baseline["fmax_mhz"], incumbent, cap, cycles, area, clocks
        )
        if step == "simulate":
            for mode in ("stock", "fused"):
                path = build / "runs" / mode / (program + ".json")
                if ensure:
                    ensure(path)
                if not path.exists():
                    return {"action": step, "target": str(path)}
                run = read(path)
                if run["error"] or run["exit_word"] != 1 or run["window_cycles"] <= 0:
                    return {"action": "failed_simulation", "source": str(path)}
                if mode == "stock" and (
                    run["instret"] != int(baseline["instret"])
                    or run["window_cycles"] != int(baseline["cycles"])
                ):
                    raise ValueError("Stock control differs from the matched baseline")
            cycles = run["window_cycles"]
        elif step == "map":
            path = build / "synth/core_top.json"
            if ensure:
                ensure(path)
            if not path.exists():
                return {"action": step, "target": str(path)}
            area = countLuts(path) - int(baseline["luts"])
        elif step == "route":
            path = build / "route" / f"seed{len(clocks) + 1}" / "report.json"
            if ensure:
                ensure(path)
            if not path.exists():
                return {"action": step, "target": str(path)}
            clock, _ = readFmax(path)
            clocks.append(clock)
        else:
            result = {
                "action": step,
                "cycles": cycles,
                "lut_delta": area,
                "seed_reports_read": len(clocks),
                "seed_mhz": clocks,
            }
            if step == "verify":
                path = build / "results.json"
                result["target"] = str(path)
                if ensure:
                    ensure(path)
                    report = read(path)
                    if (
                        report["id"] != manifest["id"]
                        or report["priority"] != manifest["priority"]
                        or report.get("retained_input_root", False) is not manifest.get("retained_input_root", False)
                        or report["luts"]["delta"] != area
                        or report["programs"][program]["cycles"] != cycles
                        or any(
                            report["fmax_mhz"]["per_seed"][str(i)] != round(v, 2)
                            for i, v in enumerate(clocks, 1)
                        )
                    ):
                        raise ValueError("Final build receipt differs from the measured candidate")
                    result["best_verified"] = max(incumbent, feasible_score(report, baseline, program, cap))
                    result["speedup"] = next(
                        r["speedup"] for r in report["rows"] if r["benchmark"] == program
                    )
                    result["verified"] = True
                    result["action"] = "completed"
            return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--cap", required=True, type=int)
    parser.add_argument("--program", required=True)
    parser.add_argument(
        "--incumbent", type=Path, help="Verified engine results.json from this measurement protocol"
    )
    parser.add_argument(
        "--run-request", type=Path, help="Run existing make targets for this singleton request"
    )
    parser.add_argument("--timeout-seconds", type=int, help="Overall wall-time limit for native work")
    args = parser.parse_args()
    try:
        baseline = read_stock_baseline(args.baseline, args.program)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    manifest = read(args.build_dir / "manifest.json")
    retained_input_root = manifest.get("retained_input_root", False)
    if type(retained_input_root) is not bool:
        parser.error("Invalid firmware placement mode in the manifest")
    incumbent = 1
    if args.incumbent:
        previous = read(args.incumbent)
        if previous.get("retained_input_root", False) is not retained_input_root:
            parser.error("Incumbent and requested build use different firmware placement modes")
        incumbent = feasible_score(previous, baseline, args.program, args.cap)
    ensure = None
    if args.run_request:
        if not args.timeout_seconds or args.timeout_seconds < 1:
            parser.error("--run-request needs a positive --timeout-seconds")
        request = read(args.run_request)
        if (
            [parse_formula(r["formula"]).canonical() for r in request] != manifest["priority"]
            or len(request) != 1
            or manifest["id"] != args.build_dir.name
            or ("size" in request[0] and request[0]["size"] != manifest["slots"][0]["size"])
        ):
            parser.error("Candidate request and prepared build identity differ")
        root = Path("generated/hw/engine")
        if retained_input_root:
            root /= "retained-input-root"
        if args.build_dir != root / manifest["id"]:
            parser.error("Run from the prepared checkout with its relative generated/hw/engine build path")
        deadline = time.monotonic() + args.timeout_seconds

        def ensure(path):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Staged build exceeded its wall-time limit")
            command = [
                "make",
                "-j1",
                *(["-W", "hw/engine/report.py"] if path.name == "results.json" else []),
                "-o",
                str(args.baseline),
                "HW_SIM_JOBS=1",
                "CANDIDATE_MAX_SIZE=4",
                "SHELL=/bin/bash",
                ".SHELLFLAGS=-o pipefail -c",
                "HW_SEEDS=1 2 3 4 5 6 7 8 9 10",
                f"HW_BASELINE={args.baseline}",
                f"PROGRAMS={args.program}",
                f"CANDIDATES={args.run_request}",
                f"RETAINED_INPUT_ROOT={int(retained_input_root)}",
                f"EN_B={args.build_dir}",
                str(path),
            ]
            # Keep make and its synthesis/routing children under one deadline.
            with subprocess.Popen(command, stdout=sys.stderr, start_new_session=True) as process:
                try:
                    status = process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    raise subprocess.CalledProcessError(124, command) from None
                except KeyboardInterrupt:
                    os.killpg(process.pid, signal.SIGKILL)
                    raise
                if status:
                    raise subprocess.CalledProcessError(status, command)
            if not path.is_file():
                raise RuntimeError(f"Make did not produce {path}")

    try:
        result = next_measurement(args.build_dir, baseline, args.program, args.cap, incumbent, ensure)
    except subprocess.CalledProcessError as exc:
        result = {
            "action": "timeout" if exc.returncode == 124 else "native_error",
            "exit_code": exc.returncode,
            "target": exc.cmd[-1],
        }
    except TimeoutError as exc:
        result = {"action": "timeout", "reason": str(exc)}
    manifest = read(args.build_dir / "manifest.json")
    (formula,) = manifest["priority"]
    result.update(
        program=args.program,
        cap=args.cap,
        build=args.build_dir.name,
        incumbent=incumbent,
        candidate_id=candidate_id(args.program, formula),
        formula=formula,
        stock_cycles=int(baseline["cycles"]),
        stock_mhz=baseline["fmax_mhz"],
    )
    if manifest.get("retained_input_root"):
        result["retained_input_root"] = True
    print(json.dumps(result))
    if result["action"] in {"failed_simulation", "native_error", "timeout"}:
        sys.exit(1)
