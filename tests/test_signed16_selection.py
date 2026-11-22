"""Check the opt-in stock signed-16 ranking, gate and replay keys."""

import csv
import json
from types import SimpleNamespace

import pytest

from test_selection_headroom import study


@pytest.fixture
def ranking_inputs(tmp_path, monkeypatch):
    placement = tmp_path / "placements.csv"
    row = {
        "program": "p", "formula": study.FORMULA, "rank": 1, "size": 5,
        "placeable_sites_executed": 1, "placeable_saved": 4,
        "stock_flat_sha256": "a" * 64, "timed_pcs_sha256": "b" * 64,
    }
    with placement.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)
    signed16 = tmp_path / "sites.json"
    stock_word = study.MUL | (3 << 7) | (1 << 15) | (2 << 20)
    receipt = {
        "schema": study.SCHEMA, "program": "p",
        "stock_elf_sha256": "c" * 64,
        "stock_flat_sha256": row["stock_flat_sha256"], "timed_pcs_sha256": row["timed_pcs_sha256"],
        "timed_pc_count": 100, "timed_mul_executions": 25,
        "sites": [{
            "pc": 0x80000100, "runs": 20, "formula": study.FORMULA, "stock_word": stock_word,
            "custom_word": (stock_word & ~study.DECODE_MASK) | study.CUSTOM,
            "operands": [
                {"register": reg, "signed_bits": 16, "unsigned_bits": 32,
                 "last_writers": [{"pc": 0x800000F0 + 4 * reg, "op": "lh"}]} for reg in (1, 2)
            ],
        }],
        "patched_flat_sha256_by_formula": {study.FORMULA: "d" * 64},
    }
    signed16.write_text(json.dumps(receipt))
    base = tmp_path / "base.json"
    base.write_text(json.dumps({
        "model": "base", "fits": 0, "calibration_status": "uncalibrated", "candidate_count": 1,
        "predictions": [{"benchmark": "p", "formula": study.FORMULA, "predicted_lut4": 7,
                         "candidate_id": study.archive.candidate_id("p", study.FORMULA),
                         "model": "mapping_v6", "calibration_status": "uncalibrated"}],
    }))
    folds = []

    def held_out(program, excluded, sweep, isolated):
        folds.append((program, excluded))
        return 43, [{"build": "a"}, {"build": "b"}, {"build": "c"}]

    monkeypatch.setattr(study.cycle, "overhead_fold", held_out)
    monkeypatch.setattr(study.cycle, "isolated_training_labels", lambda: {})
    args = SimpleNamespace(
        program="p", placement=placement, base217_budget_screen=base, signed16_sites=signed16,
        cap=250, builds=2, stock_cycles=1000, original_points=None, resource_points=None, attempts=None,
    )
    return args, receipt, folds


def test_serial_and_ordinary_same_formula_keep_independent_costs_and_ids(ranking_inputs):
    args, _, folds = ranking_inputs
    decision = study.rank_next(args)
    serial = decision["next_request"]
    assert serial["formula"] == study.FORMULA
    assert serial["replacement_kind"] == study.SIGNED16_KIND
    assert serial["build"] == serial["implementation_id"]
    assert len(serial["implementation_id"]) == 64
    assert serial["build"] != study.cycle.singleton_id(study.FORMULA)
    assert serial["candidate_id"] != study.archive.candidate_id("p", study.FORMULA)
    assert serial["retired_saved"] == 0
    assert serial["modeled_service_cycles"] == 21
    assert serial["estimated_cycles_saved"] == 20 * (40 - 21)
    assert serial["gate_estimated_cycle_only_speedup"] == 1000 / 620
    assert serial["integrated_lut4_estimate"] == 136 + 43
    assert decision["signed16_serial"]["held_out_calibration_cores"] == 3
    assert decision["signed16_serial"]["area_status"] == "heuristic"
    assert decision["missing_points"] == []
    assert folds == [("p", {study.FORMULA})]

    args.cap = 100
    decision = study.rank_next(args)
    ordinary = decision["next_request"]
    assert ordinary["formula"] == serial["formula"]
    assert ordinary["candidate_id"] == study.archive.candidate_id("p", study.FORMULA)
    assert ordinary["integrated_lut4_estimate"] == 7 + 43
    assert decision["predicted_over_cap"] == [{
        "candidate_id": serial["candidate_id"], "formula": study.FORMULA, "integrated_point": 179,
    }]

    args.base217_budget_screen = None
    args.placement_frequency = True
    decision = study.rank_next(args)
    assert decision["next_request"]["candidate_id"] == ordinary["candidate_id"]
    assert decision["signed16_serial"]["candidate_id"] == serial["candidate_id"]


