"""Prepare and run the frozen QR encoder replication in a disposable checkout.

Requires the pinned Embench sources and PACE native tools on PATH. Each physical
build uses the stock core, simulator, sources and finder products in --work.
"""

import argparse
import fcntl
import hashlib
import json
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import replay_cycle_selection as study
from replay_hardware_shortlist import CONFIG, ROOT, rows

from hw.isaforge.rtl import generate_rtl, verify_rtl
from hw.scripts.baseline import countLuts, readFmax

SPEC = ROOT / "results/pace-hardware-selection/pilot-spec.json"
P = "qrduino"
BASE = "generated/hw/pace-stock.csv"
ENGINE = "generated/hw/engine"
MAKE = [
    "make",
    "-j1",
    "HW_SIM_JOBS=1",
    "RISCV_PREFIX=riscv-none-elf-",
    "CANDIDATE_MAX_SIZE=4",
    "SHELL=/bin/bash",
    ".SHELLFLAGS=-o pipefail -c",
    f"HW_BASELINE={BASE}",
]


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text())


def freeze_json(path, value):
    if path.exists():
        if load(path) != value:
            raise ValueError(f"Frozen input differs at {path}")
    else:
        with path.open("x") as stream:
            json.dump(value, stream, indent=1, allow_nan=False)
            stream.write("\n")


def archived(spec, name):
    source = f"{spec['input_git_revision']}:{name}"
    return subprocess.check_output(["git", "show", source], cwd=ROOT)


def raw_clocks(folder):
    return {str(i): readFmax(folder / f"seed{i}/report.json")[0] for i in range(1, 11)}


def run_smoke(work, out):
    if (out / "smoke.json").exists():
        raise FileExistsError("Smoke receipt already exists. Use a fresh output directory for a new run.")
    spec = load(SPEC)["smoke"]
    folder = work / "generated/pace-smoke"
    folder.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    formula = spec["formula"]
    path = folder / "candidate.v"
    path.write_text(generate_rtl(formula))
    if sha(path) != spec["isolated_rtl_sha256"]:
        raise ValueError("Isolated RTL hash differs from the frozen smoke")
    semantic = verify_rtl(formula, folder)
    subprocess.run(
        [
            "yosys",
            "-Q",
            "-q",
            "-l",
            "smoke-yosys.log",
            "-p",
            "read_verilog candidate.v; synth_ice40 -top candidate; write_json candidate.json",
        ],
        cwd=folder,
        check=True,
        timeout=180,
    )
    observed = countLuts(folder / "candidate.json")
    expected = spec["isolated_expected_SB_LUT4"]
    freeze_json(
        out / "smoke.json",
        {
            "formula": formula,
            "expected": expected,
            "observed": observed,
            "semantic": semantic,
            "elapsed_seconds": time.monotonic() - started,
        },
    )
    if not semantic["verified"] or observed != expected:
        raise ValueError("Semantic or isolated LUT parity failed")


