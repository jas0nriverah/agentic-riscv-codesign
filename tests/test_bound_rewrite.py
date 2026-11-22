"""Exercise proved physical bindings through normal RV32 assembly placement."""

import pytest

from hw.engine.asmscan import Line
from hw.engine.bound_rewrite import rewrite_bound


def r_word(rd, rs1, rs2, funct3=0, funct7=0):
    return funct7 << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12 | rd << 7 | 0x33


def run(words, physical, targets):
    path = "test.s"
    lines = [Line(1, "example:")]
    for number, word in enumerate(words, 2):
        line = Line(number, "    instruction")
        line.words = [word]
        lines.append(line)
    manifest = {"slots": [{"slot": 0, "funct3": 0, "funct7": 2, "formula": physical}]}
    return rewrite_bound([path], manifest, targets, "", "", [], scanned={path: lines})


def test_swap_preserves_destination_alias():
    sites, edits, _ = run([r_word(10, 10, 11, funct7=32)], "sub(in1,in0)", [
        {"formula": "sub(in0,in1)", "size": 1, "binding": ["in1", "in0"]},
    ])
    [site] = sites
    assert edits["test.s"] == sites
    assert site["placed_line"] == site["root_line"] == 2
    assert site["lines"] == [2]
    assert site["fused"] == ".insn r 0x0b, 0, 2, a0, a1, a0"
    assert site["physical_binding"] == ["in1", "in0"]
    assert site["physical_formula"] == "sub(in1,in0)"
    assert site["proof_method"]


def test_one_slot_covers_identity_x0_and_tied_targets():
    sites, _, _ = run([r_word(10, 10, 11), r_word(10, 10, 0), r_word(10, 10, 10)],
                      "add(in0,in1)", [
                          {"formula": "add(in0,in1)", "size": 1},
                          {"formula": "add(in0,0)", "size": 1},
                          {"formula": "add(in0,in0)", "size": 1, "binding": ["in0", "in0"]},
                      ])
    assert [site["placed_line"] for site in sites] == [2, 3, 4]
    assert [site["fused"] for site in sites] == [
        ".insn r 0x0b, 0, 2, a0, a0, a1",
        ".insn r 0x0b, 0, 2, a0, a0, zero",
        ".insn r 0x0b, 0, 2, a0, a0, a0",
    ]
    assert sites[1]["physical_binding"] == ["in0", "x0"]


def test_unproved_binding_fails_closed():
    with pytest.raises(ValueError, match="is (different|unknown)"):
        run([r_word(10, 10, 11, funct7=32)], "sub(in1,in0)", [
            {"formula": "sub(in0,in1)", "size": 1},
        ])


def test_manifest_rejects_a_different_physical_core_id():
    manifest = {"id": "bad-core", "slots": [
        {"slot": 0, "funct3": 0, "funct7": 2, "formula": "add(in0,in1)"}
    ]}
    with pytest.raises(ValueError, match="physical manifest ID"):
        rewrite_bound([], manifest, [], "", "", [])


@pytest.mark.parametrize("long_first", [False, True])
def test_overlapping_targets_keep_normal_rewrite_priority(long_first):
    short = {"formula": "add(in0,in1)", "size": 1}
    long = {"formula": "add(add(in0,in1),0)", "size": 2}
    targets = [long, short] if long_first else [short, long]
    sites, _, _ = run([r_word(12, 10, 11), r_word(12, 12, 0)], short["formula"], targets)
    fused, skipped = sites
    assert fused["formula"] == targets[0]["formula"]
    assert fused["lines"] == ([2, 3] if long_first else [2])
    assert fused["fused"] == ".insn r 0x0b, 0, 2, a2, a0, a1"
    assert skipped["status"] == "skipped"
    assert skipped["reasons"] == ["overlaps a fused site of " + fused["formula"]]
