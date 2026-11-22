"""Formula and matched-site checks for direct-input software alternatives."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .features import Expression, parse_formula


def direct_input(formula: str) -> str | None:
    """Prove full-word equality to one input under the decoded RV32 grammar.

    Values are unconstrained 32-bit words. The grammar uses decoded immediates,
    shift amounts modulo 32, and modulo-2**32 arithmetic. The existing sound
    normalization and bit symbols can prove equality without a sample trace.
    A missing result means those rules could not prove a projection.
    """
    from .area_model_v2 import _symbols
    from .structural_features_v4 import _normalize

    output = _symbols(_normalize(parse_formula(formula)))
    return next((name for name in ("in0", "in1")
                 if output == _symbols(Expression(name))), None)


_FUSION = re.compile(r"\.insn r 0x0b, [0-7], 2, (\w+), (\w+), (\w+)")


@dataclass(frozen=True)
class SiteAlternative:
    source: str
    destination: str

    @property
    def operation(self) -> str:
        return "delete" if self.source == self.destination else "copy"

    @property
    def assembly(self) -> str | None:
        if self.operation == "copy":
            return f"addi {self.destination}, {self.source}, 0"
        return None


def alternative_at_fused_site(site: dict) -> SiteAlternative | None:
    """Use a trusted singleton rewriter site with liveness and placement checked.

    Substituting a move at the legal fusion position preserves register effects.
    A self-move can be omitted. This local register proof excludes observation
    of instruction addresses, retirement counters, timing, interrupt state and
    debug state. Whole-program verification requires relinking and execution.
    """
    if site["status"] != "fused":
        return None
    projection = direct_input(site["formula"])
    if projection is None:
        return None
    matched = _FUSION.fullmatch(site["fused"])
    if matched is None:
        raise ValueError("Expected a singleton rewriter's custom-0 instruction")
    destination, in0, in1 = matched.groups()
    source = in0 if projection == "in0" else in1
    if "zero" in (source, destination):
        raise ValueError("Expected a real register for the source and destination")
    return SiteAlternative(source, destination)


@dataclass(frozen=True)
class AddiFold:
    """One replacement at a position checked by the stock rewriter."""

    formula: str
    members: tuple[int, int]
    placed_line: int
    assembly: str


def combined_addi_immediate(formula: str) -> int | None:
    """Return the signed imm12 for a syntactic unary chain of two RV32 ADDIs."""
    root = parse_formula(formula)
    if root.value != "addi" or len(root.children) != 2:
        return None
    inner, outer_imm = root.children
    if inner.value != "addi" or len(inner.children) != 2:
        return None
    source, inner_imm = inner.children
    if source.children or source.value != "in0":
        return None
    immediates = (inner_imm, outer_imm)
    if any(node.children or not isinstance(node.value, int)
           or not -2048 <= node.value <= 2047 for node in immediates):
        return None
    total = inner_imm.value + outer_imm.value
    return total if -2048 <= total <= 2047 else None


def find_addi_folds(lines) -> list[AddiFold]:
    """Find locally legal linked pairs in decoded compiler assembly.

    Use the hardware rewriter's relocation, input timing and intermediate
    liveness rules. Labels, control transfers and assembly directives bound
    the scan. As in that rewriter, this local proof excludes observations of
    instruction addresses, timing, interrupts, retirement and debug state.
    """
    from hw.engine.asmscan import ABI, blocks
    from hw.engine.rewrite import check, finderCounts, lastWriter, match

    def transparent_blocks():
        segment = []
        for line in lines:
            if not line.isInstruction and line.stripped.startswith("."):
                yield from blocks(segment)
                segment = []
            else:
                segment.append(line)
        yield from blocks(segment)

    folds = []
    for block in transparent_blocks():
        for root, line in enumerate(block):
            if len(line.words) != 1:
                continue
            op, destination, intermediate, _, second = line.ops[0]
            if op != "addi" or not destination or not intermediate:
                continue
            first = lastWriter(block, root, intermediate)
            if first is None or len(block[first].words) != 1:
                continue
            op, _, source, _, first_imm = block[first].ops[0]
            if op != "addi" or not source:
                continue
            formula = f"addi(addi(in0,{first_imm}),{second})"
            immediate = combined_addi_immediate(formula)
            if immediate is None:
                continue
            members, inputs, reasons = match(parse_formula(formula), block, root)
            if reasons or finderCounts(block, members, inputs, root):
                continue
            position, reasons = check(block, members, inputs, root)
            if reasons:
                continue
            folds.append(AddiFold(formula, (block[first].number, line.number),
                                  block[position].number,
                                  f"addi {ABI[destination]}, {ABI[source]}, {immediate}"))
    return folds


def disjoint_addi_folds(folds) -> list[AddiFold]:
    """Accept nonintersecting closed spans in stock assembly source order."""
    keep = []
    previous_end = 0
    for fold in sorted(folds, key=lambda item: item.members[1]):
        first, last = fold.members
        if first > previous_end:
            keep.append(fold)
            previous_end = last
    return keep
