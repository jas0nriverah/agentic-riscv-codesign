"""Qualify the retained TACLeBench h264_dec O2 stock trace on PACE CPU4."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.engine import find_invariant_multiply, find_signed16_multiply
from hw.engine.stock_elf import read_elf
from hw.engine.stock_rv32 import BRANCH, RET, decode, require

ARCHIVE = ROOT / "benchmarks/application-v8/evidence/retained-inputs.zip"
ARCHIVE_SHA256 = "a4bbb8904ad2160030ce23b6de3675bdbdc2d7580fa54a5d99a6beee930b4ca2"
MEMBERS = "generated/application-input-feasibility/h264_dec/"
ENTRY = 0x80000A88
CALL = 0x80000308
CONTINUATION = 0x8000030C
RETURN = 0x80000A84
EXCLUDED_FUNCTIONS = {0x800003EC, 0x800003D0, 0x80000344, 0x80000070, 0x80000080}
EXPECTED_OUTPUT = {"kind": "external-output", "values": [1973330381, 1121524165, -128, 0],
                   "upstream_status": 0}


def digest(data):
    return sha256(data).hexdigest()


def extract_window(elf, trace, summary):
    stock = read_elf(elf)
    require((ENTRY, ENTRY + 8) in stock.functions, "Missing pinned h264_dec_main function range")
    words = {stock.text_base + i * 4: word for i, (word,) in
             enumerate(struct.iter_unpack("<I", stock.text))}
    pcs = []
    for seq, line in enumerate(gzip.decompress(trace).splitlines(), summary["instret_start"] + 1):
        row = json.loads(line)
        pc, word = int(row["pc"], 16), int(row["raw"], 16)
        require(row["seq"] == seq and words.get(pc) == word and decode(word)[0] != "unknown",
                f"Retained commit {seq} mismatches the fixed O2 ELF")
        pcs.append(pc)
    require(len(pcs) == summary["trace_instructions"] == summary["instret_delta"] - 1
            == summary["instret_stop"] - summary["instret_start"] - 1,
            "Retained trace does not span the complete counter interval")
    require(pcs.count(CALL) == pcs.count(ENTRY) == pcs.count(CONTINUATION) == 1,
            "Expected one computation call and one caller continuation")
    begin, end = pcs.index(ENTRY), pcs.index(CONTINUATION)
    require(pcs[begin - 1] == CALL and decode(words[CALL]) == ("jal", 1, None, None, ENTRY - CALL)
            and end > begin and pcs[end - 1] == RETURN and words[RETURN] == RET,
            "Missing pinned computation entry and return edges")
    retained_window = pcs[begin:end]
    continuations = [CONTINUATION]
    require(not any(pc in EXCLUDED_FUNCTIONS for pc in retained_window),
            "An excluded function was entered during computation")
    for pc, next_pc in zip(retained_window, pcs[begin + 1:end + 1]):
        word = words[pc]
        op, rd, _, _, offset = decode(word)
        if word == RET:
            require(bool(continuations), f"Return stack exhausted at {pc:#010x}")
            expected = (continuations.pop(),)
        elif op == "jal":
            require(rd in (0, 1), f"Unsupported direct link register at {pc:#010x}")
            if rd == 1:
                continuations.append(pc + 4)
            expected = (pc + offset,)
        elif op in BRANCH:
            expected = (pc + 4, pc + offset)
        else:
            require(op != "jalr", f"Unsupported dynamic transfer at {pc:#010x}")
            expected = (pc + 4,)
        require(next_pc in expected, f"Incomplete computation edge {pc:#010x} -> {next_pc:#010x}")
        require(continuations or next_pc == CONTINUATION, "Computation returned early")
    require(not continuations, "Computation did not return through its caller continuation")
    return stock, retained_window, words


def qualify():
    require(os.sched_getaffinity(0) == {4}, "Run the stock qualification pinned to PACE CPU4")
    archive = ARCHIVE.read_bytes()
    require(digest(archive) == ARCHIVE_SHA256, "Retained application-v8 ZIP SHA-256 mismatch")
    with ZipFile(BytesIO(archive)) as zipped:
        elf = zipped.read(MEMBERS + "O2/h264_dec.elf")
        captured_elf = zipped.read(MEMBERS + "programs/h264_dec.elf")
        trace = zipped.read(MEMBERS + "h264_dec.jsonl.gz")
        summary = json.loads(zipped.read(MEMBERS + "h264_dec.jsonl.summary.json"))
        stdout = zipped.read(MEMBERS + "trace.stdout.log")
        selfchecks = [zipped.read(MEMBERS + f"O{level}-selfcheck.log") for level in (0, 2)]
    require(elf == captured_elf, "Retained trace firmware differs from the fixed O2 ELF")
    require(summary["validated"] and summary["exit_code"] == summary["unknown_instructions"] == 0
            and digest(trace) == summary["trace_sha256"] and digest(stdout) == summary["program_output_sha256"],
            "Retained trace summary does not authenticate the completed stock execution")
    require(json.loads(stdout) == EXPECTED_OUTPUT and all(stdout == log for log in selfchecks),
            "Stock trace output differs from expected O0 and O2 selfcheck output")
    stock, pcs, words = extract_window(elf, trace, summary)
    packed = struct.pack(f"<{len(pcs)}I", *pcs)
    multiply_counts = Counter(pc for pc in pcs if decode(words[pc])[0] == "mul")
    finders = {}
    for name, finder in (("signed16", find_signed16_multiply), ("invariant", find_invariant_multiply)):
        try:
            _, report = finder.analyze(elf, packed, "h264_dec", stock.flat)
        except (ValueError, IndexError, struct.error) as error:
            finders[name] = {"status": "blocked", "reason": str(error)}
            continue
        blocker = report.get("unsupported_control_flow")
        finders[name] = {"status": "blocked" if blocker else "completed", "report": report}
    blocker_pc = 0x80000284
    blocker_word = words[blocker_pc]
    blocker_evidence = {
        "pc": f"{blocker_pc:#010x}",
        "elf_word": f"{blocker_word:#010x}",
        "instruction": "fence rw,rw" if blocker_word == 0x0330000F else None,
        "outside_computation_window": blocker_pc not in pcs,
    }
    receipt = {
        "schema": "isaforge.h264-stock-qualification.v1",
        "base_commit": "361e4485de17330d7438ab54b8264add939b5df9",
        "protocol_commit": "d516b93d",
        "benchmark": "TACLeBench bench/sequential/h264_dec",
        "pace_cpu_affinity": sorted(os.sched_getaffinity(0)),
        "host": os.uname().nodename,
        "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "archive": {"path": str(ARCHIVE.relative_to(ROOT)), "sha256": ARCHIVE_SHA256},
        "stock_elf": {"member": MEMBERS + "O2/h264_dec.elf", "sha256": digest(elf),
                      "flat_sha256": digest(stock.flat)},
        "archived_trace": {"member": MEMBERS + "h264_dec.jsonl.gz", "sha256": digest(trace),
                           "instructions": summary["trace_instructions"], "validated": True},
        "archived_selfcheck": {"stdout_sha256": digest(stdout), "o0_o2_agreement": True, **EXPECTED_OUTPUT},
        "window": {"entry_symbol": "h264_dec_main", "entry_pc": f"{ENTRY:#010x}",
                   "caller_pc_excluded": f"{CALL:#010x}", "return_pc_included": f"{RETURN:#010x}",
                   "caller_continuation_excluded": f"{CONTINUATION:#010x}",
                   "all_edges_and_matching_returns_verified": True,
                   "retired_instructions": len(pcs),
                   "pcs_format": "ordered packed little-endian uint32",
                   "pcs_sha256": digest(packed),
                   "scalar_mul_executions": sum(multiply_counts.values()),
                   "scalar_mul_by_pc": {f"{pc:#010x}": n for pc, n in sorted(multiply_counts.items())}},
        "finders": finders,
        "whole_image_proof_blocker": blocker_evidence,
    }
    return receipt, elf, packed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--elf", type=Path)
    parser.add_argument("--timed-pcs", type=Path)
    args = parser.parse_args()
    receipt, elf, pcs = qualify()
    if args.elf:
        args.elf.write_bytes(elf)
    if args.timed_pcs:
        args.timed_pcs.write_bytes(pcs)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
