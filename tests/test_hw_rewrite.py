"""Placement checks for the hardware track's assembly rewriter."""
from pathlib import Path
import importlib.util
import sys

ENGINE = Path(__file__).resolve().parents[1] / "hw" / "engine"
sys.path.insert(0, str(ENGINE))
spec = importlib.util.spec_from_file_location("hw_rewrite", ENGINE / "rewrite.py")
rewrite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rewrite)

A0, A1, A4, A5 = 10, 11, 14, 15


class Line:
    def __init__(self, number, op, rd=0, rs1=0, rs2=0, imm=None):
        self.number, self.words, self.relocated = number, [0], False
        self.ops = [(op, rd, rs1, rs2, imm)]
        self.stripped = op

    def reads(self):
        return {r for r in self.ops[0][2:4] if r}

    def writes(self):
        return {self.ops[0][1]} if self.ops[0][1] else set()


def place(formula, block, root):
    members, inputs, reasons = rewrite.match(rewrite.parse_formula(formula), block, root)
    assert reasons == []
    return rewrite.check(block, members, inputs, root)


def test_member_overwriting_an_input_still_fuses_at_the_root():
    # rand_beebs in crc32 and wikisort: mul writes a0 before the root add reads the next input
    block = [Line(0, "lw", A0, A4, imm=0),
             Line(1, "lui", A5, imm=1103515648),
             Line(2, "addi", A5, A5, imm=-403),
             Line(3, "mul", A0, A0, A5),
             Line(4, "lui", A5, imm=12288),
             Line(5, "addi", A5, A5, imm=57),
             Line(6, "add", A0, A0, A5),
             Line(7, "slli", A0, A0, imm=1)]
    assert place("add(mul(in0,addi(lui(1103515648),-403)),in1)", block, 6) == (6, [])


def test_other_line_overwriting_an_input_moves_to_the_first_member():
    block = [Line(0, "slli", A5, A1, imm=1),
             Line(1, "addi", A1, A1, imm=4),
             Line(2, "add", A0, A0, A5),
             Line(3, "addi", A5, 0, imm=0)]
    assert place("add(in0,slli(in1,1))", block, 2) == (0, [])


def test_other_line_overwriting_an_input_and_reading_the_result_is_refused():
    block = [Line(0, "slli", A5, A1, imm=1),
             Line(1, "addi", A1, A0, imm=4),
             Line(2, "add", A0, A0, A5),
             Line(3, "addi", A5, 0, imm=0)]
    position, reasons = place("add(in0,slli(in1,1))", block, 2)
    assert position is None and reasons[0].startswith("no legal position")
