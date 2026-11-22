import os
import shutil

import pytest

from hw.isaforge.formula_equivalence import (
    FormulaMatcher,
    REGISTER_BINDINGS,
    prove_equivalence,
)


def test_matches_report_original_core_id_and_operand_permutation():
    matcher = FormulaMatcher({
        "routed-sub": "sub(in0,in1)",
        "routed-other": "sub(in1,in0)",
        "unrelated": "add(in0,in1)",
    })
    result = matcher.match("sub(in1,in0)")
    assert [(match.core_id, match.formula, match.binding) for match in result.matches] == [
        ("routed-other", "sub(in1,in0)", ("in0", "in1")),
        ("routed-sub", "sub(in0,in1)", ("in1", "in0")),
    ]
    assert not result.unknown


def test_modular_polynomial_proves_zero_and_tied_bindings():
    logical = "slli(in0,1)"
    matcher = FormulaMatcher({
        "add": "add(in0,in1)",
        "shift": "sll(in1,33)",
        "multiply": "mul(in0,2)",
    }, bindings=REGISTER_BINDINGS)
    result = matcher.match(logical)
    assert not result.unknown
    assert {(match.core_id, match.binding, match.proof) for match in result.matches} == {
        ("add", ("in0", "in0"), "rv32-modular-polynomial"),
        ("shift", ("in1", "in0"), "rv32-structural"),
        ("shift", ("in0", "in0"), "rv32-structural"),
        ("shift", ("x0", "in0"), "rv32-structural"),
        ("multiply", ("in0", "in1"), "rv32-modular-polynomial"),
        ("multiply", ("in0", "in0"), "rv32-modular-polynomial"),
        ("multiply", ("in0", "x0"), "rv32-modular-polynomial"),
    }
    assert prove_equivalence("sub(in0,in1)", "addi(in0,0)", ("in0", "x0")).status == "different"
    assert prove_equivalence("addi(in0,0)", "sub(in0,in1)", ("in0", "x0")).status == "equivalent"


def test_unsigned_immediate_and_signed_high_multiply_use_rv32_semantics():
    assert prove_equivalence("sltiu(in0,-1)", "sltu(in0,4294967295)").method == "rv32-structural"
    assert prove_equivalence("mulh(in0,in1)", "mulh(in1,in0)").status == "equivalent"
    mismatch = prove_equivalence("mulhsu(in0,in1)", "mulhsu(in1,in0)")
    assert mismatch.status == "different"
    assert mismatch.counterexample is not None


_COLLISION = "and(sltu(123456788,in0),sltu(in0,123456790))"


def test_sample_collision_requires_an_exact_proof():
    matcher = FormulaMatcher({"collision": _COLLISION})
    result = matcher.match("lui(0)")
    assert not result.matches
    assert {match.proof for match in result.unknown} == {"yosys-unavailable"}


@pytest.mark.skipif(not shutil.which(os.getenv("ISAFORGE_TEST_YOSYS", "yosys")),
                    reason="Yosys is required to test the SAT fallback")
def test_yosys_proves_equivalence_and_rejects_sample_collision():
    yosys = os.getenv("ISAFORGE_TEST_YOSYS", "yosys")
    matcher = FormulaMatcher({"collision": _COLLISION, "xor": "xor(in0,in1)"}, yosys=yosys)
    result = matcher.match("xor(and(in0,in1),or(in0,in1))")
    assert {(match.core_id, match.binding, match.proof) for match in result.matches} == {
        ("xor", ("in0", "in1"), "yosys-sat"),
        ("xor", ("in1", "in0"), "yosys-sat"),
    }
    assert not result.unknown
    result = matcher.match("lui(0)")
    assert result.matches == result.unknown == ()
    assert prove_equivalence("lui(0)", _COLLISION, yosys=yosys).method == "yosys-sat"
