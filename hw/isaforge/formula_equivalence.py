"""Prebuild equality of two-word RV32 formulas with explicit register bindings."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
from itertools import product
from pathlib import Path
import random
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal

from .features import Expression, IMMEDIATE_OPERATIONS, parse_formula
from .rtl import BOUNDARIES, MASK, evaluate_formula, generate_rtl

Binding = tuple[str, str]
PERMUTATIONS: tuple[Binding, ...] = (("in0", "in1"), ("in1", "in0"))
REGISTER_BINDINGS: tuple[Binding, ...] = PERMUTATIONS + tuple(
    binding for binding in product(("in0", "in1", "x0"), repeat=2)
    if binding not in PERMUTATIONS
)
_SAT_LOCK = Lock()
_COMMUTATIVE = frozenset(("add", "and", "or", "xor", "mul", "mulh", "mulhu"))
_IMMEDIATE_ALIASES = {op: op.removesuffix("i") for op in IMMEDIATE_OPERATIONS}
_IMMEDIATE_ALIASES["sltiu"] = "sltu"
_POLYNOMIAL_LIMIT = 64


@dataclass(frozen=True)
class Proof:
    status: Literal["equivalent", "different", "unknown"]
    method: str
    counterexample: tuple[int, int] | None = None


@dataclass(frozen=True)
class CoreMatch:
    core_id: str
    formula: str
    binding: Binding
    proof: str


@dataclass(frozen=True)
class MatchResult:
    matches: tuple[CoreMatch, ...]
    unknown: tuple[CoreMatch, ...]


def _vectors() -> tuple[tuple[int, int], ...]:
    rng = random.Random(20261122)
    singles = tuple(1 << bit for bit in range(32))
    return (
        tuple(product(BOUNDARIES, repeat=2))
        + tuple((value, rhs) for value in singles for rhs in (0, MASK, value))
        + tuple((lhs, value) for value in singles for lhs in (0, MASK))
        + tuple((rng.getrandbits(32), rng.getrandbits(32)) for _ in range(128))
    )


_VECTORS = _vectors()


def _validate_binding(binding: Binding) -> None:
    if binding not in REGISTER_BINDINGS:
        raise ValueError("binding must map physical in0 and in1 to in0, in1 or x0")


def _substitute(node: Expression, binding: Binding) -> Expression:
    if node.children:
        return Expression(node.value, tuple(_substitute(child, binding) for child in node.children))
    if isinstance(node.value, int):
        return node
    port = binding[0 if node.value == "in0" else 1]
    return Expression(0 if port == "x0" else port)


def _fingerprint(expression: Expression) -> bytes:
    digest = hashlib.sha256()
    for in0, in1 in _VECTORS:
        digest.update(evaluate_formula(expression, in0, in1).to_bytes(4, "little"))
    return digest.digest()


def _normalize(node: Expression) -> Expression:
    """Apply only bit-vector identities that preserve every output bit."""
    if not node.children:
        return Expression(node.value & MASK) if isinstance(node.value, int) else node
    op = _IMMEDIATE_ALIASES.get(node.value, node.value)
    args = tuple(_normalize(child) for child in node.children)
    if op in ("sll", "srl", "sra") and isinstance(args[1].value, int):
        args = (args[0], Expression(args[1].value & 31))
    if all(isinstance(arg.value, int) for arg in args):
        return Expression(evaluate_formula(Expression(op, args), 0, 0))
    if op in _COMMUTATIVE:
        args = tuple(sorted(args, key=Expression.canonical))
    return Expression(op, args)


def _polynomial(node: Expression) -> dict[tuple[int, int], int] | None:
    """Recognize ring polynomials modulo 2**32, with bounded expansion."""
    if isinstance(node.value, int):
        return {(0, 0): node.value} if node.value else {}
    if not node.children:
        return {(1, 0) if node.value == "in0" else (0, 1): 1}
    op = node.value
    if op not in ("add", "sub", "mul", "sll"):
        return None
    left, right = node.children
    a = _polynomial(left)
    if a is None:
        return None
    if op == "sll":
        if not isinstance(right.value, int):
            return None
        return {term: scaled for term, value in a.items() if (scaled := (value << right.value) & MASK)}
    b = _polynomial(right)
    if b is None:
        return None
    coefficients = Counter()
    if op == "mul":
        if len(a) * len(b) > _POLYNOMIAL_LIMIT:
            return None
        for (i, j), x in a.items():
            for (k, l), y in b.items():
                coefficients[i + k, j + l] += x * y
    else:
        coefficients.update(a)
        if op == "add":
            coefficients.update(b)
        else:
            coefficients.subtract(b)
    if len(coefficients) > _POLYNOMIAL_LIMIT:
        return None
    return {term: reduced for term, value in coefficients.items() if (reduced := value & MASK)}


def _formal_proof(logical: Expression, physical: Expression, yosys: str | Path | None,
                  timeout: int) -> Proof:
    left, right = _normalize(logical), _normalize(physical)
    if left == right:
        return Proof("equivalent", "rv32-structural")
    polynomial = _polynomial(left)
    if polynomial is not None and polynomial == _polynomial(right):
        return Proof("equivalent", "rv32-modular-polynomial")
    if yosys is None:
        return Proof("unknown", "yosys-unavailable")
    executable = shutil.which(yosys)
    if executable is None:
        raise FileNotFoundError(f"Yosys executable not found: {yosys}")

    miter = (
        "module miter(input [31:0] in0, in1, output equal);\n"
        "wire [31:0] logical_result, physical_result;\n"
        "logical_formula a(in0, in1, logical_result);\n"
        "physical_formula b(in0, in1, physical_result);\n"
        "assign equal = logical_result == physical_result;\n"
        "endmodule\n"
    )
    miter += generate_rtl(logical.canonical(), "logical_formula")
    miter += generate_rtl(physical.canonical(), "physical_formula")
    script = (
        "read_verilog miter.v; prep -top miter -flatten; "
        f"sat -timeout {timeout} -prove equal 1"
    )
    with _SAT_LOCK, TemporaryDirectory(prefix="isaforge-formula-proof-") as directory:
        (Path(directory) / "miter.v").write_text(miter)
        try:
            result = subprocess.run(
                [str(Path(executable).absolute()), "-Q", "-T", "-p", script], cwd=directory,
                capture_output=True, text=True, timeout=timeout + 2, check=True,
            )
        except subprocess.TimeoutExpired:
            return Proof("unknown", "yosys-timeout")

    if "SAT proof finished - no model found: SUCCESS!" in result.stdout:
        return Proof("equivalent", "yosys-sat")
    if "SAT proof finished - model found: FAIL!" in result.stdout:
        return Proof("different", "yosys-sat")
    if "Interrupted SAT solver: TIMEOUT!" in result.stdout:
        return Proof("unknown", "yosys-timeout")
    raise RuntimeError("Yosys SAT did not report a proof result")


def _validate_timeout(timeout: int) -> None:
    if type(timeout) is not int or timeout < 1:
        raise ValueError("timeout must be a positive integer number of seconds")


def prove_equivalence(logical_formula: str, physical_formula: str,
                      binding: Binding = PERMUTATIONS[0], *,
                      yosys: str | Path | None = None, timeout: int = 5) -> Proof:
    """Compare a logical formula with the physical formula using the given binding."""
    _validate_timeout(timeout)
    _validate_binding(binding)
    logical = parse_formula(logical_formula)
    physical = _substitute(parse_formula(physical_formula), binding)
    for inputs in _VECTORS:
        if evaluate_formula(logical, *inputs) != evaluate_formula(physical, *inputs):
            return Proof("different", "rv32-counterexample", inputs)
    return _formal_proof(logical, physical, yosys, timeout)


class FormulaMatcher:
    """Index physical core formulas and prove each surviving query/binding pair."""

    def __init__(self, cores: Mapping[str, str], *, yosys: str | Path | None = None,
                 timeout: int = 5, bindings: Iterable[Binding] = PERMUTATIONS):
        _validate_timeout(timeout)
        bindings = tuple(dict.fromkeys(bindings))
        for binding in bindings:
            _validate_binding(binding)
        self._yosys = yosys
        self._timeout = timeout
        self._index: dict[bytes, list[tuple[str, str, Binding, Expression]]] = defaultdict(list)
        self._proofs: dict[tuple[Expression, Expression], Proof] = {}
        fingerprints: dict[Expression, bytes] = {}
        for core_id, formula in sorted(cores.items()):
            expression = parse_formula(formula)
            for binding in bindings:
                physical = _substitute(expression, binding)
                if physical not in fingerprints:
                    fingerprints[physical] = _fingerprint(physical)
                self._index[fingerprints[physical]].append((core_id, formula, binding, physical))

    def match(self, formula: str) -> MatchResult:
        logical = parse_formula(formula)
        matches, unknown = [], []
        for core_id, physical_formula, binding, physical in self._index.get(_fingerprint(logical), ()):
            key = logical, physical
            if key not in self._proofs:
                self._proofs[key] = _formal_proof(logical, physical, self._yosys, self._timeout)
            proof = self._proofs[key]
            record = CoreMatch(core_id, physical_formula, binding, proof.method)
            if proof.status == "equivalent":
                matches.append(record)
            elif proof.status == "unknown":
                unknown.append(record)
        return MatchResult(tuple(matches), tuple(unknown))