@pytest.mark.parametrize("fault", ["patch", "register", "width", "duplicate", "count", "trace", "firmware"])
def test_rejects_invalid_site_inventory(ranking_inputs, fault):
    args, receipt, _ = ranking_inputs
    site = receipt["sites"][0]
    if fault == "patch":
        site["custom_word"] ^= 1 << 20
    elif fault == "register":
        site["operands"][1]["register"] = 1
    elif fault == "width":
        site["operands"][0]["signed_bits"] = 17
    elif fault == "duplicate":
        receipt["sites"].append(site)
    elif fault == "count":
        receipt["timed_mul_executions"] = 19
    elif fault == "trace":
        receipt["timed_pcs_sha256"] = "e" * 64
    else:
        receipt["patched_flat_sha256_by_formula"][study.FORMULA] = receipt["stock_flat_sha256"]
    args.signed16_sites.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        study.rank_next(args)


def test_no_sites_and_absent_opt_in_leave_ordinary_requests_equal(ranking_inputs):
    args, receipt, _ = ranking_inputs
    receipt.update(sites=[], patched_flat_sha256_by_formula={}, unsupported_control_flow="computed jump")
    args.signed16_sites.write_text(json.dumps(receipt))
    empty = study.rank_next(args)
    args.signed16_sites = None
    legacy = study.rank_next(args)
    assert empty["signed16_serial"]["proved_executions"] == 0
    assert empty["signed16_serial"]["reason"] == "computed jump"
    for key in ("signed16_serial", "attempt_history_sha256", "stock_flat_sha256", "timed_pcs_sha256"):
        empty.pop(key)
    assert empty == legacy


def test_budget_screen_abstains_when_serial_integration_offset_is_unknown(ranking_inputs, monkeypatch):
    args, _, _ = ranking_inputs
    monkeypatch.setattr(study.cycle, "overhead_fold", lambda *_: (None, []))
    decision = study.rank_next(args)
    assert decision["signed16_serial"]["area_status"] == "unestimated"
    assert decision["signed16_serial"]["integrated_lut4_estimate"] is None
    assert decision["next_request"]["candidate_id"] == study.archive.candidate_id("p", study.FORMULA)


@pytest.mark.parametrize("completed", [True, False])
def test_staged_serial_spending_requires_implementation_firmware_and_trace(ranking_inputs, tmp_path, completed):
    args, _, _ = ranking_inputs
    request = study.rank_next(args)["next_request"]
    attempt = {
        **request, "program": "p", "cap": 250, "incumbent": 1.0, "stock_cycles": 1000, "stock_mhz": 50,
        "action": "completed" if completed else "stop_cycles",
        "cycles": 620 if completed else 1000, "lut_delta": 180 if completed else None,
        "seed_mhz": [50] * 10 if completed else [], "verified": completed, "speedup": round(1000 / 620, 4),
    }
    args.attempts = tmp_path / "attempts.json"
    args.attempts.write_text(json.dumps([attempt]))
    decision = study.rank_next(args)
    assert decision["requests_already_made"] == 1
    if completed:
        assert decision["status"] == "complete"
        assert decision["selected"] == request["candidate_id"]
        assert decision["skipped"][0]["candidate_id"] == study.archive.candidate_id("p", study.FORMULA)
    else:
        assert decision["status"] == "request_build"
        assert decision["completed_stages"][0]["outcome"] == "stop_cycles"
        assert decision["next_request"]["candidate_id"] == study.archive.candidate_id("p", study.FORMULA)
    for key in ("candidate_id", "build", "implementation_id", "replacement_kind",
                "candidate_firmware_sha256", "stock_flat_sha256", "timed_pcs_sha256"):
        args.attempts.write_text(json.dumps([{**attempt, key: "wrong"}]))
        with pytest.raises(ValueError):
            study.rank_next(args)


def test_serial_identity_changes_with_firmware_but_physical_identity_stays_stable(ranking_inputs):
    args, receipt, _ = ranking_inputs
    first = study.rank_next(args)["next_request"]
    receipt["patched_flat_sha256_by_formula"][study.FORMULA] = "e" * 64
    args.signed16_sites.write_text(json.dumps(receipt))
    second = study.rank_next(args)["next_request"]
    assert first["implementation_id"] == second["implementation_id"]
    assert first["candidate_id"] != second["candidate_id"]


