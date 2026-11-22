"""Compare default and supplemented finder inventories on three pinned CPU workloads."""

import argparse
import gzip
import hashlib
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/selection-iterations")]
from candidates import extractCandidates, readProgram
from discover_unary_cones import rank_formulas, trace_counts

EVIDENCE = ROOT / "results/selection-iterations"
PROGRAMS = ("nettle-sha256", "picojpeg", "sglib-combined")


def load_stock(program, prefix, embench, work):
    if program == "nettle-sha256":
        ref = json.loads((EVIDENCE / "sha256/sigma.json").read_text())
        pcs = lzma.decompress((EVIDENCE / "sha256/stock-window-pcs.u32.xz").read_bytes())
        image_hash, trace_hash = ref["stock_binary_sha256"], ref["stock_pc_trace_sha256"]
        flags = ref["compiler_flags"]
        files = [embench / "src/nettle-sha256/nettle-sha256.c"]
    else:
        base = EVIDENCE / "workloads"
        ref = json.loads((base / f"{program}-stock-and-sites.json").read_text())
        pcs = gzip.decompress((base / f"{program}-stock-window-pcs.u32.gz").read_bytes())
        image_hash, trace_hash = ref["stock_image_sha256"], ref["stock_observer"]["roi_pcs_sha256"]
        flags = ref["flags"]
        files = [embench / path.removeprefix("benchmarks/embench/") for path in ref["sources"]
                 if "/src/" in path and path.endswith(".c")]
    elf = work / f"{program}.elf"
    binary = work / f"{program}.bin"
    env = {"PATH": f"{Path(prefix).parent}:/usr/bin:/bin"}
    subprocess.run([prefix + "gcc", *flags, "-I", str(embench / "support"), "-nostartfiles", "-T",
                    str(ROOT / "src/spike-setup/memory-layout.ld"), str(ROOT / "hw/sw/startup.S"),
                    str(ROOT / "benchmarks/embench-hooks.c"), str(embench / "support/main.c"),
                    str(embench / "support/beebsc.c"), *map(str, files), "-lm", "-o", str(elf)],
                   env=env, check=True, timeout=60)
    subprocess.run([prefix + "objcopy", "-O", "binary", elf, binary], check=True, timeout=60)
    if (hashlib.sha256(binary.read_bytes()).hexdigest() != image_hash or
            hashlib.sha256(pcs).hexdigest() != trace_hash):
        raise ValueError(f"{program}: stock firmware or PC trace differs from the archive")
    return readProgram(elf, prefix + "objdump"), trace_counts(pcs), image_hash, trace_hash


def sites(rows):
    return {
        row["formula"]: {
            tuple(int(pc, 16) for pc in site["pcs"]): site["blockRuns"]
            for site in row["occurrences"]
        }
        for row in rows
    }


def compare(program, prefix, embench, work):
    code, (runs, starts), image_hash, trace_hash = load_stock(program, prefix, embench, work)
    inventories = []
    fingerprints = []
    timings = []
    for unary_size in (None, 11):
        start, cpu = perf_counter(), process_time()
        found = extractCandidates(code, runs, starts, maxSize=5, unaryMaxSize=unary_size)
        timings.append({"wall_seconds": perf_counter() - start, "cpu_seconds": process_time() - cpu})
        fingerprints.append(hashlib.sha256(json.dumps(found, sort_keys=True,
                                                      separators=(",", ":")).encode()).hexdigest())
        inventories.append(sites(found))
    base, extended = inventories
    for formula, old_sites in base.items():
        if not old_sites.items() <= extended[formula].items():
            raise ValueError(f"{program}: lost a legacy occurrence of {formula}")
    new = extended.keys() - base.keys()
    ranked_base, ranked_extended = map(rank_formulas, inventories)
    return {
        "program": program, "stock_image_sha256": image_hash, "stock_roi_pc_sha256": trace_hash,
        "base_formulas": len(base), "extended_formulas": len(extended),
        "base_inventory_sha256": fingerprints[0], "extended_inventory_sha256": fingerprints[1],
        "preserved_legacy_site_memberships": sum(map(len, base.values())),
        "extended_site_memberships": sum(map(len, extended.values())),
        "base_first_by_estimated_cycles": ranked_base[0] if ranked_base else None,
        "extended_first_by_estimated_cycles": ranked_extended[0] if ranked_extended else None,
        "leading_novel_formula": next((r for r in ranked_extended if r["formula"] in new), None),
        "base_then_extended_discovery_time": timings,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True, help="Absolute xPack executable prefix")
    parser.add_argument("--embench", required=True, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        results = [compare(p, args.prefix, args.embench.resolve(), Path(work)) for p in PROGRAMS]
    print(json.dumps({"score": "Estimated cycles saved on stock; before placement, area and routing.",
                      "cpu_affinity": sorted(os.sched_getaffinity(0)), "programs": results}, indent=2))
