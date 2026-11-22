"""Check overlap bounds with complete and incomplete archive membership."""

from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from semantic_site_overlap import Site, group_bound


def test_overlap_bound_can_choose_more_than_rank_first_filter():
    a = Site("a", frozenset({0, 4, 8}), 10)
    b = Site("b", frozenset({4, 12}), 13)
    c = Site("b", frozenset({8, 16}), 13)
    targets = [{"target": "a", "sites": 1, "saved": 20}, {"target": "b", "sites": 2, "saved": 26}]
    archive = {("p", "a"): {a.pcs: a}, ("p", "b"): {b.pcs: b, c.pcs: c}}

    result = group_bound("p", targets, archive, defaultdict(set))

    assert result["executed_pc_coverage"] == "complete"
    assert result["cross_target_overlap_pcs"] == ["0x4", "0x8"]
    assert result["known_rank_pc_filter_saved"] == 20
    assert result["joint_saved_upper_bound"] == 26
    assert result["additional_saved_upper_bound_over_best_singleton"] == 0


def test_partial_coverage_adds_missing_savings_only_to_upper_bound():
    a = Site("a", frozenset({0, 4, 8}), 10)
    b = Site("b", frozenset({4, 12}), 13)
    targets = [{"target": "a", "sites": 1, "saved": 20}, {"target": "b", "sites": 2, "saved": 26}]
    archive = {("p", "a"): {a.pcs: a}, ("p", "b"): {b.pcs: b}}

    result = group_bound("p", targets, archive, defaultdict(set))

    assert result["executed_pc_coverage"] == "partial"
    assert result["known_rank_pc_filter_saved"] == 20
    assert result["missing_pc_membership_saved"] == 13
    assert result["joint_saved_upper_bound"] == 33
