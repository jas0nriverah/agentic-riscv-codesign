from hashlib import sha256
from struct import pack

import pytest

from hw.engine.find_signed16_multiply import CUSTOM, DECODE_MASK, FORMULA, SCHEMA, analyze
from hw.engine.stock_sites import patch_image
from test_find_invariant_multiply import BASE, LEAF, RET, elf_image, roi

LH = 0x00029503  # lh x10, 0(x5)
LB = 0x00030583  # lb x11, 0(x6)
MUL = 0x02b50533  # mul x10,x10,x11


def test_signed16_patch_preserves_both_register_operands_and_roi():
    elf = elf_image(body=(LH, LB, MUL, RET))
    pcs = roi(BASE, LEAF, LEAF + 4, LEAF + 8, LEAF + 12, BASE + 4)
    stock, receipt = analyze(elf, pcs, "example")
    assert receipt["schema"] == SCHEMA and receipt["timed_mul_executions"] == 1
    site, = receipt["sites"]
    assert [(r["register"], r["signed_bits"]) for r in site["operands"]] == [(10, 16), (11, 8)]
    assert site["runs"] == 1 and site["custom_word"] == MUL & ~DECODE_MASK | CUSTOM
    candidate = patch_image(stock.flat, -stock.flat_base, [site], FORMULA)
    pos = LEAF + 8 - BASE
    assert candidate == stock.flat[:pos] + pack("<I", site["custom_word"]) + stock.flat[pos + 4:]
    assert sha256(candidate).hexdigest() == receipt["patched_flat_sha256_by_formula"][FORMULA]


@pytest.mark.parametrize("replacement", [0xc0202573, 0x0002a503, 0x0002d503])
def test_csr_word_load_and_unsigned_halfword_erase_signed_proof(replacement):
    elf = elf_image(body=(LH, LB, replacement, MUL, RET))
    _, receipt = analyze(elf, roi(LEAF, LEAF + 4, LEAF + 8, LEAF + 12), "example")
    assert receipt["sites"] == [] and receipt["timed_mul_executions"] == 1


def test_static_uncertainty_or_zero_runs_prevents_patch():
    _, unsupported = analyze(elf_image(body=(LH, LB, MUL, 0x00058067, RET)), roi(LEAF + 8), "example")
    assert "unsupported_control_flow" in unsupported and unsupported["sites"] == []
    _, untimed = analyze(elf_image(body=(LH, LB, MUL, RET)), roi(BASE, LEAF), "example")
    assert untimed["timed_mul_executions"] == 0 and untimed["patched_flat_sha256_by_formula"] == {}
