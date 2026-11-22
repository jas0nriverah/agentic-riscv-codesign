"""Exercise retained-input placement using RV32 words and the normal rewriter."""

import pytest

from hw.engine.asmscan import Line
from hw.engine.rewrite import rewrite


FORMULA = "add(srli(slli(in0,16),16),in1)"


def immediate(rd, rs1, imm, funct3=0):
    return (imm << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | 0x13


def add(rd, rs1, rs2):
    return (rs2 << 20) | (rs1 << 15) | (rd << 7) | 0x33


SHIFT_UP = immediate(12, 12, 16, 1)
SHIFT_DOWN = immediate(13, 12, 16, 5)
TOUCH_OUTPUT = immediate(10, 10, 1)
ROOT = add(10, 13, 14)
KILL_INTERMEDIATES = [immediate(12, 0, 0), immediate(13, 0, 0)]


def decide(words, *, retained=False, formulas=(FORMULA,), relocated=(), opaque=()):
    path = "test.s"
    lines = [Line(1, "example:")]
    for index, word in enumerate(words):
        source = "  .word 0x00000013" if index in opaque else "  instruction"
        line = Line(index + 2, "  .byte 0x13" if word is None else source)
        line.words = [word] if word is not None else []
        line.offset = 4 * index
        line.relocated = index in relocated
        lines.append(line)
    slots = [{"slot": i, "funct3": i, "formula": formula, "size": formula.count("(")}
             for i, formula in enumerate(formulas)]
    sites, _, _ = rewrite([path], {"slots": slots}, "", "", [], scanned={path: lines},
                          retained_input_root=retained)
    return sites


def test_root_uses_original_aliased_input_and_preserves_intervening_output_use():
    block = [SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES]
    assert decide(block)[0]["status"] == "skipped"
    [site] = decide(block, retained=True)
    assert site["status"] == "fused"
    assert site["placed_at"] == "root"
    assert site["placed_line"] == site["root_line"]
    assert site["fused"] == ".insn r 0x0b, 0, 2, a0, a2, a4"


def test_root_can_use_a_late_surviving_definition():
    block = [SHIFT_UP, immediate(14, 15, 7), SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES]
    assert decide(block)[0]["status"] == "skipped"
    assert decide(block, retained=True)[0]["placed_at"] == "root"


@pytest.mark.parametrize("words,relocated,reason", [
    ([SHIFT_UP, immediate(16, 12, 0), TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES],
     (), "is read"),
    ([SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, KILL_INTERMEDIATES[1]], (), "may be live"),
    ([SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, immediate(12, 0, 1), ROOT, *KILL_INTERMEDIATES],
     (), "not counted by the finder"),
    ([SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, add(10, 13, 12), *KILL_INTERMEDIATES],
     (), "no legal position"),
    ([SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, add(0, 13, 14), *KILL_INTERMEDIATES],
     (), "result goes to x0"),
    ([SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES],
     (0,), "filled in by the linker"),
    ([SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES],
     (3,), "no legal position"),
])
def test_retained_input_root_still_rejects_invalid_sites(words, relocated, reason):
    [site] = decide(words, retained=True, relocated=relocated)
    assert site["status"] == "skipped"
    assert reason in site["reasons"][0]


def test_branch_separates_members():
    branch = 0x00000463  # beq zero, zero, +8
    block = [SHIFT_UP, branch, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES]
    assert decide(block, retained=True) == []


@pytest.mark.parametrize("index", [1, 4, 6])
def test_opaque_words_block_retained_root_even_after_the_root(index):
    block = [SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES]
    block.insert(index, immediate(0, 0, 0))
    [site] = decide(block, retained=True, opaque=(index,))
    assert site["status"] == "skipped"


def test_four_raw_bytes_on_separate_source_lines_block_retained_root():
    block = [SHIFT_UP, TOUCH_OUTPUT, *([None] * 4), SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES]
    [site] = decide(block, retained=True)
    assert site["status"] == "skipped"


def test_earlier_fusion_cannot_rebind_a_later_retained_input():
    earlier = "addi(addi(in0,1),3)"
    block = [
        immediate(14, 15, 1), immediate(14, 14, 3),
        SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES,
    ]
    assert decide(block, retained=True)[0]["status"] == "fused"
    first, second = decide(block, retained=True, formulas=(earlier, FORMULA))
    assert first["status"] == "fused"
    assert second["status"] == "skipped"


def test_clash_is_not_accepted_as_retained_input_root():
    block = [SHIFT_UP, TOUCH_OUTPUT, SHIFT_DOWN, ROOT, *KILL_INTERMEDIATES]
    first, second = decide(block, retained=True, formulas=(FORMULA, FORMULA))
    assert first["status"] == "fused"
    assert second["status"] == "skipped"
    assert second["reasons"] == [f"overlaps a fused site of {FORMULA}"]


@pytest.mark.parametrize("first,placement", [
    (SHIFT_UP, "first member"),
    (immediate(17, 12, 16, 1), "root"),
])
def test_existing_success_is_unchanged(first, placement):
    shift_down = immediate(13, (first >> 7) & 31, 16, 5)
    block = [first, shift_down, ROOT, *KILL_INTERMEDIATES, immediate(17, 0, 0)]
    legacy = decide(block)
    assert legacy[0]["placed_at"] == placement
    assert decide(block, retained=True) == legacy
