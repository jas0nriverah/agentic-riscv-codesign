import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))

from batch_route_schedule import measure_prefix, run


def test_batch_only_orders_by_charged_simulations_then_uses_gate():
    stock = {"cycles": "1000", "fmax_mhz": "60"}
    cycles = {"slow": 950, "tie-first": 800, "fastest": 700, "tie-second": 800}
    requests = list(cycles)
    events = []

    def observe(identity, stage, seed=None):
        events.append((identity, stage, seed))
        if stage == "simulate":
            return cycles[identity]
        assert identity == "fastest"
        if stage == "map":
            return 100
        if stage == "route":
            return 54.6
        assert stage == "verify"
        return 1.3

    result = measure_prefix(requests, stock, 100, observe, batch=True)

    assert events == [(i, "simulate", None) for i in requests] + [
        ("fastest", "map", None),
        *(("fastest", "route", seed) for seed in range(1, 11)),
        ("fastest", "verify", None),
    ]
    assert requests == ["slow", "tie-first", "fastest", "tie-second"]
    assert [a["candidate_id"] for a in result["attempts"]] == ["fastest", "tie-first", "tie-second", "slow"]
    assert [a["action"] for a in result["attempts"]] == ["verify", "stop_cycles", "stop_cycles", "stop_cycles"]
    assert (result["best"], result["mappings"], result["seed_routes"]) == (1.3, 1, 10)


def test_archive_receipt_and_all_fixed_prefix_endpoints():
    data = run()
    receipt = ROOT / "results/cpu-node-pace/batch-route-schedule.json"
    assert data == json.loads(receipt.read_text())
    assert len(data["scenarios"]) == 128
    changes = []
    for row in data["scenarios"]:
        original, batch = row["original_order"], row["cycle_bound_order"]
        assert original["best"] == batch["best"] == row["exhaustive_best"] == row["published_best"]
        requests = row["charged_requests"]
        assert [a["candidate_id"] for a in original["attempts"]] == requests
        assert [a["candidate_id"] for a in batch["attempts"]] == [
            a["candidate_id"] for a in sorted(original["attempts"], key=lambda a: a["simulated_cycles"])
        ]
        if (original["mappings"], original["seed_routes"]) != (batch["mappings"], batch["seed_routes"]):
            changes.append((row["policy"], row["program"], row["cap_lut4"], row["allowance"]))
            assert (original["mappings"], original["seed_routes"]) == (2, 20)
            assert (batch["mappings"], batch["seed_routes"]) == (1, 10)
    assert changes == [("frequency", "crc32", 750, 3)]