@pytest.mark.parametrize("scenario", [
    "complete", "stop_area", "different_cap", "failed", "pending", "wrong_firmware", "wrong_trace",
])
def test_adapter_turns_verified_shared_bundle_into_consumable_history(ranking_inputs, tmp_path, monkeypatch, scenario):
    monkeypatch.syspath_prepend(str(study.archive.ROOT / "scripts/pace-research"))
    import shared_serial_rank_attempt as adapter

    args, _, _ = ranking_inputs
    if scenario == "different_cap":
        args.cap = 500
    initial = study.rank_next(args)
    workload = "edn-fir-unrolled"
    monkeypatch.setitem(adapter.PROGRAM, workload, args.program)
    _, stock_image, _, custom_image, _ = adapter.driver.ADDITIONAL_RUNS[workload]
    req = initial["next_request"]
    trace = "e" * 64 if scenario == "wrong_trace" else initial["timed_pcs_sha256"]
    monkeypatch.setattr(adapter, "timed_pcs_sha256", lambda _: trace)

    prefix = None
    if scenario == "pending":
        prefix = args.attempts = tmp_path / "pending.json"
        prefix.write_text(json.dumps([req]))
        initial = study.rank_next(args)
        assert initial["status"] == "awaiting_outcome"
    selected = tmp_path / "selection.json"
    selected.write_text(json.dumps(initial))
    source = tmp_path / "measurement"
    source.mkdir()
    failed = scenario == "failed"
    stock = {"window_cycles": initial["stock_cycles"]}
    files = {stock_image: req["stock_flat_sha256"],
             custom_image: "f" * 64 if scenario == "wrong_firmware" else req["candidate_firmware_sha256"]}
    record = {"status": "inconclusive" if failed else "complete", "files_sha256": files}
    if failed:
        record["error"] = "candidate: simulator exited"
    receipt_path = source / "receipt.json"
    receipt_path.write_text(json.dumps({"workloads": {workload: record}}))
    pin = study.archive.digest(receipt_path.read_bytes())

    def evaluate(evidence, receipt_sha256):
        assert evidence == source and receipt_sha256 == pin
        return {
            "physical": {"trusted_receipt_pin_checked": True, "manifest_sha256": study.SERIAL_MANIFEST_SHA256,
                         "candidate_builds_spent": 1, "cap_integrated_lut4": 250,
                         "delta_integrated_lut4": 251 if scenario in ("stop_area", "different_cap") else 180,
                         "route_seeds": list(range(1, 11)), "cores": {
                             "stock": {"median_mhz": 50},
                             "candidate": {"seed_mhz": {str(i): 100 for i in range(1, 11)}},
                         }},
            "workloads": {workload: {
                "status": record["status"], "stock": stock, "reason": "candidate exited",
                "candidate": None if failed else {"window_cycles": 620}, "run_source": "measurement",
            }},
        }

    monkeypatch.setattr(adapter, "evaluate", evaluate)
    if scenario.startswith("wrong_"):
        with pytest.raises(ValueError, match="firmware or timed trace"):
            adapter.append_attempt(selected, args.signed16_sites, source, pin, workload, prefix)
        return

    history = adapter.append_attempt(selected, args.signed16_sites, source, pin, workload, prefix)
    assert len(history) == 1
    expected = "failed_simulation" if failed else "stop_area" if scenario == "stop_area" else "completed"
    assert history[0]["action"] == expected
    assert history[0]["measurement_receipt_sha256"] == pin
    args.attempts = tmp_path / "consumed.json"
    args.attempts.write_text(json.dumps(history))
    decision = study.rank_next(args)
    assert decision["requests_already_made"] == 1
    if expected == "completed":
        assert decision["selected"] == req["candidate_id"]
    else:
        assert decision["next_request"]["candidate_id"] == study.archive.candidate_id("p", study.FORMULA)


def test_typed_stock_trace_is_available_to_the_adapter(monkeypatch):
    monkeypatch.syspath_prepend(str(study.archive.ROOT / "scripts/pace-research"))
    import shared_serial_rank_attempt as adapter

    workload = adapter.driver.TYPED_PROGRAM
    assert adapter.PROGRAM[workload] == "matmult-int"
    assert adapter.timed_pcs_sha256(workload) == "acb78bd0fa04e91aba7b1f293a10ba5e6f90b1414dd67389bdaa2200f7ed9a41"
