"""Pin a stock Spike commit log to the archived uncompressed JSONL before profiling."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from profile_fusion_shifts import SOURCE_SCHEMA, study
from src.tracing import parse_trace

REV = "b64716a2b94b332fdbced677869620bb949c073d"
ARCHIVE = "results/2026-10-13"


class DigestWriter:
    def __init__(self):
        self.hash = hashlib.sha256()
        self.size = 0

    def write(self, text):
        data = text.encode("utf-8")
        self.hash.update(data)
        self.size += len(data)


def archived(name):
    return subprocess.check_output(["git", "show", f"{REV}:{ARCHIVE}/{name}"], cwd=ROOT)


def source(program, work, placement, spike, elf, objcopy):
    if len(os.sched_getaffinity(0)) != 1:
        raise ValueError("Pin the stock simulation and decoder to one CPU")
    row, = (r for r in json.loads(archived("benchmarks.json"))["benchmarks"] if r["benchmark"] == program)
    if row["trace_path"] != f"generated/traces/{program}.jsonl" or not row["validated"]:
        raise ValueError("Expected a validated uncompressed JSONL reference")
    pins = json.loads((ROOT / "results/cpu-node-pace/setup/tools.json").read_text())["executables"]
    if hashlib.sha256(objcopy.read_bytes()).hexdigest() != pins["riscv-none-elf-objcopy"]["sha256"]:
        raise ValueError("Unexpected RISC-V objcopy")
    work.mkdir()
    commits, candidates, image = (work / name for name in ("commits.log", "candidates.json", "stock.bin"))
    candidates.write_bytes(archived(f"candidates/{program}.json"))
    subprocess.run([str(objcopy.resolve()), "-O", "binary", str(elf.resolve()), str(image)], check=True, timeout=30)
    with (work / "stock.stdout").open("wb") as stdout, (work / "stock.stderr").open("wb") as stderr:
        subprocess.run([str(spike.resolve()), "--isa=rv32im_zicntr", "-m16", "--log-commits",
                        f"--log={commits.resolve()}", str(elf.resolve())], stdout=stdout, stderr=stderr,
                       check=True, timeout=120)
    output = DigestWriter()
    raw = hashlib.sha256()

    def lines(stream):
        for line in stream:
            raw.update(line)
            yield line.decode("ascii")

    with commits.open("rb") as stream:
        observed = parse_trace(lines(stream), output)
    window = {k: observed[k] for k in ("instret_start", "instret_stop", "trace_instructions")}
    if (not all(window[k] == row[k] for k in window) or output.size != row["trace_bytes"]
            or output.hash.hexdigest() != row["trace_sha256"]):
        raise ValueError(f"Historical trace parity failed: {window}, {output.size} bytes, {output.hash.hexdigest()}")
    return {
        "schema": SOURCE_SCHEMA, "program": program, "configuration": study.archive.CONFIG,
        "verification": {"revision": REV, "normalized_jsonl_sha256": output.hash.hexdigest(),
                         "normalized_bytes": output.size, "stock_spike_sha256": hashlib.sha256(spike.read_bytes()).hexdigest(),
                         "linked_elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
                         "reference_elf_sha256": row["elf_sha256"]},
        "trace_window": window, "stock_trace_sha256": raw.hexdigest(),
        **{k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in
           (("candidates_sha256", candidates), ("stock_image_sha256", image), ("placement_sha256", placement))},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", required=True)
    for opt in ("work", "placement", "spike", "elf", "objcopy"):
        parser.add_argument(f"--{opt}", required=True, type=Path)
    print(json.dumps(source(**vars(parser.parse_args())), indent=2))
