"""Recheck whether the three leading singleton SHA-256 rewrites coexist."""

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "hw/engine/results"
PROGRAM = "nettle-sha256"


def site_key(site):
    return (
        site["formula"], site["file"], site["function"], tuple(site["lines"]),
        tuple(site["original"]), site["placed_line"],
    )


def check(assembly, prefix):
    with (ARCHIVE / "sweep-top10-placeable.csv").open() as stream:
        rows = sorted((r for r in csv.DictReader(stream) if r["program"] == PROGRAM),
                      key=lambda r: int(r["rank"]))[:3]
    slots, builds, expected, results = [], [], {}, []
    pcs = set()
    saved_cycles = 0
    for index, row in enumerate(rows):
        build = Path(row["build"]).name
        receipt = json.loads((ARCHIVE / "builds" / (build + ".json")).read_text())
        program = receipt["programs"][PROGRAM]
        if not program["verified"] or not program["stock_unchanged"]:
            raise ValueError(f"Unverified singleton {build}")
        slot, = receipt["slots"]
        slots.append(dict(slot, slot=index, funct3=index))
        builds.append(build)
        for site in program["sites"]:
            if site["status"] == "fused" and site["runs"]:
                if pcs.intersection(site["pcs"]) or site_key(site) in expected:
                    raise ValueError("Singleton sites overlap in stock code")
                pcs.update(site["pcs"])
                expected[site_key(site)] = site["runs"]

        with tempfile.TemporaryDirectory() as work:
            manifest = Path(work) / "manifest.json"
            manifest.write_text(json.dumps({"slots": slots, "priority": [s["formula"] for s in slots]}))
            subprocess.run([sys.executable, str(ROOT / "hw/engine/rewrite.py"),
                            "--manifest", str(manifest), "--prefix", prefix, "--out", work,
                            str(assembly.resolve())], check=True, stdout=sys.stderr)
            joint = json.loads((Path(work) / "sites.json").read_text())["sites"]
        if (any(s["status"] != "fused" for s in joint) or len(joint) != len(expected)
                or {site_key(s) for s in joint} != expected.keys()):
            raise ValueError("Joint rewrite differs from the enumerated executed singleton sites")
        saved_cycles += program["cycles_saved"]
        baseline = program["baseline_cycles"]
        results.append({
            "singleton_build_ids_in_rewrite_order": builds.copy(),
            "joint_sites_verified": len(joint),
            "dynamic_fusions_from_stock_counts": sum(expected.values()),
            "projected_cycles_if_singleton_savings_add": baseline - saved_cycles,
            "projected_speedup_at_stock_clock": round(baseline / (baseline - saved_cycles), 5),
        })
    return {"program": PROGRAM, "stock_cycles": baseline,
            "assembly_sha256": hashlib.sha256(assembly.read_bytes()).hexdigest(),
            "prefixes": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path, help="Stock nettle-sha256.s from the pinned build")
    parser.add_argument("--prefix", default="riscv-none-elf-")
    args = parser.parse_args()
    print(json.dumps(check(args.assembly, args.prefix), indent=2))
