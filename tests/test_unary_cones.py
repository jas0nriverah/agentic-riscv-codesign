import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/selection-iterations"))
from discover_unary_cones import rank_formulas
from candidates import unary_cone


def test_one_register_with_two_reaching_definitions_is_two_values():
    # Instruction 0 reads the incoming value of r5. Instruction 1 loads a new r5.
    # Instruction 2 uses both the result of 0 and the load.
    reads = [[(5, None)], [(8, None)], [(3, 0), (5, 1)]]
    allowed = [True, False, True]
    assert unary_cone(2, (5, None), reads, allowed, 11) is None
    assert unary_cone(2, (5, 1), reads, allowed, 11) is None


def test_reconverging_dependencies_count_distinct_operations():
    reads = [[(5, None)], [(1, 0)], [(1, 0)], [(2, 1), (3, 2)]]
    assert unary_cone(3, (5, None), reads, [True] * 4, 4) == {0, 1, 2, 3}
    assert unary_cone(3, (5, None), reads, [True] * 4, 3) is None


def test_a_stock_instruction_is_charged_only_once_per_formula():
    sites = {(0, 4): 3, (4, 8): 5, (12, 16): 2}
    row, = rank_formulas({"srli(slli(in0,16),16)": sites})
    assert row["sites"] == 3
    assert row["selected_sites"] == 2
    assert row["selected_dynamic_fusions"] == 7
