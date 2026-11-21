"""Formula and matched-site checks for direct-input software alternatives."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .area_model_v2 import _symbols
from .features import Expression, parse_formula
from .structural_features_v4 import _normalize


def direct_input(formula: str) -> str | None:
    """Prove full-word equality to one input under the decoded RV32 grammar.

    Values are unconstrained 32-bit words. The grammar uses decoded immediates,
    shift amounts modulo 32, and modulo-2**32 arithmetic. The existing sound
    normalization and bit symbols can prove equality without a sample trace.
    A missing result means those rules could not prove a projection.
    """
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
