"""Bind a proved set of logical rewrites to one physical PCPI unit."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hw.engine.rewrite import rewrite, write
from hw.isaforge.features import parse_formula
from hw.isaforge.formula_equivalence import prove_equivalence


_INPUTS = ("in0", "in1")
_CUSTOM = re.compile(r"\.insn r 0x0b, 0, 2, (\w+), (\w+), (\w+)")


def _logical_inputs(tree):
    if tree.children:
        return set().union(*(_logical_inputs(child) for child in tree.children))
    return {tree.value} if tree.value in _INPUTS else set()


def rewrite_bound(files, physical_manifest, targets, work_dir, prefix, flags, scanned=None, *,
                  retained_input_root=False, early_input_capture=False, yosys=None, timeout=5):
    """Run ordinary placement in target order and bind its sites to physical slot zero."""
    slots = physical_manifest["slots"]
    if len(slots) != 1 or (slots[0]["slot"], slots[0]["funct3"], slots[0]["funct7"]) != (0, 0, 2):
        raise ValueError("expected one physical PCPI custom-0 slot with funct3=0 and funct7=2")
    physical = slots[0]["formula"]
    if "id" in physical_manifest:
        # The archived build key depends only on the ordered canonical formulas.
        key = json.dumps([parse_formula(physical).canonical()]).encode()
        expected = hashlib.sha256(key).hexdigest()[:12]
        if physical_manifest["id"] != expected:
            raise ValueError(f"physical manifest ID does not match slot formula (expected {expected})")
    logical_slots, proofs = [], {}
    for target in targets:
        tree = parse_formula(target["formula"])
        formula = tree.canonical()
        if formula in proofs:
            raise ValueError(f"duplicate logical formula {formula}")
        size = target["size"]
        if type(size) is not int or size < 1:
            raise ValueError(f"logical formula {formula} needs a positive instruction count")
        binding = target.get("binding", _INPUTS)
        if not isinstance(binding, (list, tuple)) or len(binding) != 2 or any(
            port not in (*_INPUTS, "x0") for port in binding
        ):
            raise ValueError(f"invalid physical input binding for {formula}")
        used = _logical_inputs(tree)
        binding = tuple(port if port in used else "x0" for port in binding)
        proof = prove_equivalence(formula, physical, binding, yosys=yosys, timeout=timeout)
        if proof.status != "equivalent":
            raise ValueError(f"{formula} -> {physical} with binding {binding} is {proof.status}")
        logical_slots.append({"slot": 0, "funct3": 0, "formula": formula, "size": size})
        proofs[formula] = (binding, proof.method)
    if not logical_slots:
        raise ValueError("expected at least one logical target")

    sites, edits, functions = rewrite(files, {"slots": logical_slots}, work_dir, prefix, flags, scanned,
                                      retained_input_root=retained_input_root, early_input_capture=early_input_capture)
    # Bind after logical placement. Every encoded source belongs to the original
    # read set or is x0, so logical placement checks remain conservative.
    for site in sites:
        if site["status"] != "fused":
            continue
        binding, method = proofs[site["formula"]]
        original = _CUSTOM.fullmatch(site["fused"])
        if original is None:
            raise ValueError(f"unexpected encoding for logical site {site['id']}")
        rd, rs1, rs2 = original.groups()
        regs = {"in0": rs1, "in1": rs2, "x0": "zero"}
        source1, source2 = (regs[port] for port in binding)
        site["fused"] = f".insn r 0x0b, 0, 2, {rd}, {source1}, {source2}"
        site["physical_formula"] = physical
        site["physical_binding"] = list(binding)
        site["proof_method"] = method
    return sites, edits, functions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physical-manifest", required=True, type=Path)
    parser.add_argument("--targets", required=True, type=Path,
                        help="Ordered JSON array of formula, size, and optional physical input binding")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--prefix", default="riscv-none-elf-")
    parser.add_argument("--flags", default="-march=rv32im -mabi=ilp32")
    parser.add_argument("--retained-input-root", action="store_true")
    parser.add_argument("--early-input-capture", action="store_true")
    parser.add_argument("--yosys", type=Path)
    parser.add_argument("--timeout", type=int, default=5)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    manifest = json.loads(args.physical_manifest.read_text())
    targets = json.loads(args.targets.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    retained = args.retained_input_root or manifest.get("retained_input_root", False)
    try:
        sites, edits, functions = rewrite_bound(
            args.files, manifest, targets, args.out, args.prefix, args.flags.split(),
            retained_input_root=retained, early_input_capture=args.early_input_capture,
            yosys=args.yosys, timeout=args.timeout,
        )
    except ValueError as error:
        parser.error(str(error))
    for path in args.files:
        write(path, args.out, edits)
    result = {
        "priority": [parse_formula(target["formula"]).canonical() for target in targets],
        "physical_manifest": manifest,
        "retained_input_root": retained,
        "functions": functions,
        "sites": sites,
    }
    if args.early_input_capture:
        result["early_input_capture"] = True
    (args.out / "sites.json").write_text(json.dumps(result, indent=1) + "\n")
    fused = sum(site["status"] == "fused" for site in sites)
    print(f"{args.out}: {fused} fused, {len(sites) - fused} skipped")


if __name__ == "__main__":
    main()
