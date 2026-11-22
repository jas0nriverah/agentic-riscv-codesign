"""Check which measured singleton sites survive the verified stock doubling rewrite."""

import argparse
from array import array
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from candidates import extractCandidates, readProgram

DIRECTORY = ROOT / "results/cpu-node-pace"
ENGINE = ROOT / "hw/engine/results"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory_signature(inventory):
    return digest((json.dumps(inventory, indent=1) + "\n").encode())


def memberships(inventory):
    members = {}
    for row in inventory:
        for occ in row["occurrences"]:
            pcs = tuple(int(pc, 16) for pc in occ["pcs"])
            if pcs in members:
                raise ValueError("Candidate member PCs were assigned twice")
            members[pcs] = row["formula"], occ["blockRuns"]
    return members


def audit(program, original_elf, control_elf, pc_path, objdump):
    source = json.loads((DIRECTORY / "stock-shifts" / f"{program}-source.json").read_text())
    control = json.loads((DIRECTORY / "software" / f"{program}-stock-double.json").read_text())
    raw = pc_path.read_bytes()
    original_hash = digest(original_elf.read_bytes())
    control_hash = digest(control_elf.read_bytes())
    if (digest(raw) != control["roi_pc_sha256"] or original_hash != source["verification"]["linked_elf_sha256"]
            or control_hash != control["provenance"]["control_spike_elf_sha256"]):
        raise ValueError("Mismatched stock ELF, optimized ELF or ordered ROI trace")
    pcs = array("I")
    pcs.frombytes(raw)
    if sys.byteorder != "little":
        pcs.byteswap()
    if pcs.itemsize != 4 or len(pcs) != control["roi_pc_count"]:
        raise ValueError("ROI trace count mismatch")
    runs = Counter(pcs)
    starts = {pcs[0], pcs[-1] + 4}
    starts.update(pc for prior, pc in zip(pcs, pcs[1:]) if pc != prior + 4)
    original = readProgram(original_elf, str(objdump))
    adjusted = readProgram(control_elf, str(objdump))
    expected = {int(s["pc"], 16) for s in control["sites"]}
    if original.keys() != adjusted.keys() or expected != {pc for pc in original if original[pc] != adjusted[pc]}:
        raise ValueError("Disassembly changes differ from verified firmware changes")
    for pc in expected:
        before, after = original[pc], adjusted[pc]
        if (before["op"], before["imm"]) != ("slli", 1) or after != {
            **before, "op": "add", "rs2": before["rs1"], "imm": None,
        }:
            raise ValueError("Edited site has incorrect registers or operation")
    old = extractCandidates(original, runs, starts, maxSize=4)
    new = extractCandidates(adjusted, runs, starts, maxSize=4)
    revision = source["verification"]["revision"]
    frozen = subprocess.check_output(
        ["git", "show", f"{revision}:results/2026-10-13/candidates/{program}.json"], cwd=ROOT,
    )
    if digest(frozen) != source["candidates_sha256"] or old != json.loads(frozen):
        raise ValueError("Original finder does not reproduce the frozen candidate inventory")
    original_members = memberships(old)
    new_members = memberships(new)
    rows = []
    with (ENGINE / "sweep-top10-placeable.csv").open(newline="") as stream:
        for record in csv.DictReader(stream):
            if record["program"] != program:
                continue
            core = Path(record["build"]).name
            report = json.loads((ENGINE / "builds" / (core + ".json")).read_text())
            sites = report["programs"][program]["sites"]
            retained = []
            for site in sites:
                if site["status"] != "fused" or not site["runs"]:
                    continue
                members = tuple(int(pc, 16) for pc in site["pcs"])
                old_formula, n = original_members[members]
                if (old_formula, n) != (site["formula"], site["runs"]):
                    raise ValueError("Frozen placed site differs from original finder")
                new_formula, new_n = new_members.get(members, (None, 0))
                if new_formula is not None and n != new_n:
                    raise ValueError("Same verified PC stream yielded different execution counts")
                retained.append(dict(pcs=list(site["pcs"]), runs=n, new_formula=new_formula,
                                     changed_shift_pcs=[hex(pc) for pc in members if pc in expected]))
            rows.append(dict(core=core, original_formula=record["formula"],
                             original_speedup=float(record["speedup"]), original_delta=int(record["lut_delta"]),
                             executed_archived_sites=retained))
    return dict(program=program, stock_elf_sha256=original_hash,
                control_elf_sha256=control_hash, stock_roi_pc_sha256=digest(raw),
                objdump_sha256=digest(objdump.read_bytes()), finder_size_limit=4,
                original_archive_inventory_sha256=digest(frozen), updated_inventory_sha256=inventory_signature(new),
                old_formula_count=len(old), new_formula_count=len(new),
                original_formulas_removed=sorted({r["formula"] for r in old} - {r["formula"] for r in new}),
                new_formulas=sorted({r["formula"] for r in new} - {r["formula"] for r in old}),
                measured_shortlist_sites=rows,
                scope="Exact finder membership and dynamic counts on the verified adjusted stock binary. "
                      "Program-specific placement and integrated performance on that binary remain unmeasured.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", choices=["edn", "huffbench"])
    for flag in ("original-elf", "control-elf", "pcs", "objdump"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.program, args.original_elf, args.control_elf, args.pcs, args.objdump), indent=2))
