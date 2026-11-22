"""Find additional placeable logical operations supported by shortlisted physical singletons."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_hardware_shortlist as archive
from hw.engine.units import ops
from hw.isaforge.features import parse_formula
from hw.isaforge.formula_equivalence import FormulaMatcher, REGISTER_BINDINGS


def catalog(yosys):
    tools = json.loads((ROOT / "results/cpu-node-pace/setup/tools.json").read_bytes())["executables"]
    executable = Path(yosys)
    for path, key in [(executable, "yosys"), (executable.parent.parent / "libexec/yosys", "oss-cad-suite/libexec/yosys")]:
        if archive.digest(path.read_bytes()) != tools[key]["sha256"]:
            raise ValueError("Expected pinned Yosys")
    table = archive.RESULTS / "placeability.csv"
    rows = archive.rows(table)
    programs = sorted({r["program"] for r in rows})
    # Reconstruct the measured shortlist from the public inventory only.
    cores = {}
    for p in programs:
        pool = sorted((r for r in rows if r["program"] == p and int(r["placeable_sites_executed"])),
                      key=lambda r: (int(r["rank"]), r["formula"]))
        for r in pool[:10]:
            f = r["formula"]
            core = archive.digest(json.dumps([f]).encode())[:12]
            if cores.setdefault(core, f) != f:
                raise ValueError("Singleton ID collision")
    matcher = FormulaMatcher(cores, yosys=yosys, bindings=REGISTER_BINDINGS)
    formulas = sorted({r["formula"] for r in rows})
    matches, unknown = {}, []
    for f in formulas:
        ports = {"in0", "in1"}.intersection(ops(parse_formula(f)))
        result = matcher.match(f)
        # Drop unnecessary bindings to a logical input the actual site cannot supply.
        matches[f] = {}
        for m in result.matches:
            if set(m.binding) <= ports | {"x0"}:
                matches[f].setdefault(m.core_id, {"ports": list(m.binding), "proof": m.proof})
        unknown.extend({"logical": f, "core": m.core_id, "ports": list(m.binding), "method": m.proof}
                       for m in result.unknown if set(m.binding) <= ports | {"x0"})
    by_program = {}
    for program in programs:
        pool = [r for r in rows if r["program"] == program and int(r["placeable_sites_executed"])]
        groups = defaultdict(list)
        for r in sorted(pool, key=lambda r: (int(r["rank"]), r["formula"])):
            for core, proof in matches[r["formula"]].items():
                groups[core].append({"target": r["formula"], "rank": int(r["rank"]), "size": int(r["size"]),
                                     "sites": int(r["placeable_sites_executed"]), "saved": int(r["placeable_saved"]),
                                     **proof})
        by_program[program] = {
            "executed_entries": len(pool), "covered_originally": sum(r["formula"] in cores.values() for r in pool),
            "covered_with_bindings": sum(bool(matches[r["formula"]]) for r in pool),
            "new_covered_formulas": [r["formula"] for r in pool if r["formula"] not in cores.values() and matches[r["formula"]]],
            "multi_target_cores": {
                core: {"implementation": cores[core], "target_candidates": targets}
                for core, targets in sorted(groups.items()) if len(targets) > 1},
        }
    return {"inventory_sha256": archive.digest(table.read_bytes()), "entries": len(rows),
            "unique_formulas": len(formulas), "physical_shortlist": len(cores),
            "executed_entries": sum(p["executed_entries"] for p in by_program.values()),
            "matched_unique_formulas": sum(bool(value) for value in matches.values()),
            "covered_executed_before": sum(p["covered_originally"] for p in by_program.values()),
            "covered_executed_with_bindings": sum(p["covered_with_bindings"] for p in by_program.values()),
            "by_program": by_program, "unknown": unknown,
            "scope": "Only prebuild formula syntax, 32-bit semantics, register binding and public placement counts. "
                     "Each target is priced in isolation. Different target formulas can overlap at the same program sites."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(catalog(args.yosys), indent=2, allow_nan=False))
