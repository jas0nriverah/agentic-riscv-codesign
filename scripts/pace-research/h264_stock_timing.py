"""Measure exact archived h264_dec execution on a retained stock PicoRV32 model."""

import argparse
from hashlib import sha256
from io import BytesIO
import gzip
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

from h264_stock_qualification import ARCHIVE, ARCHIVE_SHA256, MEMBERS, ROOT, extract_window, read_elf, require

STOCK_EXE_SHA256 = "63e2b31c95fed910d4f195f78b13956c60ad6b90bcf8bf80857706bf780a7227"
STOCK_ELF_SHA256 = "c16021175fc760fbce2c803ad6fdfefdf42337f37220a9d2ef3d079bd9998587"
STOCK_PCS_SHA256 = "e84caca8e725a608f184f98097250c596f050c9162700546fa55a232bdb6ca6c"
EXPECTED_PC_COUNT = 21133
INPUT_PARTS = ["core_sim.o", "verilated.o", "verilated_threads.o", "Vcore_top__ALL.a"]
LINK_FLAGS = ["-pthread", "-lpthread", "-latomic"]
HOST_SOURCE = Path(__file__).with_name("h264_stock_observer.cpp")
FINISH_BEFORE = 280


def digest(data):
    return sha256(data).hexdigest()


def execute(sim, verilator_include):
    started = time.monotonic()
    require(os.sched_getaffinity(0) == {4}, "Pin replay to PACE CPU4")
    cxx = str(Path(shutil.which("g++")).resolve())

    phases = {}
    with TemporaryDirectory(prefix="isaforge-h264-stock-timing-") as scratch:
        work = Path(scratch)

        def command(name, argv):
            remaining = FINISH_BEFORE - (time.monotonic() - started)
            require(remaining > 0, "Assay wall budget exceeded")
            start = time.monotonic()
            payload = subprocess.check_output(argv, cwd=work, timeout=remaining)
            phases[name] = {"argv": argv, "wall_seconds": time.monotonic() - start}
            return payload

        archive = ARCHIVE.read_bytes()
        require(digest(archive) == ARCHIVE_SHA256, "Unexpected retained input ZIP")
        with ZipFile(BytesIO(archive)) as zipped:
            elf = zipped.read(MEMBERS + "O2/h264_dec.elf")
            trace = zipped.read(MEMBERS + "h264_dec.jsonl.gz")
            trace_summary = json.loads(zipped.read(MEMBERS + "h264_dec.jsonl.summary.json"))
            expected_output = zipped.read(MEMBERS + "trace.stdout.log")
        require(digest(elf) == STOCK_ELF_SHA256, "Unexpected retained O2 stock ELF")
        stock, roi, words = extract_window(elf, trace, trace_summary)
        expected_pcs = struct.pack(f"<{len(roi)}I", *roi)
        require(len(roi) == EXPECTED_PC_COUNT and digest(expected_pcs) == STOCK_PCS_SHA256,
                "Unexpected qualified O2 trace")
        archived_pcr = {int(row["pc"], 16): int(row["raw"], 16)
                        for row in map(json.loads, gzip.decompress(trace).splitlines())}
        require(all(words[pc] == archived_pcr[pc] for pc in roi), "Unverified archived instruction word")
        expected_trace = b"".join(struct.pack("<II", pc, words[pc]) for pc in roi)

        flat = stock.flat
        require(stock.flat_base == stock.entry == 0x80000000 and len(stock.text) == 0xBB0
                and flat[8:12] == bytes.fromhex("73905230"), "Unexpected PicoRV32 startup layout")
        adapted = flat[:8] + bytes.fromhex("13000000") + flat[12:]
        require(all(adapted[pc - stock.flat_base:pc - stock.flat_base + 4]
                    == flat[pc - stock.flat_base:pc - stock.flat_base + 4] for pc in roi),
                "Startup adaptation changed an executed computation word")
        (work / "image.bin").write_bytes(adapted)

        parts = [str(sim / name) for name in INPUT_PARTS]
        command("authenticate_retained_model", [cxx, *parts, *LINK_FLAGS, "-o", "original"])
        require(digest((work / "original").read_bytes()) == STOCK_EXE_SHA256
                == digest((sim / "Vcore_top").read_bytes()),
                "Unchanged model and runtime do not relink to published stock simulator hash")
        command("link_observer", [cxx, "-std=c++17", "-O2", "-I", str(sim), "-I", str(verilator_include),
                                  "-I", str(verilator_include / "vltstd"), str(HOST_SOURCE),
                                  *parts[1:], *LINK_FLAGS, "-o", "observer"])
        counters = json.loads(command("measure", ["./observer", "image.bin", "observed.pcw", "htif.stdout"]))
        observed = (work / "observed.pcw").read_bytes()
        output = (work / "htif.stdout").read_bytes()
        require(observed == expected_trace and counters["retired_instructions"] == EXPECTED_PC_COUNT,
                "Observed ordered invocation PCs or words differ from the archive")
        require(output == expected_output and counters["exit_word"] == 1
                and counters["htif_messages"] == 1, "Observed HTIF output or exit differs from archive")
        return {
            "schema": "isaforge.h264-stock-picorv32-timing.v1",
            "protocol_commit": "d516b93d",
            "benchmark": "TACLeBench bench/sequential/h264_dec",
            "status": "matched-stock-reference",
            "host": os.uname().nodename,
            "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
            "pace_cpu_affinity": sorted(os.sched_getaffinity(0)),
            "model": {
                "retained_path": str(sim),
                "configuration": "FUSED=0, FAST_MUL=0, ENABLE_MUL=1, ENABLE_DIV=1, zero-wait RAM",
                "original_relinked_simulator_sha256": STOCK_EXE_SHA256,
                "observer_executable_sha256": digest((work / "observer").read_bytes()),
                "observer_source_sha256": digest(HOST_SOURCE.read_bytes()),
                "runner_source_sha256": digest(Path(__file__).read_bytes()),
                "inputs_sha256": {name: digest((sim / name).read_bytes()) for name in INPUT_PARTS},
            },
            "firmware": {
                "archive_sha256": ARCHIVE_SHA256,
                "elf_sha256": STOCK_ELF_SHA256,
                "spike_flat_sha256": digest(flat),
                "pico_flat_sha256": digest(adapted),
                "startup_change": {"pc": "0x80000008", "before": "0x30529073", "after": "0x00000013"},
                "invocation_pc_sha256": digest(expected_pcs),
                "observed_ordered_pc_word_pairs_sha256": digest(observed),
                "all_invocation_addresses_and_words_match_archive": True,
                "htif_stdout_sha256": digest(output),
                "htif_output": json.loads(output),
            },
            "cycles": counters,
            "cycle_definition": (
                "Rising edge launching first h264_dec_main instruction to rising edge launching "
                "the caller continuation, on the unchanged sequential core. Each launch between "
                "these edges completed before the next launch and the continuation proved the "
                "final helper return. No program stores touched executable text."),
            "phases": phases,
            "wall_seconds": time.monotonic() - started,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--verilator-include", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = execute(args.sim.resolve(), args.verilator_include.resolve())
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
