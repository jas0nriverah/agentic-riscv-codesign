"""Exercise the width proof's transfer rules, joins and EDN replay."""

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))

from narrow_multiply_sites import ROOT, SOFTWARE, prove, replay

BASE = 0x80000000
RET = 0x00008067
JR_A1 = 0x00058067
JAL_RA_12 = 0x00C000EF
BNE_8 = 0x00001463


def immediate(opcode, funct3, rd, rs1, imm):
    return ((imm & 0xFFF) << 20) | rs1 << 15 | funct3 << 12 | rd << 7 | opcode


def load(funct3, rd):
    return immediate(0x03, funct3, rd, 2, 0)


def mul(rs1, rs2):
    return 0x02000533 | rs2 << 20 | rs1 << 15


def analyze(*instructions, entries=(), indirect_targets=None):
    words = {BASE + 4 * i: instruction for i, instruction in enumerate(instructions)}
    return prove(words, entry_points=entries, indirect_targets=indirect_targets)


def operand_widths(site):
    return [(operand["signed_bits"], operand["unsigned_bits"]) for operand in site["operands"]]


class WidthProofTests(unittest.TestCase):
    def test_architectural_load_widths(self):
        result = analyze(load(0, 5), load(4, 6), mul(5, 6),
                         load(1, 5), load(5, 6), mul(5, 6), RET)
        short, half = result["sites"]
        self.assertTrue(short["signed16_pair"])
        self.assertEqual(operand_widths(short), [(8, 32), (9, 8)])
        self.assertFalse(half["signed16_pair"])
        self.assertEqual(operand_widths(half), [(16, 32), (17, 16)])

    def test_mask_shift_and_exact_immediates(self):
        mask = immediate(0x13, 7, 5, 5, 2047)
        shl = immediate(0x13, 1, 6, 6, 16)
        sra = immediate(0x13, 5, 6, 6, 0x410)
        srli = immediate(0x13, 5, 7, 7, 17)
        addi = immediate(0x13, 0, 5, 0, -1)
        result = analyze(mask, shl, sra, mul(5, 6), srli, addi, mul(5, 7), RET)
        self.assertEqual(operand_widths(result["sites"][0]), [(12, 11), (16, 32)])
        self.assertEqual(operand_widths(result["sites"][1]), [(1, 32), (16, 15)])
        self.assertTrue(all(site["signed16_pair"] for site in result["sites"]))

    def test_join_includes_both_paths_and_each_declared_entry(self):
        for funct3, expected in ((0, True), (2, False)):
            with self.subTest(funct3=funct3):
                instructions = (load(1, 5), BNE_8, load(funct3, 5), mul(5, 5), RET)
                site, = analyze(*instructions)["sites"]
                self.assertEqual(site["signed16_pair"], expected)
                self.assertEqual([writer["pc"] for writer in site["operands"][0]["last_writers"]],
                                 [BASE, BASE + 8])
                entry_site, = analyze(*instructions, entries=iter([BASE + 12]))["sites"]
                self.assertFalse(entry_site["signed16_pair"])

    def test_loop_back_edge_invalidates_initial_narrow_width(self):
        # The first trip is narrow. The full load before the backward branch
        # overwrites x5 on subsequent trips.
        site, = analyze(load(1, 5), mul(5, 5), load(2, 5), 0xFE001CE3, RET)["sites"]
        self.assertFalse(site["signed16_pair"])

    def test_calls_havoc_registers_and_x0_is_immutable(self):
        overwrite_x0 = immediate(0x13, 0, 0, 0, 7)
        result = analyze(load(1, 5), JAL_RA_12, mul(5, 0), RET, overwrite_x0, mul(0, 0), RET)
        continuation, target = result["sites"]
        self.assertEqual(operand_widths(continuation), [(32, 32), (1, 1)])
        self.assertEqual(operand_widths(target), [(1, 1), (1, 1)])

    def test_certified_computed_jump_preserves_facts(self):
        instructions = (load(1, 5), JR_A1, mul(5, 5), RET)
        unresolved = analyze(*instructions)
        self.assertEqual(unresolved["sites"][0]["blockers"], ["unresolved_control_flow"])
        resolved = analyze(*instructions, indirect_targets={BASE + 4: [BASE + 8]})
        self.assertTrue(resolved["sites"][0]["signed16_pair"])

    def test_reachable_fallthrough_outside_text_blocks_proofs(self):
        result = analyze(load(1, 5), mul(5, 5))
        self.assertEqual(result["control_flow_gaps"][0]["reason"], "fallthrough_outside_text")
        self.assertFalse(result["sites"][0]["signed16_pair"])

    def test_archived_stock_and_upgrade_have_the_same_timed_proofs(self):
        result = replay()
        retained = (ROOT / (SOFTWARE + "edn-narrow-multiply.json")).read_text()
        self.assertEqual(json.dumps(result, indent=2) + "\n", retained)
        stock, upgraded = result["variants"].values()
        self.assertEqual(stock["sites"], upgraded["sites"])
        self.assertNotEqual(stock["flat_sha256"], upgraded["flat_sha256"])
        self.assertEqual(stock["timed_mul_sites"], 26)
        self.assertEqual(stock["timed_mul_hits"], 573417)
        self.assertEqual(stock["certified_timed_mul_sites"], 15)
        self.assertEqual(stock["certified_timed_mul_hits"], 546273)
