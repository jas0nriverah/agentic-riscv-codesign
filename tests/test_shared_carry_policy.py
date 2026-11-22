from dataclasses import replace
from pathlib import Path
import json
import hashlib
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from shared_carry_policy import Core, FORMULA, PROTOCOL, Workload, rank, replay


def test_rank_uses_exact_ids_cap_clamp_and_stock_first_ties():
    stock = Core("stock", "0" * 64, PROTOCOL, None, 40, 2400, 60)
    lut = Core("lut", "a" * 64, PROTOCOL, FORMULA, 21, 2570, 70)
    hard = Core("hard", "b" * 64, PROTOCOL, FORMULA, 21, 2560, 80)
    workload = Workload("toy", 1000, 10, "1" * 64, "2" * 64, "3" * 64, "proved")
    assert rank(workload, stock, [hard, lut], 159)["selected"] == "stock"
    result = rank(workload, stock, [lut, hard], 170)
    assert result["selected"] == "hard"
    assert result["ranking"][0]["timing_adjusted_projection"] == 1000 / 810
    assert rank(workload, stock, [hard, replace(lut, integrated_luts=2560)], 170)["selected"] == "lut"
    assert rank(replace(workload, proved_executions=0), stock, [hard, lut], 170)["selected"] == "stock"

    for bad in (replace(hard, service_cycles=22),
                replace(hard, configuration_sha256="8" * 64),
                replace(hard, implementation_id=lut.implementation_id),
                replace(hard, formula="other")):
        with pytest.raises(ValueError):
            rank(workload, stock, [lut, bad], 250)


def test_archived_predictions_and_cycle_crosschecks_are_separate():
    blind = replay()
    checked = replay(compare_outcomes=True)
    by_program = checked["workloads"]
    assert by_program["h264"]["selected"] == "stock"
    assert by_program["h264"]["workload"]["scope"] == "post-holdout three-site development diagnostic"
    assert by_program["edn-fir-unrolled"]["selected"] == "lut-carry"
    assert by_program["matmult-four-column-typed"]["selected"] == "lut-carry"
    checked.pop("projection_sha256")
    for decision in by_program.values():
        assert decision.pop("verified_selection") == decision["selected"]
        decision.pop("verified_best_speedup")
        assert decision.pop("verified_outcomes")["lut-carry"]["forecast_error_cycles"] == 0
    assert blind == checked


def test_supplied_prebuild_receipt_requires_identity_and_pin(tmp_path):
    receipt = tmp_path / "new.json"
    data = {
        "configuration_sha256": PROTOCOL,
        "formula": FORMULA,
        "workloads": [{
            "name": "other",
            "stock_cycles": 10000,
            "proved_executions": 100,
            "stock_flat_sha256": "1" * 64,
            "proved_stock_trace_sha256": "2" * 64,
            "scope": "new proved trace",
        }],
    }
    receipt.write_text(json.dumps(data))
    pin = hashlib.sha256(receipt.read_bytes()).hexdigest()
    assert replay(prebuild=(receipt, pin))["workloads"]["other"]["selected"] == "stock"
    receipt.write_text("{}")
    with pytest.raises(ValueError, match="digest mismatch"):
        replay(prebuild=(receipt, pin))


def test_finder_path_counts_only_proved_sites_and_handles_no_proof(tmp_path):
    from shared_carry_policy import RESULTS

    typed_row = json.loads((RESULTS / "software/matmult-four-column-typed.json").read_text())
    proof = typed_row["generic_signed16_proof"]
    paths = [tmp_path / name for name in ("stock.json", "proof.json")]
    stock, sites = paths
    stock_row = {name: proof[name] for name in ("program", "stock_flat_sha256", "timed_pcs_sha256")}
    stock_row.update(configuration_sha256=PROTOCOL, stock_cycles=typed_row["stock_after"]["window_cycles"])

    def decide(stock_csv=None):
        sites.write_text(json.dumps(proof))
        stock_row["sites_sha256"] = hashlib.sha256(sites.read_bytes()).hexdigest()
        stock.write_text(json.dumps(stock_row))
        receipt = (stock, hashlib.sha256(stock.read_bytes()).hexdigest())
        return replay(prebuild=receipt, sites=sites, stock_csv=stock_csv)["workloads"]["matmult-int"]

    proof["sites"] = proof["sites"][:1]
    result = decide()
    assert result["workload"]["proved_executions"] == 92000
    assert result["selected"] == "stock"

    proof["sites"] = []
    proof["patched_flat_sha256_by_formula"] = {}
    result = decide()
    assert result["selected"] == "stock"
    assert result["workload"]["proved_executions"] == 0
    assert result["ranking"][1]["eligible"] is False

    stock_csv = tmp_path / "stock.csv"
    stock_csv.write_text("benchmark,cycles,fmax_mhz,match\nmatmult-int,21012342,62.915931701660156,True\n")
    del stock_row["stock_cycles"]
    stock_row["stock_csv_sha256"] = hashlib.sha256(stock_csv.read_bytes()).hexdigest()
    assert decide(stock_csv)["workload"]["stock_cycles"] == 21012342
    stock_csv.write_text("benchmark,cycles,fmax_mhz,match\nmatmult-int,21012342,60.0,True\n")
    stock_row["stock_csv_sha256"] = hashlib.sha256(stock_csv.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="clock differs"):
        decide(stock_csv)
    stock_csv.write_text("different")
    with pytest.raises(ValueError, match="Stock CSV does not match"):
        decide(stock_csv)


def test_projection_reads_only_physical_verification(monkeypatch, tmp_path):
    from shared_carry_policy import EVALUATION, RESULTS, pinned_json
    import verify_hard_carry

    physical = pinned_json(RESULTS / "shared-serial-measurement/evaluation.json", EVALUATION)["physical"]
    protocol = pinned_json(RESULTS / "hard-carry/protocol.json", PROTOCOL)
    receipt_sha256 = "f" * 64
    hard = {
        "status": "complete",
        "implementation_id": protocol["implementation_id"],
        "baseline_implementation_id": protocol["baseline_implementation_id"],
        "latency_unchanged": True,
        "clock_edges_capture_through_ready_inclusive": 17,
        "receipt_sha256": receipt_sha256,
        "stock": physical["cores"]["stock"],
        "lut_serial": physical["cores"]["candidate"],
        "hard_carry": {**physical["cores"]["candidate"], "luts": 2590, "median_mhz": 60,
                       "seed_mhz": {str(seed): 60 for seed in physical["route_seeds"]}},
        **{key: physical[key] for key in ("fpga", "constraint_mhz", "route_seeds", "cap_integrated_lut4")},
    }

    def fail_verify(*args, **kwargs):
        pytest.fail("Forecast opened verified workload outcomes")

    monkeypatch.setattr(verify_hard_carry, "verify", fail_verify)
    monkeypatch.setattr(verify_hard_carry, "verify_physical", lambda path: hard)
    projection = replay(evidence=tmp_path, receipt_sha256=receipt_sha256)
    assert projection["workloads"]["edn-fir-unrolled"]["selected"] == "hard-carry"
    assert projection["workloads"]["h264"]["selected"] == "stock"
    assert all("verified_outcomes" not in row for row in projection["workloads"].values())


def test_released_cache_reproduces_frozen_projection():
    from shared_carry_policy import RESULTS

    frozen = json.loads((RESULTS / "hard-carry/policy-decisions.json").read_text())
    assert replay(released_cache=True) == frozen
    with pytest.raises(ValueError, match="projection-only"):
        replay(released_cache=True, compare_outcomes=True)
