"""Check early source capture through the bound rewriter and assembly emitter."""

import pytest

from hw.engine.asmscan import Line
from hw.engine.bound_rewrite import rewrite_bound
from hw.engine.rewrite import write


FORMULA = "add(srli(in0,31),slli(in1,1))"


def immediate(rd, rs1, amount, funct3=0):
    return amount << 20 | rs1 << 15 | funct3 << 12 | rd << 7 | 0x13


def register(rd, rs1, rs2):
    return rs2 << 20 | rs1 << 15 | rd << 7 | 0x33


FIRST = ("srli a1,a5,31", immediate(11, 15, 31, 5))
SECOND = ("slli a4,a3,1", immediate(14, 13, 1, 1))
CLOBBER = ("slli a5,a5,1", immediate(15, 15, 1, 1))
ROOT = ("add a4,a1,a4", register(14, 11, 14))
KILL = ("slli a1,a6,1", immediate(11, 16, 1, 1))
READ_DESTINATION = ("addi a0,a4,1", immediate(10, 14, 1))
WRITE_DESTINATION = ("addi a4,a0,1", immediate(14, 10, 1))
READ_TEMPORARY = ("addi a0,a1,1", immediate(10, 11, 1))


def run(tmp_path, instructions, **options):
    path = str(tmp_path / "example.s")
    lines = [Line(1, "example:")]
    for number, (asm, word) in enumerate(instructions, 2):
        line = Line(number, asm)
        if asm.startswith(".byte"):
            line.offset = 4 * (number - 2)
        if word is not None:
            line.words = [word]
        lines.append(line)
    with open(path, "w") as stream:
        stream.write("\n".join(line.text for line in lines) + "\n")
    manifest = {"slots": [{"slot": 0, "funct3": 0, "funct7": 2, "formula": FORMULA}]}
    sites, edits, _ = rewrite_bound([path], manifest, [{"formula": FORMULA, "size": 3}],
                                    "", "", [], scanned={path: lines}, **options)
    write(path, tmp_path, edits)
    return sites, (tmp_path / "example.fused.s").read_text()


@pytest.mark.parametrize("options", [{}, {"retained_input_root": True}])
def test_surviving_input_overwrite_requires_early_capture_opt_in(tmp_path, options):
    instructions = [FIRST, SECOND, CLOBBER, ROOT, KILL]
    [site], emitted = run(tmp_path, instructions, **options)
    assert site["status"] == "skipped"
    assert emitted.splitlines() == ["example:", *(asm for asm, _ in instructions)]


def test_early_capture_keeps_independent_instructions_in_order(tmp_path):
    survivor = ("srli a0,a3,31", immediate(10, 13, 31, 5))
    [site], emitted = run(tmp_path, [FIRST, survivor, SECOND, CLOBBER, ROOT, KILL],
                          early_input_capture=True)
    assert site["status"] == "fused"
    assert site["early_input_capture"] is True
    assert site["placed_line"] == 2
    assert site["root_line"] == 6
    assert site["lines"] == [2, 4, 6]
    assert [line.split("#")[0].strip() for line in emitted.splitlines()] == [
        "example:",
        ".insn r 0x0b, 0, 2, a4, a5, a3",
        survivor[0],
        CLOBBER[0],
        KILL[0],
    ]


@pytest.mark.parametrize("instructions", [
    [FIRST, READ_DESTINATION, SECOND, CLOBBER, ROOT, KILL],
    [FIRST, SECOND, READ_DESTINATION, CLOBBER, ROOT, KILL],
    [FIRST, WRITE_DESTINATION, SECOND, CLOBBER, ROOT, KILL],
    [FIRST, SECOND, CLOBBER, ROOT, READ_TEMPORARY, KILL],
    [FIRST, ("addi a3,a3,1", immediate(13, 13, 1)), SECOND, CLOBBER, ROOT, KILL],
    [FIRST, SECOND, CLOBBER, ROOT],
], ids=["old-destination-read", "shift-result-read", "destination-write", "temporary-read",
        "late-input-definition", "live-out-temporary"])
def test_early_capture_rejects_changes_to_live_values(tmp_path, instructions):
    [site], emitted = run(tmp_path, instructions, early_input_capture=True)
    assert site["status"] == "skipped"
    assert emitted.splitlines() == ["example:", *(asm for asm, _ in instructions)]


@pytest.mark.parametrize("barrier", [
    ("ebreak", 0x00100073),
    (".byte 0x73", None),
    ("again: addi a0,a0,1", immediate(10, 10, 1)),
    (".set again,.", None),
], ids=["trap", "opaque-bytes", "inline-label", "location-alias"])
def test_early_capture_cannot_cross_instruction_barriers(tmp_path, barrier):
    instructions = [FIRST, barrier, SECOND, CLOBBER, ROOT, KILL]
    [site], emitted = run(tmp_path, instructions, early_input_capture=True)
    assert site["status"] == "skipped"
    assert emitted.splitlines() == ["example:", *(asm for asm, _ in instructions)]


def test_trap_after_root_can_observe_deleted_temporary(tmp_path):
    instructions = [FIRST, SECOND, CLOBBER, ROOT, ("ecall", 0x00000073), KILL]
    [site], emitted = run(tmp_path, instructions, early_input_capture=True)
    assert site["status"] == "skipped"
    assert emitted.splitlines() == ["example:", *(asm for asm, _ in instructions)]
