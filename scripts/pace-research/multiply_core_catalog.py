"""Prove which archived singleton operand bindings implement a unary RV32 product."""

import csv
from functools import cache
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.engine.cycle_cost import instruction_cycles
from hw.engine.route_gate import feasible_score, read_stock_baseline
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import MASK

SWEEP = ROOT / "hw/engine/results/sweep-top10-placeable.csv"
STOCK = ROOT / "hw/results/baseline.csv"


def linear(node, ports):
    """Return (a,b) proving a*x+b mod 2**32, or None for an unsupported expression."""
    if not node.children:
        if isinstance(node.value, int):
            return 0, node.value & MASK
        return int(ports[node.value] == "x"), 0
    operands = [linear(child, ports) for child in node.children]
    if any(term is None for term in operands):
        return None
    a, b = operands[0]
    if node.value == "lui":
        return a, b
    c, d = operands[1]
    op = node.value
    if op in ("add", "addi"):
        return (a + c) & MASK, (b + d) & MASK
    if op == "sub":
        return (a - c) & MASK, (b - d) & MASK
    if op == "mul" and (a * c) & MASK == 0:
        return (a * d + b * c) & MASK, (b * d) & MASK
    if op in ("slli", "sll") and c == 0:
        return (a << (d & 31)) & MASK, (b << (d & 31)) & MASK
    return None


@cache
def short_stock_products():
    """Enumerate stock sequences of at most two RV32I add/sub/slli instructions.

    The first may write a temporary distinct from the input. This is a cost
    comparison, not a code patch or a proof that a register is available.
    """
    best = {}

    def operations(values):
        for name, coefficient in values.items():
            for other, rhs in values.items():
                for op, result in (("add", coefficient + rhs), ("sub", coefficient - rhs)):
                    yield result & MASK, f"{op} {name},{other}", alu_cycles
            if name != "zero":
                for shift in range(1, 32):
                    yield (coefficient << shift) & MASK, f"slli {name},{shift}", shift_cycles[shift]

    alu_cycles = instruction_cycles(parse_formula("add(in0,in1)"))
    shift_cycles = {n: instruction_cycles(parse_formula(f"slli(in0,{n})")) for n in range(1, 32)}
    inputs = {"x": 1, "zero": 0}

    def record(coefficient, cycles, steps):
        candidate = cycles, len(steps), steps
        if coefficient not in best or candidate < best[coefficient]:
            best[coefficient] = candidate

    for coefficient, first, cost in operations(inputs):
        record(coefficient, cost, (first,))
        for product, second, more in operations({**inputs, "t": coefficient}):
            if "t" in second.split(" ", 1)[1]:
                record(product, cost + more, (first, second))
    return best


def main():
    with SWEEP.open() as stream:
        sweep = list(csv.DictReader(stream))
    products = {}
    for formula in sorted({row["formula"] for row in sweep}):
        rows = [r for r in sweep if r["formula"] == formula]
        core, = {Path(r["build"]).name for r in rows}
        assert core == hashlib.sha256(json.dumps([formula]).encode()).hexdigest()[:12]
        receipt = json.loads((SWEEP.parent / "builds" / f"{core}.json").read_text())
        slot, = receipt["slots"]
        assert receipt["id"] == core and slot["formula"] == formula and receipt["priority"] == [formula]
        for r in rows:
            assert feasible_score(receipt, read_stock_baseline(STOCK, r["program"]),
                                  r["program"], int(r["lut_delta"])) == max(1, float(r["speedup"]))
        node = parse_formula(formula)
        bindings = {}
        for in0, in1 in (("x", "zero"), ("zero", "x"), ("x", "x")):
            if any(port not in slot["inputs"] and source == "x" for port, source in (("in0", in0), ("in1", in1))):
                continue
            result = linear(node, dict(in0=in0, in1=in1))
            if result is None or result[1] or result[0] in (0, 1):
                continue
            bindings.setdefault(result[0], []).append([in0, in1])
        for constant, ports in bindings.items():
            short = short_stock_products().get(constant)
            entry = products.setdefault(str(constant), dict(
                constant=constant, short_stock=None if short is None else
                dict(cycles=short[0], operations=short[2], cycles_over_five_cycle_custom=short[0] - 5),
                cores=[]))
            entry["cores"].append(dict(core=core, formula=formula, rs1_rs2=ports,
                                       source_programs=sorted(r["program"] for r in rows),
                                       integrated_delta=receipt["luts"]["delta"],
                                       archived_median_mhz=receipt["fmax_mhz"]["median"]))
    return dict(
        scope="Retrospective verified hardware on original matched PicoRV32. Each port binds only the variable "
              "or x0. Constant result and identity excluded. Arithmetic proof uses the ring of 32-bit integers; "
              "unsupported operators abstain. Areas and clocks describe those original physical cores. "
              "Short stock alternatives assume a temporary when necessary and are modeled straight-line costs. "
              "A new program still requires verified placement, outputs, cycles and matched clock.",
        sweep_sha256=hashlib.sha256(SWEEP.read_bytes()).hexdigest(), archive_members=len(sweep),
        archive_cores=len({r["build"] for r in sweep}),
        products={k: products[k] for k in sorted(products, key=int)})


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, allow_nan=False))
