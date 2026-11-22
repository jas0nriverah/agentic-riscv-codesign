"""Time fixed serial and parallel batches of retained firmware simulators."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
import tempfile
from threading import Barrier
import time

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "results/cpu-node-pace/optimized-transfer/throughput-protocol.json"
MARKERS = ("tohost", "instret_start", "instret_stop")
OUTCOME = ("error", "exit_word", "total_cycles", "window_cycles", "instret")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def frozen(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path.relative_to(ROOT)}"],
                                   cwd=ROOT, timeout=15)


def archived_job(program, role, pin, raw, scratch, firmware_dir):
    if program == "crc32":
        core = raw["cores"][role]
        executable = core["retained_build"]["Vcore_top"]
        require_hash = core["simulator_sha256"]
        firmware = raw["optimized_firmware"][role]
        image = {"path": firmware_dir / (firmware["firmware_sha256"] + ".bin"),
                 "sha256": firmware["firmware_sha256"]}
        marks = firmware["symbols"]
        expected = core["optimized_run"]
    else:
        core = raw["runs"][role]
        retained = raw["retained_artifacts"]
        prefix = ROOT / retained["directory"]
        cached = retained["simulators"][core["simulator"]]["executable"]
        executable = {**cached, "path": prefix / cached["path"]}
        require_hash = raw["simulators"][core["simulator"]]["binary_sha256"]
        cached = retained["firmware"][role]
        image = {**cached, "path": prefix / cached["path"]}
        firmware = raw["firmware"][role]
        check(image["sha256"] == firmware["flat_sha256"], "AHA firmware pins disagree")
        marks = firmware["markers"]
        expected = {key: core[key] for key in OUTCOME}
    check(executable["sha256"] == require_hash, "Executable pins disagree")
    check(set(expected) == set(OUTCOME) and expected["error"] is None and expected["exit_word"] == 1,
          "The original run must have passed")
    check(set(marks) == set(MARKERS) and len(set(marks.values())) == 3, "Invalid marker addresses")
    job = f"{program}-{role}"
    assets = {}
    for key, pinning in (("executable", executable), ("image", image)):
        original = ROOT / pinning["path"]
        local = scratch / f"{job}.{key}"
        shutil.copy2(original, local)
        size = local.stat().st_size
        check(digest(local) == pinning["sha256"] and size == pinning.get("bytes", size),
              f"Retained artifact differs from raw receipt: {job}/{key}")
        assets[key] = {"local": local.name, "from": str(original.relative_to(ROOT)),
                       "bytes": size, "sha256": pinning["sha256"]}
    check(os.access(scratch / assets["executable"]["local"], os.X_OK), "Cached executable is not runnable")
    return {"id": job, **assets, "marker_args": [hex(marks[key]) for key in MARKERS],
            "max_cycles": pin["max_cycles"], "expected": expected}


def cpu_times(user, system):
    return {"user_s": user, "system_s": system, "worker_cpu_s": user + system}


def simulate(job, cpu, scratch, taskset, child_limit, deadline, epoch):
    argv = [taskset, "-c", str(cpu), str(scratch / job["executable"]["local"]),
            str(scratch / job["image"]["local"]), *job["marker_args"], str(job["max_cycles"])]
    with tempfile.TemporaryFile(dir=scratch) as stdout, tempfile.TemporaryFile(dir=scratch) as stderr:
        start = time.monotonic()
        timeout_at = min(deadline, start + child_limit)
        check(timeout_at > start, "Batch wall envelope exhausted")
        proc = subprocess.Popen(argv, cwd=scratch, stdout=stdout, stderr=stderr)
        timed_out = False
        try:
            while True:
                ended, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if ended:
                    break
                wait = timeout_at - time.monotonic()
                if wait <= 0:
                    timed_out = True
                    try:
                        os.kill(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    _, status, usage = os.wait4(proc.pid, 0)
                    break
                time.sleep(min(0.01, wait))
            proc.returncode = os.waitstatus_to_exitcode(status)
        finally:
            if proc.returncode is None:
                proc.kill()
                proc.wait()
        finish = time.monotonic()
        stdout.seek(0)
        stderr.seek(0)
        stdout_bytes = stdout.read()
        stderr_bytes = stderr.read()
    try:
        observed = json.loads(stdout_bytes)
    except ValueError:
        observed = stdout_bytes.decode(errors="replace")
    return {"id": job["id"], "cpu": cpu, "start_offset_s": start - epoch, "wall_s": finish - start,
            **cpu_times(usage.ru_utime, usage.ru_stime), "returncode": proc.returncode,
            "timed_out": timed_out, "stdout_outcome": observed, "stderr": stderr_bytes.decode(errors="replace"),
            "matches_raw": proc.returncode == 0 and not timed_out and not stderr_bytes and observed == job["expected"]}


def batch(mode, lanes, scratch, taskset, child_limit, deadline):
    gate = Barrier(len(lanes)) if mode == "parallel" else None

    def lane(cpu, jobs):
        if gate is not None:
            gate.wait(timeout=5)
        outcomes = []
        for job in jobs:
            outcome = simulate(job, cpu, scratch, taskset, child_limit, deadline, start)
            outcomes.append(outcome)
            if not outcome["matches_raw"]:
                break
        return outcomes

    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    if gate is None:
        results = [lane(cpu, jobs) for cpu, jobs in lanes]
    else:
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            futures = [pool.submit(lane, cpu, jobs) for cpu, jobs in lanes]
            results = [future.result() for future in futures]
    wall = time.monotonic() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    runs = [run for lane_runs in results for run in lane_runs]
    return {"mode": mode, "wall_s": wall, **cpu_times(after.ru_utime - before.ru_utime,
                                                     after.ru_stime - before.ru_stime),
            "runs": runs,
            "matches_raw": len(runs) == sum(len(jobs) for _, jobs in lanes)
            and all(run["matches_raw"] for run in runs)}


def throughput(batches):
    summary = {}
    for mode in ("serial", "parallel"):
        group = [entry for entry in batches if entry["mode"] == mode]
        wall = sum(entry["wall_s"] for entry in group)
        runs = sum(len(entry["runs"]) for entry in group)
        summary[mode] = {"runs": runs, "batch_wall_s": wall, "runs_per_wall_second": runs / wall,
                         **cpu_times(sum(entry["user_s"] for entry in group),
                                    sum(entry["system_s"] for entry in group))}
    summary["parallel_over_serial"] = (summary["parallel"]["runs_per_wall_second"]
                                       / summary["serial"]["runs_per_wall_second"])
    return summary


def run(args, data, save):
    start = time.monotonic()
    check(args.freeze is not None, "Supply the immutable protocol commit")
    for source in (PLAN, Path(__file__).resolve()):
        check(source.read_bytes() == frozen(args.freeze, source), f"Frozen file differs: {source.name}")
    plan = read(PLAN)
    deadline = start + plan["wall_limit_seconds"]
    cpus = {lane["cpu"] for lane in plan["lane_order"]}
    check(os.sched_getaffinity(0) == cpus, "Pin the controller to the two frozen worker CPUs")
    taskset = shutil.which("taskset")
    check(taskset is not None, "taskset is required")
    raws = {}
    for program, pin in plan["receipts"].items():
        receipt = ROOT / pin["path"]
        check(digest(receipt) == pin["sha256"], f"Raw receipt changed: {program}")
        raw = read(receipt)
        allocation = str(raw.get("allocation", raw.get("allocation_id")))
        check(allocation == data["allocation_id"] and raw["hostname"] == data["hostname"],
              f"Expected the original allocation and host: {program}")
        raws[program] = raw

    data.update(plan_sha256=digest(PLAN), runner_sha256=digest(Path(__file__)), inputs=plan["receipts"],
                max_workers=plan["max_workers"], new_jobs=0, simulator_compilations=0, fpga_mappings=0, fpga_routes=0)
    with tempfile.TemporaryDirectory(prefix="isaforge-matched-sim-", dir=plan["scratch_parent"]) as tmp:
        scratch = Path(tmp)
        lanes = []
        for entry in plan["lane_order"]:
            jobs = [archived_job(program, role, plan["receipts"][program], raws[program],
                                 scratch, Path(plan["crc32_firmware_directory"])) for program, role in entry["jobs"]]
            lanes.append((entry["cpu"], jobs))
        data["staged_lanes"] = [{"cpu": cpu, "jobs": jobs} for cpu, jobs in lanes]
        data["preflight_wall_s"] = time.monotonic() - start
        save()
        for mode in plan["batches"]:
            result = batch(mode, lanes, scratch, taskset, plan["child_wall_limit_seconds"], deadline)
            data["batches"].append(result)
            save()
            check(result["matches_raw"], "A measured batch did not reproduce its raw outcomes")
    data["throughput"] = throughput(data["batches"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    start = time.monotonic()
    data = {"status": "running", "freeze_commit": args.freeze, "hostname": os.uname().nodename,
            "allocation_id": os.environ.get("SLURM_JOB_ID"), "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "start_utc": datetime.now(timezone.utc).isoformat(), "batches": []}

    def save():
        tmp = args.output.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
        tmp.replace(args.output)

    try:
        save()
        run(args, data, save)
        data["status"] = "passed"
    except Exception as error:
        data.update(status="failed", failure=str(error))
        raise
    finally:
        data["total_wall_s"] = time.monotonic() - start
        save()


if __name__ == "__main__":
    main()
