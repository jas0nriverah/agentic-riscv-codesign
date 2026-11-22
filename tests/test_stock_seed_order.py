import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "pace-research"))
from stock_seed_order import run, stock_order


def test_stock_order_resolves_ties_by_seed_and_requires_complete_stock():
    clocks = {seed: Decimal(60) for seed in range(10, 0, -1)}
    clocks[9] = Decimal(58)
    clocks[10] = Decimal(58)
    assert stock_order(clocks) == (9, 10, 1, 2, 3, 4, 5, 6, 7, 8)
    del clocks[2]
    with pytest.raises(ValueError, match="every archived seed"):
        stock_order(clocks)


def test_frozen_seed_order_replay_matches_receipt():
    result = run()
    saved = json.loads((ROOT / "results/cpu-node-pace/stock-seed-order.json").read_text())
    assert json.loads(json.dumps(result)) == saved

    scenarios = result["scenarios"]
    assert len(scenarios) == 128
    assert sum(len(row["shared_prefix_incumbents"]) for row in scenarios) == 224
    totals = result["totals"]["combined"]
    for order, openings, physical_openings in (
        ("ascending", 1539, 127),
        ("stock_slowest_first", 1532, 126),
    ):
        counts = totals[order]
        assert counts["eligible_attempt_seed_slots"] == 1660
        assert counts["seed_openings"] == openings
        assert counts["distinct_eligible_core_seed_pairs"] == 140
        assert counts["distinct_core_seed_pairs_opened"] == physical_openings
    assert totals["scenarios_with_fewer_seed_openings"] == 11
    assert totals["scenarios_with_more_seed_openings"] == 13
