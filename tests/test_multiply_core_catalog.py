import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from multiply_core_catalog import MASK, linear, main, short_stock_products
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import BOUNDARIES, evaluate_formula


def test_proof_rejects_non_linear_and_offset_products():
    ports = {"in0": "x", "in1": "x"}
    assert linear(parse_formula("mul(in0,in1)"), ports) is None
    assert linear(parse_formula("mulh(in0,in1)"), ports) is None
    assert linear(parse_formula("srli(in0,1)"), ports) is None
    assert linear(parse_formula("sll(in0,in1)"), ports) is None
    assert linear(parse_formula("addi(slli(in0,1),3)"), ports) == (2, 3)
    assert linear(parse_formula("mul(slli(in0,31),slli(in1,1))"), ports) == (0, 0)


def test_proved_port_bindings_agree_with_independent_rv32_evaluator():
    data = main()
    recorded = json.loads((ROOT / "results/cpu-node-pace/software/multiply-core-catalog.json").read_text())
    assert json.loads(json.dumps(data)) == recorded
    entries = data["products"]
    assert len(entries) == 12 and data["archive_cores"] == 60
    assert {c["core"] for c in entries["3"]["cores"]} == {"9ad021bc7a67", "eb61ac1d8e7c"}
    for entry in entries.values():
        for core in entry["cores"]:
            for ports in core["rs1_rs2"]:
                for x in BOUNDARIES:
                    operands = [x if p == "x" else 0 for p in ports]
                    assert evaluate_formula(core["formula"], *operands) == (x * entry["constant"]) & MASK


def test_stock_comparison_accounts_for_faster_doubling_and_uncovered_constants():
    products = short_stock_products()
    assert products[3] == (6, 2, ("add x,x", "add t,x"))
    assert products[2] == (3, 1, ("add x,x",))
    assert 1103515245 not in products
    for coefficient, (_, _, instructions) in products.items():
        for x in (0x80000001, 0x76543210, MASK):
            regs = {"x": x, "zero": 0}
            for instruction in instructions:
                op, args = instruction.split()
                a, b = args.split(",")
                if op == "slli":
                    temp = regs[a] << int(b)
                elif op == "sub":
                    temp = regs[a] - regs[b]
                else:
                    assert op == "add"
                    temp = regs[a] + regs[b]
                regs["t"] = temp & MASK
            assert regs["t"] == (x * coefficient) & MASK