def prepare(work, out):
    if (out / "requests.json").exists():
        raise FileExistsError(
            "This pilot already has frozen requests. Use measure or a fresh output directory."
        )
    spec = load(SPEC)
    if not (out / "smoke.json").is_file():
        raise ValueError("The archived semantic and isolated-area smoke must run first")
    smoke = load(out / "smoke.json")
    if (
        smoke["formula"] != spec["smoke"]["formula"]
        or not smoke["semantic"]["verified"]
        or smoke["observed"] != spec["smoke"]["isolated_expected_SB_LUT4"]
    ):
        raise ValueError("Smoke parity failed")

    def run(cmd):
        subprocess.run(["timeout", "-k", "10", "1800", *cmd], cwd=work, check=True)

    archive_bench = json.loads(archived(spec, "results/2026-10-13-prospective/final/benchmarks.json"))
    qr = next(r for r in archive_bench["benchmarks"] if r["benchmark"] == P)
    expected_sources = dict(archive_bench["support_source_sha256"], **qr["sources"])
    expected_sources.update(
        {k: v for k, v in archive_bench["benchmark_header_sha256"].items() if "/qrduino/" in k}
    )
    assert all(sha(work / k) == v for k, v in expected_sources.items())
    assert sha(work / spec["baseline_and_candidates"]["pcf"]) == spec["baseline_and_candidates"]["pcf_sha256"]
    assert (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=work / "benchmarks/embench", text=True
        ).strip()
        == spec["embench_revision"]
    )
    run(
        [
            *MAKE,
            "PROGRAMS=crc32 qrduino",
            "hw-route",
            "hw-sim",
            "generated/programs/crc32.bin",
            "generated/programs/qrduino.bin",
            "generated/hw/programs/crc32.bin",
            "generated/hw/programs/qrduino.bin",
        ]
    )
    for program in ("crc32", P):
        run(["spike", *spec["baseline_and_candidates"]["spike_flags"], f"generated/programs/{program}.elf"])
        run([*MAKE, f"generated/traces/{program}.jsonl"])
    # Preserve all other baseline inputs as the stock receipt is produced in scratch.
    run(
        [
            sys.executable,
            "hw/scripts/baseline.py",
            "--programs",
            "crc32",
            P,
            "--seeds",
            *map(str, range(1, 11)),
            "--out",
            BASE,
        ]
    )
    stock = {r["benchmark"]: r for r in rows(work / BASE)}
    orig = next(r for r in rows(ROOT / "hw/results/baseline.csv") if r["benchmark"] == "crc32")
    assert all(stock["crc32"][k] == orig[k] for k in ("cycles", "instret", "luts", "match"))
    assert all(load(work / f"generated/hw/runs/{p}.json")["exit_word"] == 1 for p in stock)
    assert int(stock[P]["spike_instret"]) == spec["historical_spike_instret_delta"]
    run([*MAKE, "PROGRAMS=qrduino", f"{ENGINE}/asm/qrduino/done", f"{ENGINE}/finder/qrduino.json"])
    fresh = load(work / "generated/candidates/qrduino.json")
    frozen = archived(spec, spec["candidate_path"])
    assert hashlib.sha256(frozen).hexdigest() == spec["candidate_file_sha256"]
    assert fresh == json.loads(frozen)
    assert (
        hashlib.sha256((json.dumps(fresh, indent=2) + "\n").encode()).hexdigest()
        == spec["candidate_file_sha256"]
    )
    placement = out / "placement.csv"
    run(
        [
            sys.executable,
            "hw/engine/placeability.py",
            "--prefix",
            "riscv-none-elf-",
            "--cflags",
            " ".join(spec["baseline_and_candidates"]["flags"] + ["-I benchmarks/embench/support"]),
            "--ldflags",
            "-nostartfiles -T src/spike-setup/memory-layout.ld",
            "--programs",
            P,
            "--out",
            str(placement),
        ]
    )
    original = work / "generated/qr-original.json"
    original.write_bytes(archived(spec, spec["prediction_path"]))
    assert sha(original) == spec["prediction_file_sha256"]
    resource = work / "generated/qr-resource.json"
    resource.write_bytes(archived(spec, spec["prediction_path"].replace("v1.json", "resource.json")))
    order = work / "generated/qr-order.json"
    run(
        [
            sys.executable,
            str(ROOT / "scripts/replay_cycle_selection.py"),
            "rank",
            "--placement",
            str(placement),
            "--program",
            P,
            "--cap",
            "250",
            "--builds",
            "3",
            "--original-points",
            str(original),
            "--resource-points",
            str(resource),
            "--output",
            str(order),
        ]
    )
    rank = load(order)
    clocks = raw_clocks(work / "generated/hw/route")
    stock_trace = load(work / "generated/traces/qrduino.summary.json")
    assert stock_trace["validated"] and all(
        stock_trace[k] == qr[k]
        for k in ("trace_instructions", "instret_start", "instret_stop", "unknown_instructions")
    )
    receipt = {
        "config": CONFIG,
        "stock": stock,
        "stock_clock_mhz": clocks,
        "stock_median_mhz": statistics.median(clocks.values()),
        "archive_crc32_clock_mhz": float(orig["fmax_mhz"]),
        "qr_trace": stock_trace,
        "qr_frozen_elf_sha256": qr["elf_sha256"],
        "qr_actual_elf_sha256": sha(work / "generated/programs/qrduino.elf"),
        "qr_local_uncompressed_trace_sha256": sha(work / "generated/traces/qrduino.jsonl"),
        "crc32_local_uncompressed_trace_sha256": sha(work / "generated/traces/crc32.jsonl"),
        "qr_frozen_compressed_trace_sha256": qr["trace_sha256"],
        "historical_format": "gzip JSONL with timestamp header",
        "verified_candidate_file_sha256": spec["candidate_file_sha256"],
        "frozen_candidates": len(fresh),
        "stock_flat_images": {p: sha(work / f"generated/hw/programs/{p}.bin") for p in stock},
        "compared_source_hashes": expected_sources,
    }
    study.write_json(out / "stock.json", receipt)
    freeze_json(
        out / "requests.json",
        dict(
            **rank,
            placement_sha256=sha(placement),
            pilot_spec_sha256=sha(SPEC),
            scope="Physical union of frequency and area_merit. Additional policies are shadow only.",
        ),
    )
    return rank


