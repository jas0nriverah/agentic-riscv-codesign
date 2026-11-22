"""Find proved one-word replacements for timed RV32 loop-invariant MUL instructions."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct

from hw.engine.stock_elf import read_elf
from hw.engine.stock_rv32 import (BRANCH, MASK, RET, control_flow, decode, formula_for_constant,
                                 memset_targets, prove_leaf, require)


SCHEMA = "isaforge.stock-invariant-mul.v1"


def timed_counts(raw_pcs, words, indirect_targets=None):
    """Count the packed little-endian u32 PCs and check edges when control is certified."""
    require(raw_pcs and len(raw_pcs) % 4 == 0, "Expected a nonempty packed little-endian u32 PC trace")
    edges = {}
    if indirect_targets is not None:
        returns = set()
        for pc, word in words.items():
            op, rd, _, _, offset = decode(word)
            if op in BRANCH:
                edges[pc] = ((pc + offset) & MASK, (pc + 4) & MASK)
            elif op == "jal":
                edges[pc] = ((pc + offset) & MASK,)
                if rd == 1:
                    returns.add((pc + 4) & MASK)
            elif word == RET:
                # Every RET shares the complete continuation set, including
                # calls situated later in the executable.
                edges[pc] = returns
            elif pc in indirect_targets:
                edges[pc] = indirect_targets[pc]
                if rd == 1:
                    returns.add((pc + 4) & MASK)
            else:
                edges[pc] = ((pc + 4) & MASK,)

    counts = Counter()
    previous = None
    for pc, in struct.iter_unpack("<I", raw_pcs):
        if pc not in words:
            raise ValueError(f"Timed PC is outside stock text at {pc:#x}")
        if edges and previous is not None and pc not in edges[previous]:
            raise ValueError(f"Timed PC edge does not match stock text: {previous:#x} -> {pc:#x}")
        previous = pc
        counts[pc] += 1
    return counts


def patch_image(image, base_offset, sites, formula):
    """Replace every timed, proved site of the formula with the custom-0 singleton word."""
    replacements = [site for site in sites if site["formula"] == formula]
    require(replacements, f"No proved timed site for {formula}")
    output = bytearray(image)
    for site in replacements:
        offset = base_offset + site["pc"]
        require(0 <= offset <= len(output) - 4 and
                struct.unpack_from("<I", output, offset)[0] == site["stock_word"],
                f"Stock instruction differs at {site['pc']:#x}")
        struct.pack_into("<I", output, offset, site["custom_word"])
    return bytes(output)


def analyze(elf, raw_pcs, program, stock_flat=None):
    """Prove replacements under the immutable bare-metal RV32IM firmware ABI.

    Conventional returns use in-image call continuations. Execution enters
    through the linked entry, declared symbols, or the certified startup trap
    vector. The machine must use RV32 IALIGN=32. A platform trap without the
    supported startup handler must terminate execution. Code and CSR state
    are not asynchronously modified, and data is never executed.
    """
    stock = read_elf(elf)
    if stock_flat is not None:
        require(stock.flat == stock_flat, "Stock flat image differs from linked ELF")
    words = {stock.text_base + offset * 4: word
             for offset, (word,) in enumerate(struct.iter_unpack("<I", stock.text))}
    indirect = memset_targets(words, stock.entries, stock.text, stock.text_base, stock.memset)
    try:
        entries = control_flow(words, stock.entry, stock.entries, indirect, runtime_symbol=stock.memset)
        control_error = None
    except ValueError as error:
        entries = set()
        control_error = str(error)
    counts = timed_counts(raw_pcs, words, indirect if control_error is None else None)

    sites = []
    for start, end in stock.functions if control_error is None else ():
        try:
            proof = prove_leaf(words, start, end, indirect_targets=indirect, entry_points=entries)
        except ValueError:
            continue
        pc = proof["multiply_pc"]
        if counts[pc]:
            rd, variable = proof["rd"], proof["variable_reg"]
            sites.append({"formula": formula_for_constant(proof["constant"]), "pc": pc,
                          "runs": counts[pc], "stock_word": words[pc],
                          "custom_word": (2 << 25) | (variable << 15) | (rd << 7) | 0x0B,
                          "custom_rd": rd, "variable_reg": variable,
                          "constant": proof["constant"], "proof": proof})

    # Overlapping symbols with duplicate eligible sites would make the proof ambiguous.
    require(len({site["pc"] for site in sites}) == len(sites), "Overlapping proved functions")
    formulas = sorted({site["formula"] for site in sites})
    report = {"schema": SCHEMA, "program": program, "stock_elf_sha256": sha256(elf).hexdigest(),
              "stock_flat_sha256": sha256(stock.flat).hexdigest(),
              "timed_pcs_sha256": sha256(raw_pcs).hexdigest(),
              "timed_pc_count": len(raw_pcs) // 4, "sites": sorted(sites, key=lambda site: site["pc"]),
              "patched_flat_sha256_by_formula": {
                  formula: sha256(patch_image(stock.flat, -stock.flat_base, sites, formula)).hexdigest()
                  for formula in formulas}}
    if control_error is not None:
        report["unsupported_control_flow"] = control_error
    return stock, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--timed-pcs", required=True, type=Path, help="Ordered timed PCs, packed as little-endian u32")
    parser.add_argument("--program", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--stock-flat", type=Path, help="Verify byte identity against this flat image")
    parser.add_argument("--patch-formula", help="Formula to bind to the single custom-0 slot (funct7=2, funct3=0)")
    parser.add_argument("--patched-elf", type=Path)
    parser.add_argument("--patched-flat", type=Path)
    args = parser.parse_args()
    if bool(args.patch_formula) != bool(args.patched_elf or args.patched_flat):
        parser.error("--patch-formula requires --patched-elf or --patched-flat and vice versa")
    paths = [path for path in (args.elf, args.timed_pcs, args.stock_flat, args.output,
                               args.patched_elf, args.patched_flat) if path is not None]
    if len({path.resolve() for path in paths}) != len(paths):
        parser.error("Input and output paths must be distinct")
    try:
        existing = [path.stat() for path in paths if path.exists()]
        if len({(stat.st_dev, stat.st_ino) for stat in existing}) != len(existing):
            parser.error("Input and output files must not be hard-linked")
        elf = args.elf.read_bytes()
        stock, report = analyze(elf, args.timed_pcs.read_bytes(), args.program,
                                args.stock_flat.read_bytes() if args.stock_flat else None)
        sites = report["sites"]
        if args.patched_elf:
            args.patched_elf.write_bytes(patch_image(elf, stock.text_offset - stock.text_base,
                                                     sites, args.patch_formula))
        if args.patched_flat:
            args.patched_flat.write_bytes(patch_image(stock.flat, -stock.flat_base,
                                                      sites, args.patch_formula))
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    except (ValueError, IndexError, struct.error, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
