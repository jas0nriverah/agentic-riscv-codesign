#!/usr/bin/env python3
"""Build SHA-256 software images and reconcile both rewrites to pinned stock PCs."""

import argparse
from array import array
from collections import Counter
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys

from provision_tools import CROSS, EMBENCH, ROOT, digest

sys.path[:0] = [str(ROOT), str(ROOT / "hw/engine"), str(ROOT / "src")]
import candidates as finder
from asmscan import scan
from placeability import symbols
from rewrite import rewrite, write
from units import plan

EVIDENCE = ROOT / "results/selection-iterations/sha256"
ARCHIVED = ROOT / "hw/engine/results/builds/94f7746af1cc.json"
PROGRAM = "nettle-sha256"


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def read(path):
    return json.loads(path.read_text())


def key(site):
    return tuple(int(pc, 16) for pc in site["pcs"])


def configurations(sigma, archive):
    incumbent = archive["slots"][0]
    incumbent_sites = [s for s in archive["programs"][PROGRAM]["sites"] if s["runs"]]
    sum1 = sigma["families"]["S1"]
    sum1_sites = next(t["families"]["S1"]["placed_pc_sets"]
                      for t in sigma["rewrite_experiments"] if t["priority"] == ["S1"])
    return {"incumbent": (incumbent, incumbent_sites), "sum1": (sum1, sum1_sites)}


def verify_finder(code, runs, starts, formula, size, sites):
    targets = {key(site): site["runs"] for site in sites}
    found = []
    for block in finder.findBlocks(code, starts):
        positions = {pc: index for index, pc in enumerate(block)}
        for pcs, count in targets.items():
            if pcs[-1] not in positions:
                continue
            members = {positions[pc] for pc in pcs}
            sources = finder.findSources(block, code)
            last_writes = finder.findLastWrites(block, code)
            if (len(members) != size or runs[pcs[-1]] != count
                    or finder.describe(members, block, code, sources) != formula
                    or not finder.followsRules(members, block, code, sources, last_writes)):
                raise ValueError(f"Pinned finder site differs at {pcs[-1]:#x}")
            found.append({"pcs": list(pcs), "root": pcs[-1], "runs": count})
    if len(found) != len(targets):
        raise ValueError("Missing pinned finder site")
    return found


def build_variant(name, entry, expected, paths, flags, scanned, stock, runs, prefix, work):
    area = work / name
    area.mkdir(exist_ok=True)
    request = [{"formula": entry["formula"], "size": entry["size"], "benchmark": PROGRAM}]
    manifest = plan(request, allowMul=False)
    save(work / f"{name}.request.json", request)
    save(area / "manifest.json", manifest)

    sites, edits, defined = rewrite(paths, manifest, str(area), prefix, flags, scanned)
    for path in paths:
        write(path, str(area), edits)
    for variant in ("marked", "fused"):
        sources = [area / f"{Path(path).stem}.{variant}.s" for path in paths]
        link(prefix, flags, sources, area / variant)
    if (area / "marked.bin").read_bytes() != stock:
        raise ValueError(f"{name}: marking changed the stock binary")

    labels, _ = symbols(area / "marked.elf", prefix)
    expected_members = {key(site): site["runs"] for site in expected}
    actual_members = {}
    for site in sites:
        pcs = [labels[label] for label in site["labels"]]
        run_count = runs[pcs[site["lines"].index(site["root_line"])]]
        site.update({"pcs": [f"{pc:#x}" for pc in pcs], "runs": run_count})
        if site["status"] == "fused" and run_count:
            actual_members[tuple(pcs)] = run_count
    if actual_members != expected_members:
        raise ValueError(f"{name}: placement PCs or stock counts differ from the pinned receipt")
    save(area / "sites.json", {"sites": sites, "functions": defined})
    return {
        "id": manifest["id"], "formula": entry["formula"], "size": entry["size"],
        "matched_pinned_member_pcs": True, "marked_binary_matches_stock": True,
        "executed_sites": len(actual_members), "executions": sum(actual_members.values()),
        "predicted_instret_saved": (entry["size"] - 1) * sum(actual_members.values()),
        "files_sha256": {file: digest(area / file) for file in
                         ("manifest.json", "sites.json", "marked.bin", "fused.bin")},
    }