def build_one(work, out, candidate):
    formula = candidate["formula"]
    core = study.singleton_id(formula)
    receipt = out / f"{core}.json"
    request = work / f"generated/{core}.request.json"
    if receipt.exists():
        previous = load(receipt)
        if (
            previous["build"] != core
            or previous["formula"] != formula
            or previous["request_sha256"] != sha(out / "requests.json")
        ):
            raise ValueError(f"Existing build does not match frozen request: {receipt}")
        # An interrupted attempt remains charged, even without a terminal report.
        return previous
    request.write_text(json.dumps([{"formula": formula, "size": candidate["size"], "benchmark": P}]))
    path = f"{ENGINE}/{core}"
    # Claim one opportunity before launching. A restarted driver must retain failures.
    claim = {
        "build": core,
        "formula": formula,
        "candidate_id": candidate["candidate_id"],
        "request_sha256": sha(out / "requests.json"),
        "config": CONFIG,
        "started_utc": datetime.now(UTC).isoformat(),
        "status": "interrupted",
        "worker_wall_seconds": None,
        "cpu_seconds": None,
    }
    freeze_json(receipt, claim)
    log = work / f"generated/{core}.log"
    cpu = work / f"generated/{core}.cpu"
    started = time.monotonic()
    cmd = [
        "make",
        "-j1",
        "-o",
        BASE,
        "HW_SIM_JOBS=1",
        "CANDIDATE_MAX_SIZE=4",
        f"HW_BASELINE={BASE}",
        "RISCV_PREFIX=riscv-none-elf-",
        "PROGRAMS=qrduino",
        f"CANDIDATES={request}",
        f"EN_B={path}",
        "ALLOW_MUL=1",
    ]
    with log.open("wb") as stream:
        codes = []
        for target in ("manifest.json", "results.json"):
            left = max(1, 1800 - int(time.monotonic() - started))
            # GNU time accounts for the complete make process tree.
            proc = subprocess.run(
                [
                    "/usr/bin/time",
                    "-a",
                    "-o",
                    str(cpu),
                    "-f",
                    "%U %S",
                    "timeout",
                    "-k",
                    "10",
                    str(left),
                    *cmd,
                    f"{path}/{target}",
                ],
                cwd=work,
                check=False,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
            codes.append(proc.returncode)
            if proc.returncode:
                break
    worker_cpu = [
        list(map(float, line.split()))
        for line in cpu.read_text().splitlines()
        if len(line.split()) == 2 and line[0].isdigit()
    ]
    result = dict(
        claim,
        ended_utc=datetime.now(UTC).isoformat(),
        worker_wall_seconds=time.monotonic() - started,
        cpu_seconds=sum(sum(pair) for pair in worker_cpu),
        exit_codes=codes,
        log_sha256=sha(log),
        status="failed",
    )
    if codes[-1]:
        result["failure_log_tail"] = log.read_text(errors="replace")[-6000:]
        result["completed_route_seeds"] = sorted(
            f.parent.name for f in (work / path / "route").glob("seed*/report.json")
        )
    else:
        report = load(work / path / "results.json")
        assert report["id"] == core and not report["problems"]
        result.update(
            status="verified",
            luts=report["luts"],
            row=report["rows"][0],
            fmax_mhz=raw_clocks(work / path / "route"),
            verified=report["programs"][P]["verified"],
            stock_unchanged=report["programs"][P]["stock_unchanged"],
            instret_saved=report["programs"][P]["instret_saved"],
            micro=report["microtest"],
            receipt_sha256=sha(work / path / "results.json"),
        )
    pending = receipt.with_suffix(".tmp")
    study.write_json(pending, result)
    pending.replace(receipt)
    return result


def measure(work, out):
    if (out / "pilot.json").exists():
        return
    requests = load(out / "requests.json")
    assert requests["placement_sha256"] == sha(out / "placement.csv") and requests[
        "pilot_spec_sha256"
    ] == sha(SPEC)
    orders = requests["policies"]
    picks = {c["candidate_id"]: c for method in ("frequency", "area_merit") for c in orders[method]}
    assert len(picks) <= 6 and all(len(order) <= 3 for order in orders.values())
    stock = load(out / "stock.json")
    local_stock = {r["benchmark"]: r for r in rows(work / BASE)}
    if local_stock != stock["stock"] or raw_clocks(work / "generated/hw/route") != stock["stock_clock_mhz"]:
        raise ValueError("Scratch baseline differs from the prepared stock receipt")
    if sha(work / f"generated/hw/programs/{P}.bin") != stock["stock_flat_images"][P]:
        raise ValueError("Scratch stock image differs from the prepared image")
    start = time.monotonic()
    resumed = any((out / f"{study.singleton_id(c['formula'])}.json").exists() for c in picks.values())
    with ThreadPoolExecutor(max_workers=2) as workers:
        runs = list(workers.map(lambda c: build_one(work, out, c), picks.values()))
    total = time.monotonic() - start
    observed = {r["candidate_id"]: r for r in runs}
    decisions = {}
    for method, order in orders.items():
        best = 1.0
        record = []
        for c in order:
            r = observed.get(c["candidate_id"])
            entry = {"formula": c["formula"], "status": r["status"] if r else "unmeasured"}
            if r and r["status"] == "verified":
                row = r["row"]
                clock = statistics.median(r["fmax_mhz"].values())
                # Match the archive writer's four-decimal score and stock CSV clock precision.
                speed = row["speedup"]
                expected = (
                    row["baseline_cycles"]
                    / row["candidate_cycles"]
                    * min(1, clock / float(stock["stock"][P]["fmax_mhz"]))
                )
                assert round(expected, 4) == speed
                delta = r["luts"]["delta"]
                entry.update(
                    lut_delta=delta,
                    cycles=row["candidate_cycles"],
                    routed_mhz=clock,
                    speedup=speed,
                    feasible=delta <= requests["cap"],
                )
                if delta <= requests["cap"]:
                    best = max(best, speed)
            entry["best_verified_so_far"] = best
            record.append(entry)
        decisions[method] = {
            "attempts": record,
            "covered": sum(r["status"] != "unmeasured" for r in record),
            "fully_observed": all(r["status"] != "unmeasured" for r in record),
            "best_verified": best,
        }
    study.write_json(
        out / "pilot.json",
        {
            "configuration": CONFIG,
            "cap": requests["cap"],
            "program": P,
            "physical_builds": len(picks),
            "max_native_workers": 2,
            "queue_seconds": 0,
            "makespan_seconds": None if resumed else total,
            "worker_wall_seconds": sum(r["worker_wall_seconds"] for r in runs)
            if all(r["worker_wall_seconds"] is not None for r in runs)
            else None,
            "worker_cpu_seconds": sum(r["cpu_seconds"] for r in runs)
            if all(r["cpu_seconds"] is not None for r in runs)
            else None,
            "policies": decisions,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("smoke", "prepare", "measure"))
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    work, out = args.work.resolve(), args.output.resolve()
    if work == ROOT or not (work / "hw/engine/engine.mk").is_file():
        parser.error("Use a separate, staged hardware checkout in scratch")
    out.mkdir(exist_ok=True, parents=True)
    if args.mode == "smoke":
        run_smoke(work, out)
    elif args.mode == "prepare":
        prepare(work, out)
    else:
        with (work / "generated/qrduino-pilot.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            measure(work, out)
