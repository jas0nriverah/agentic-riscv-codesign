"""Regression coverage for stock RV32IM constant-operand discovery."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from constant_operand_sites import discover, formula_for_constant, from_flat
from hw.isaforge.rtl import evaluate_formula

BASE = 0x80000000
CONSTANT = 1103515245
FORMULA = "mul(in0,addi(lui(1103515648),-403))"
RET = 0x00008067
JALR = 0x00058067  # jr a1
JAL = 0x008000EF   # jal ra, +8


def addi(rd, rs1, immediate):
    return ((immediate & 0xFFF) << 20) | rs1 << 15 | rd << 7 | 0x13


def mul(rd, rs1, rs2):
    return 0x02000033 | rs2 << 20 | rs1 << 15 | rd << 7


def words(*instructions):
    flat = b"".join(instruction.to_bytes(4, "little") for instruction in instructions)
    return from_flat(flat + bytes.fromhex("ffffffff"), BASE, len(flat))


@pytest.mark.parametrize("sources", [(15, 17), (17, 15)])
def test_reaching_constant_matches_archived_formula_and_keeps_result_alias(sources):
    stock = words(0x41C658B7, addi(12, 0, 7), addi(17, 17, -403), mul(15, *sources), RET)
    result = discover(stock)
    site, = result["sites"]
    assert site["pc"] == BASE + 12
    assert site["word"] == stock[site["pc"]]
    assert site["rd"] == 15
    assert site["status"] == "proved"
    assert site["candidates"] == [{"constant": CONSTANT, "constant_reg": 17, "variable_reg": 15,
                                  "constant_writers": [BASE, BASE + 8], "formula": FORMULA}]


@pytest.mark.parametrize("constant", [0, 1, 2047, 2048, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF])
def test_formula_materializes_all_rv32_bits(constant):
    assert evaluate_formula(formula_for_constant(constant), 37, 0) == (37 * constant) & 0xFFFFFFFF


@pytest.mark.parametrize("writer", [addi(17, 13, 0), 0x00002883, 0xC02028F3, mul(17, 12, 13)])
def test_unknown_register_write_kills_old_constant(writer):
    result = discover(words(addi(17, 0, 3), writer, mul(15, 15, 17), RET))
    assert result["sites"][-1]["status"] == "no_constant_operand"


def test_only_materialized_operand_is_required_and_x0_is_immutable():
    result = discover(words(addi(0, 0, 3), addi(17, 0, -3), mul(15, 15, 17), mul(15, 15, 0), RET))
    first, second = result["sites"]
    assert first["candidates"][0]["constant"] == 0xFFFFFFFD
    assert second["candidates"][0]["constant"] == 0
    assert second["candidates"][0]["constant_writers"] == []


@pytest.mark.parametrize("instruction,status", [(mul(0, 15, 17), "discarded_result"),
                                                (mul(15, 17, 17), "no_variable_operand")])
def test_exclude_sites_without_a_variable_result(instruction, status):
    site, = discover(words(addi(17, 0, 3), instruction, RET))["sites"]
    assert site["status"] == status
    assert site["candidates"] == []


def test_explicit_entry_and_direct_branch_target_kill_preceding_definitions():
    stock = words(addi(17, 0, 3), mul(15, 15, 17), RET)
    site, = discover(stock, entry_points=[BASE + 4])["sites"]
    assert site["status"] == "no_constant_operand"

    stock = words(0x00000463, addi(17, 0, 3), mul(15, 15, 17), RET)  # beq zero, zero, +8
    site, = discover(stock)["sites"]
    assert site["status"] == "no_constant_operand"


def test_call_continuation_and_jump_target_kill_prior_definitions():
    stock = words(addi(17, 0, 3), JAL, mul(15, 15, 17), mul(15, 15, 17), RET)
    sites = discover(stock)["sites"]
    assert [site["status"] for site in sites] == ["no_constant_operand", "no_constant_operand"]


def test_backedge_does_not_carry_preheader_value():
    stock = words(addi(17, 0, 3), mul(15, 15, 17), 0xFE000EE3, RET)  # beq zero, zero, -4
    site, = discover(stock)["sites"]
    assert site["status"] == "no_constant_operand"


def test_unknown_indirect_destination_blocks_proof_until_certified():
    stock = words(addi(17, 0, 3), mul(15, 15, 17), JALR, RET)
    result = discover(stock)
    assert result["sites"][0]["status"] == "unresolved_control_flow"
    assert result["analysis"]["unresolved_control_flow"] == [
        {"pc": BASE + 8, "reason": "uncertified_indirect_transfer"},
    ]
    assert discover(stock, indirect_targets={BASE + 8: [BASE + 12]})["sites"][0]["status"] == "proved"
    assert discover(stock, indirect_targets={BASE + 8: [BASE + 4]})["sites"][0]["status"] == "no_constant_operand"


@pytest.mark.parametrize("transfer", [0x30200073, 0x0040006F, 0x02001013])
def test_unknown_control_or_escape_declines_proof(transfer):
    stock = words(addi(17, 0, 3), mul(15, 15, 17), transfer)
    assert discover(stock)["sites"][0]["status"] == "unresolved_control_flow"