def link(prefix, flags, sources, image):
    subprocess.run([prefix + "gcc", *flags, "-nostartfiles", "-T",
                    ROOT / "src/spike-setup/memory-layout.ld", ROOT / "hw/sw/startup.S",
                    *sources, "-lm", "-o", image.with_suffix(".elf")], check=True)
    subprocess.run([prefix + "objcopy", "-O", "binary",
                    image.with_suffix(".elf"), image.with_suffix(".bin")], check=True)


def prepare(tools, work):
    cross = tools / CROSS / "bin"
    prefix = str(cross / "riscv-none-elf-")
    for name in ("GCC_ROOT", "COMPILER_PATH", "GCC_EXEC_PREFIX", "LIBRARY_PATH", "CPATH"):
        os.environ.pop(name, None)
    os.environ["PATH"] = f"{cross}:{os.environ['PATH']}"
    embench = tools / EMBENCH
    flags = ["-march=rv32im", "-mabi=ilp32", "-O2", "-std=gnu17",
             "-DCPU_MHZ=1", "-DWARMUP_HEAT=1", "-I", str(embench / "support")]
    sources = [ROOT / "benchmarks/embench-hooks.c", embench / "support/main.c",
               embench / "support/beebsc.c", embench / f"src/{PROGRAM}/{PROGRAM}.c"]
    sigma = read(EVIDENCE / "sigma.json")
    source_hashes = {path.name: digest(path) for path in sources}
    if source_hashes != sigma["source_sha256"]:
        raise ValueError("Pinned SHA source hashes differ")
    trace = lzma.decompress((EVIDENCE / "stock-window-pcs.u32.xz").read_bytes())
    trace_path = work / "pcs.u32"
    trace_path.write_bytes(trace)
    if digest(trace_path) != sigma["stock_pc_trace_sha256"]:
        raise ValueError("Pinned stock trace hash differs")

    sequence = array("I")
    sequence.frombytes(trace)
    if sys.byteorder != "little" or sequence.itemsize != 4 or len(sequence) != sigma["roi_pcs"]:
        raise ValueError("Unexpected stock PC format or instruction count")
    runs = Counter(sequence)
    starts = {current for previous, current in zip(sequence, sequence[1:]) if current != previous + 4}
    starts.update((sequence[0], sequence[-1] + 4))
    link(prefix, flags, sources, work / "stock")
    if digest(work / "stock.bin") != sigma["stock_binary_sha256"]:
        raise ValueError("Rebuilt stock bytes differ from trace source")
    code = finder.readProgram(work / "stock.elf", prefix + "objdump")
    paths = []
    for source in sources:
        path = str(work / f"{source.stem}.s")
        subprocess.run([prefix + "gcc", *flags, "-S", source, "-o", path], check=True)
        paths.append(path)
    scanned = {path: scan(path, str(work), prefix, flags) for path in paths}
    stock = (work / "stock.bin").read_bytes()
    variants = {}
    finder_sites = {}
    for name, (entry, expected) in configurations(sigma, read(ARCHIVED)).items():
        formula, size = entry["formula"], entry["size"]
        finder_sites[formula] = verify_finder(code, runs, starts, formula, size, expected)
        variants[name] = build_variant(name, entry, expected, paths, flags, scanned,
                                       stock, runs, prefix, work)
    save(work / "finder.json", {"sites": finder_sites,
                               "runs": {f"{pc:#x}": count for pc, count in sorted(runs.items())}})
    return {
        "schema": "isaforge-pace-sha256-software-v1", "source_sha256": source_hashes,
        "stock_binary_sha256": digest(work / "stock.bin"), "stock_pc_trace_sha256": digest(trace_path),
        "finder_sha256": digest(work / "finder.json"), "variants": variants,
        "hardware_builds": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.work.mkdir(mode=0o700, parents=True, exist_ok=True)
    save(args.out, prepare(args.tools.resolve(), args.work.resolve()))


if __name__ == "__main__":
    main()
