"""Replay the three certified H264 sites using the already-routed shared serial core."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from h264_stock_qualification import ARCHIVE, ARCHIVE_SHA256, MEMBERS, extract_window, require

PROTOCOL = HERE / "h264-serial-protocol.json"
HOST = ROOT / "scripts/pace-research/h264_stock_observer.cpp"
HOST_SHA = "6b11b935603e76b78238b8cedd2db674f3e0249c9db1c1ddb0eb193ec4f07112"
HOOK = HERE / "h264_serial_observe.inc"
PARTS = ["core_sim.o", "verilated.o", "verilated_threads.o", "Vcore_top__ALL.a"]
LINK = ["-pthread", "-lpthread", "-latomic"]


def digest(data):
    return sha256(data).hexdigest()


def run(args, result, start):
    require(os.sched_getaffinity(0) == {4}, "Pin the assay to original allocation CPU4")
    physical_bytes = args.hardware_receipt.read_bytes()
    physical = json.loads(physical_bytes)
    require(physical["status"] in ("complete", "over_cap")
            and str(physical["allocation"]) == "7243955", "Physical receipt is unfinished or mismatched")
    require(physical["route_seeds"] == list(range(1, 11)), "Unexpected hardware seeds")
    for core in physical["cores"].values():
        require(set(core["seed_mhz"]) == {str(seed) for seed in physical["route_seeds"]},
                "Missing matched physical seed clock")
    result["hardware_receipt_sha256"] = digest(physical_bytes)
    observe(args, result, start, physical)


def observe(args, result, start, physical):
    """Replay the authenticated three-site firmware on matched retained Verilator models."""
    protocol = json.loads(PROTOCOL.read_bytes())
    result["development_protocol_sha256"] = digest(PROTOCOL.read_bytes())
    result["source_sha256"] = {path.name: digest(path.read_bytes())
                               for path in (Path(__file__), HOST, HOOK)}
    gcc = Path(shutil.which("g++")).resolve()
    require(digest(gcc.read_bytes()) == physical["tool_sha256"]["g++"], "Compiler differs from physical receipt")
    result["host_gxx_sha256"] = digest(gcc.read_bytes())
    archive = ARCHIVE.read_bytes()
    require(digest(archive) == ARCHIVE_SHA256, "Unexpected stock archive")
    with ZipFile(BytesIO(archive)) as zip_file:
        elf = zip_file.read(MEMBERS + "O2/h264_dec.elf")
        trace = zip_file.read(MEMBERS + "h264_dec.jsonl.gz")
        summary = json.loads(zip_file.read(MEMBERS + "h264_dec.jsonl.summary.json"))
        expected_output = zip_file.read(MEMBERS + "trace.stdout.log")
    stock, pcs, words = extract_window(elf, trace, summary)
    require(digest(elf) == protocol["input_elf_sha256"]
            and digest(struct.pack(f"<{len(pcs)}I", *pcs)) == protocol["ordered_invocation_pcs_sha256"],
            "Archived ELF or ordered PCs differ")
    require(stock.flat_base == 0x80000000 and stock.flat[8:12] == bytes.fromhex("73905230"),
            "Unexpected startup word")
    flat = stock.flat[:8] + bytes.fromhex("13000000") + stock.flat[12:]
    require(digest(flat) == protocol["stock_pico_flat_sha256"], "Unexpected stock Pico image")
    replacements = {site["pc"]: site for site in protocol["site_replacements"]}
    counts = Counter(pcs)
    require(len(replacements) == 3, "Unexpected proposed placement")
    patched = bytearray(flat)
    for pc, site in replacements.items():
        offset = pc - stock.flat_base
        require(counts[pc] == site["runs"] and words[pc] == site["stock_word"]
                and (words[pc] & ~0xfe00707f) | 0x0400000b == site["custom_word"],
                "Frozen replacement or timed count differs")
        struct.pack_into("<I", patched, offset, site["custom_word"])
    result["image_sha256"] = {"stock": digest(flat), "three_site": digest(patched)}
    expected = {
        "stock": b"".join(struct.pack("<II", pc, words[pc]) for pc in pcs),
        "three_site": b"".join(struct.pack("<II", pc, replacements[pc]["custom_word"]
                                          if pc in replacements else words[pc]) for pc in pcs),
    }
    result["inputs_sha256"] = {}
    result["runs"] = {}
    result["phases"] = {}
    with TemporaryDirectory(prefix="h264-serial-dev-") as scratch:
        work = Path(scratch)

        def command(name, argv):
            phase_start = monotonic()
            remaining = 84 - (phase_start - start)
            require(remaining > 0, "Development time budget exceeded")
            phase = {"argv": [str(part) for part in argv]}
            result["phases"][name] = phase
            proc = subprocess.run(phase["argv"], cwd=work, timeout=remaining, capture_output=True)
            phase.update(exit=proc.returncode, wall_seconds=monotonic() - phase_start)
            if proc.returncode:
                phase.update(stdout=proc.stdout.decode(errors="replace"),
                             stderr=proc.stderr.decode(errors="replace"))
                raise ValueError(f"{name} failed with exit {proc.returncode}")
            return proc

        original = HOST.read_bytes()
        edge = b"        const auto before = dut.rootp->core_top__DOT__cpu__DOT__count_instr;"
        require(digest(original) == HOST_SHA and original.count(edge) == 1, "Unexpected host observer source")
        source = work / "observer.cpp"
        source.write_bytes(original.replace(edge, HOOK.read_bytes() + edge))
        (work / "stock.bin").write_bytes(flat)
        (work / "three_site.bin").write_bytes(patched)

        for role in ("stock", "candidate"):
            model = args.models / f"observer-{role}"
            pins = physical["cores"][role]
            files = {name: digest((model / name).read_bytes())
                     for name in (*PARTS, "Vcore_top", "Vcore_top.h", "Vcore_top___024root.h")}
            result["inputs_sha256"][role] = files
            parts = [model / name for name in PARTS]
            original_exe = work / f"relinked-{role}"
            command(f"authenticate_{role}", [gcc, *parts, *LINK, "-o", original_exe])
            require(files["Vcore_top"] == pins["simulator_sha256"] == digest(original_exe.read_bytes()),
                    f"Relink does not match published {role} model")
            observer = work / f"observer-{role}"
            defines = ["-DSERIAL_MODEL"] if role == "candidate" else []
            command(f"link_{role}_observer", [gcc, "-std=c++17", "-O2", *defines, "-I", model, "-I",
                                             args.include, "-I", args.include / "vltstd", source,
                                             *parts[1:], *LINK, "-o", observer])
            files["observer_executable"] = digest(observer.read_bytes())

            for variant in (("stock", "three_site") if role == "candidate" else ("stock",)):
                run_id = f"{role}_{variant}"
                trace_path, output_path = work / f"{run_id}.pcw", work / f"{run_id}.stdout"
                proc = command(run_id, [observer, f"{variant}.bin", trace_path, output_path])
                observed, output = trace_path.read_bytes(), output_path.read_bytes()
                run_result = json.loads(proc.stdout)
                result["runs"][run_id] = run_result
                require(observed == expected[variant] and run_result["retired_instructions"] == len(pcs),
                        f"{run_id} invocation PCs or words differ")
                require(output == expected_output and run_result["exit_word"] == 1, f"{run_id} HTIF differs")
                hit_counts = Counter(int(line.split()[0]) for line in proc.stderr.splitlines())
                expected_hits = ({pc: site["runs"] for pc, site in replacements.items()}
                                 if variant == "three_site" else {})
                require(hit_counts == expected_hits and sum(hit_counts.values()) ==
                        (protocol["expected_custom_completions"] if variant == "three_site" else 0),
                        f"{run_id} custom result checks differ")
                run_result.update(pc_word_sha256=digest(observed), htif_stdout_sha256=digest(output),
                                  accepted_product_checks=sum(hit_counts.values()),
                                  accepted_product_checks_sha256=digest(proc.stderr),
                                  accepted_product_checks_by_pc={f"{pc:#010x}": n
                                                                 for pc, n in sorted(hit_counts.items())})

    stock_cycles = result["runs"]["stock_stock"]["window_cycles"]
    candidate_cycles = result["runs"]["candidate_three_site"]["window_cycles"]
    require(stock_cycles == result["runs"]["candidate_stock"]["window_cycles"] == 203300,
            "Stock firmware control does not match the qualified stock cycles")
    stock_clock, candidate_clock = (median(physical["cores"][role]["seed_mhz"].values())
                                    for role in ("stock", "candidate"))
    delta = physical["cores"]["candidate"]["lut_delta"]
    score = stock_cycles / candidate_cycles * min(1, candidate_clock / stock_clock)
    cap = protocol["primary_cap_delta_lut4"]
    result["score"] = {"stock_median_mhz": stock_clock, "candidate_median_mhz": candidate_clock,
                       "stock_median_clock_time_us": stock_cycles / stock_clock,
                       "candidate_median_clock_time_us": candidate_cycles / candidate_clock,
                       "candidate_delta_lut4": delta, "cap_delta_lut4": cap,
                       "cycles_saved": stock_cycles - candidate_cycles,
                       "clock_adjusted_speedup": score,
                       "winner": "candidate" if delta <= cap and score > 1 else "stock"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("models", "include", "hardware-receipt", "output"):
        parser.add_argument("--" + path, type=lambda value: Path(value).resolve(), required=True)
    args = parser.parse_args()
    start = monotonic()
    result = {"scope": "post-holdout development only", "host": os.uname().nodename,
              "slurm_job_id": os.environ.get("SLURM_JOB_ID"), "cpus": sorted(os.sched_getaffinity(0)),
              "status": "failed"}
    try:
        run(args, result, start)
        result["status"] = "complete"
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    result["wall_seconds"] = monotonic() - start
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    return int(result["status"] != "complete")


if __name__ == "__main__":
    sys.exit(main())
