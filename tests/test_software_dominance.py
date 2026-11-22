import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from isaforge.software_dominance import alternative_at_fused_site, direct_input
from scripts.measure_wikisort_software import require_stock_parity
from scripts.report_software_dominance import report

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("formula", "projection"), [
    ("addi(addi(in0,-16),16)", "in0"),
    ("or(slli(addi(0,0),20),in0)", "in0"),
    ("sub(add(in1,in0),in0)", "in1"),
    ("or(andi(in1,1),andi(in1,-2))", "in1"),
    ("xori(xori(in0,-1),-1)", "in0"),
    ("srli(slli(in0,16),16)", None),
    ("add(srli(in0,31),slli(in1,1))", None),
    ("sub(in0,in0)", None),
    ("addi(addi(in0,-16),15)", None),
    ("add(in0,in1)", None),
])
def test_only_full_word_projections_are_proved(formula, projection):
    assert direct_input(formula) == projection


def test_site_replacement_depends_on_bound_registers_and_legal_fusion():
    site = {"formula": "sub(add(in1,in0),in0)", "status": "fused",
            "fused": ".insn r 0x0b, 0, 2, a0, a2, a1"}
    copy = alternative_at_fused_site(site)
    assert (copy.operation, copy.source, copy.destination) == ("copy", "a1", "a0")
    assert copy.assembly == "addi a0, a1, 0"

    deletion = alternative_at_fused_site({**site, "fused": ".insn r 0x0b, 0, 2, a1, a2, a1"})
    assert deletion.operation == "delete"
    assert deletion.assembly is None
    assert alternative_at_fused_site({**site, "status": "skipped"}) is None


def test_committed_inventory_keeps_formula_opportunities_and_corroborated_sites():
    with (ROOT / "hw/engine/results/placeability.csv").open(newline="") as source:
        placements = list(csv.DictReader(source))
    shortlist = json.loads((ROOT / "results/pace-hardware-selection/candidates.json").read_text())
    receipt = json.loads((ROOT / "hw/engine/results/builds/4ceca1e6e8b1.json").read_text())
    result = report(placements, shortlist, receipt)
    assert result["counts"] == {
        "inventory_rows": 348,
        "rows_with_executed_fusion_placements": 213,
        "shortlist_rows": 70,
        "direct_input_rows": 2,
        "direct_input_rows_with_executed_fusion_placements": 1,
        "direct_input_shortlist_rows": 1,
    }
    assert [(row["program"], row["finder_rank"]) for row in result["opportunities"]] == [
        ("wikisort", 1), ("wikisort", 141),
    ]
    sites = result["receipt"]["sites"]
    assert all(row["local_replacement"] == "delete" for row in sites)
    assert [(row["function"], row["runs"]) for row in sites if row["runs"]] == [("TestCompare", 19793)]


def test_rank_annotations_leave_order_and_other_fields_unchanged(tmp_path):
    output = tmp_path / "picks.json"
    placement = tmp_path / "placements.csv"
    points = tmp_path / "points.json"
    placement.write_text(
        "program,formula,rank,size,placeable_sites_executed,placeable_saved\n"
        'example,"addi(addi(in0,-16),16)",1,2,1,20\n'
        'example,"add(in0,slli(in1,2))",2,2,1,10\n'
    )
    points.write_text("[]")
    command = [sys.executable, "scripts/replay_cycle_selection.py", "rank", "--placement", str(placement),
               "--program", "example", "--original-points", str(points), "--resource-points", str(points),
               "--cap", "250", "--builds", "2", "--output", str(output)]
    subprocess.run(command, cwd=ROOT, check=True)
    default = json.loads(output.read_text())
    subprocess.run([*command, "--software-alternatives"], cwd=ROOT, check=True)
    annotated = json.loads(output.read_text())
    for picks in annotated["policies"].values():
        alternative = picks[0].pop("software_alternative")
        assert alternative["direct_input"] == "in0"
        assert "liveness" in alternative["local_site_check"]
        assert "software_alternative" not in picks[1]
    assert annotated == default


def test_stock_parity_rejects_incompatible_image_or_counter_receipt():
    original_image = bytes.fromhex("130101ff")
    original = {"error": None, "exit_word": 1, "window_cycles": 6916129, "instret": 1182160}
    stock = {"cycles": "6916129", "instret": "1182160"}
    receipt = {"baseline_cycles": 6916129, "baseline_instret": 1182160}
    require_stock_parity(original_image, original_image, original, stock, receipt)
    with pytest.raises(SystemExit, match="C-to-assembly stock image differs"):
        require_stock_parity(original_image, original_image[:-1], original, stock, receipt)
    with pytest.raises(SystemExit, match="does not match both archived counters"):
        require_stock_parity(original_image, original_image, {**original, "window_cycles": 6916130}, stock, receipt)
    with pytest.raises(SystemExit, match="does not match both archived counters"):
        require_stock_parity(original_image, original_image, original, stock, {**receipt, "baseline_instret": 1182161})


@pytest.mark.parametrize(("formula", "imm"), [
    ("addi(addi(in0,8),-1)", 7),
    ("addi(addi(in0,-2048),0)", -2048),
    ("addi(addi(in0,2046),1)", 2047),
    ("addi(addi(in0,8),-8)", 0),
    ("addi(addi(in0,2047),1)", None),
    ("addi(addi(in0,-2048),-1)", None),
    ("addi(addi(in0,2048),-2048)", None),
    ("xori(addi(in0,8),-1)", None),
])
def test_combined_addi_must_encode_as_one_signed_immediate(formula, imm):
    from isaforge.software_dominance import combined_addi_immediate

    assert combined_addi_immediate(formula) == imm


def test_addi_fold_rejects_intermediate_use_liveness_relocation_and_interference():
    from hw.engine.asmscan import Line
    from isaforge.software_dominance import disjoint_addi_folds, find_addi_folds

    def addi(number, rd, rs, imm, relocated=False):
        line = Line(number, "    addi")
        line.words = [((imm & 0xfff) << 20) | (rs << 15) | (rd << 7) | 0x13]
        line.relocated = relocated
        return line

    first = addi(1, 11, 10, 8)
    root = addi(3, 12, 11, -1)
    kill = addi(4, 11, 0, 0)
    fold, = find_addi_folds([first, root, kill])
    assert (fold.members, fold.placed_line, fold.assembly) == ((1, 3), 3, "addi a2, a0, 7")

    assert not find_addi_folds([first, addi(2, 13, 11, 1), root, kill])
    assert not find_addi_folds([first, root])
    assert not find_addi_folds([addi(1, 11, 10, 8, relocated=True), root, kill])
    assert not find_addi_folds([first, Line(2, ".word 0x13"), root, kill])
    assert not find_addi_folds([first, addi(2, 10, 0, 0), root, kill])

    chain = [addi(1, 10, 10, 8), addi(2, 10, 10, -1), addi(3, 10, 10, 5)]
    folds = find_addi_folds(chain)
    assert [row.members for row in folds] == [(1, 2), (2, 3)]
    assert [row.members for row in disjoint_addi_folds(folds)] == [(1, 2)]
