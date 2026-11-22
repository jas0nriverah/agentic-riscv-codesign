"""Static loop-invariant operand checks for the CRC32 replacement."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from invariant_multiply import BASE, CONST, RET, compare_logs, guard_entry, prove

START = BASE + 0x100
HEADER = START + 12
LATCH = START + 24
END = START + 36


def addi(rd, rs1, imm):
    return ((imm & 0xfff) << 20) | (rs1 << 15) | (rd << 7) | 0x13


def mul(rd, rs1, rs2):
    return 0x02000033 | (rs2 << 20) | (rs1 << 15) | (rd << 7)


def bne(rs1, offset):
    imm = offset & 0x1fff
    return ((imm & 0x1000) << 19) | ((imm & 0x7e0) << 20) | (rs1 << 15) | 0x1063 \
        | ((imm & 0x1e) << 7) | ((imm & 0x800) >> 4)


def leaf():
    payload = [
        0x41c658b7,           # lui a7,0x41c65
        addi(12, 0, 7),       # unrelated register and write between definitions
        addi(17, 17, -403),
        mul(15, 15, 17),
        addi(15, 15, 11),     # live aliased multiply result
        addi(12, 12, -1),
        bne(12, HEADER - LATCH),
        addi(10, 17, 0),      # the original constant remains observable after the loop
        RET,
    ]
    return {START + 4 * i: word for i, word in enumerate(payload)}


def test_alias_and_commuted_sources_preserve_same_binding():
    for sources in [(15, 17), (17, 15)]:
        words = leaf()
        words[HEADER] = mul(15, *sources)
        proof = prove(words, START, END, CONST)
        assert proof["multiply_pc"] == HEADER
        assert proof["rd"] == proof["variable_reg"] == 15
        assert proof["constant_reg"] == 17
        assert proof["constant_writers"] == [START, START + 8]


@pytest.mark.parametrize("changes,diagnostic", [
    ({START + 8: addi(17, 17, -402)}, "unique preserved"),
    ({START + 8: addi(17, 16, -403)}, "unique preserved"),
    ({HEADER + 4: addi(17, 17, 1)}, "unique preserved"),
    ({HEADER: mul(17, 15, 17)}, "unique preserved"),
    ({HEADER: mul(0, 15, 17)}, "aliases"),
    ({HEADER: mul(15, 17, 17)}, "aliases"),
    ({HEADER: mul(15, 15, 17) | 0x1000}, "one scalar"),
    ({HEADER + 4: 0xffffffff}, "straight-line"),
    ({HEADER + 4: 0x004000ef}, "straight-line"),
    ({HEADER + 4: bne(12, -4)}, "one branch"),
    ({HEADER + 4: addi(1, 0, 0)}, "leaf"),
    ({LATCH: bne(12, 4)}, "backedge"),
    ({START - 8: bne(12, HEADER - START + 8)}, "interior"),
    ({START - 8: 0x00058067}, "computed transfer"),
    ({START - 4: addi(3, 0, 0)}, "fall through"),
])
def test_declines_unsound_static_proofs(changes, diagnostic):
    with pytest.raises(ValueError, match=diagnostic):
        prove({**leaf(), **changes}, START, END, CONST)


def test_rejects_external_branch_into_authenticated_dispatch():
    dispatch = START + 64
    words = {**leaf(), dispatch: addi(1, 1, 0), dispatch + 4: RET,
             START - 8: bne(12, dispatch + 4 - (START - 8))}
    with pytest.raises(ValueError, match="interior"):
        guard_entry(words, dispatch, dispatch + 8, {})


def test_commits_missing_from_both_logs_conflict_with_retire_marker_spacing(tmp_path):
    start = "core   0: 3 0x80000070 (0xc0202773) x14 0x00000010\n"
    between = "core   0: 3 0x80000074 (0x00000013)\n"
    stop = "core   0: 3 0x80000080 (0xc0202773) x14 0x00000012\n"
    a, b = tmp_path / "stock.log", tmp_path / "changed.log"
    for path in (a, b):
        path.write_text(start + between + stop)
    proof = {"multiply_pc": HEADER, "rd": 15, "variable_reg": 15, "constant_reg": 17}
    assert compare_logs(a, b, proof, 0, 0, 0, 2)["retire_marker_commit_indices"] == [1, 3]
    for path in (a, b):
        path.write_text(start + stop)
    with pytest.raises(ValueError, match="retire window"):
        compare_logs(a, b, proof, 0, 0, 0, 2)
