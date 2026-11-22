import copy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from build_acquisition import Observation, Request, pick, trial


def request(name, area, gain, upper=None):
    return Request(name, name, area, area, gain, gain if upper is None else upper, gain)


def sample(core, delta, residual, ratio):
    return Observation("other", core, core, delta, residual, ratio)


def test_joint_clock_and_area_samples_stay_paired():
    samples = [sample("a", 15, 0, 0.7), sample("b", 200, 60, 1.0)]
    # For the large candidate only sample a fits, and its paired clock erases the wider cycle win.
    a, b = request("large", 90, 25), request("small", 20, 15)
    chosen, gain = pick([a, b], samples, 100, 100, 1.0, "empirical_gain")
    assert chosen == b and gain == (100 / 85 - 1) / 2


def test_unopened_outcome_never_changes_first_request_and_overage_spends_attempt():
    pool = [request("a", None, 19), request("b", 30, 9)]
    samples = [sample("other", 50, 5, 1.0)]
    outcomes = {"a": dict(build="ca", lut_delta=125, speedup=5, verified=True),
                "b": dict(build="cb", lut_delta=60, speedup=1.05, verified=True)}
    hidden = copy.deepcopy(outcomes)
    hidden["b"].update(verified=False, speedup=0, lut_delta=300)
    for data in (outcomes, hidden):
        calls = []
        def open_one(i):
            calls.append(i)
            return data[i]
        result = trial(pool, samples, 100, 100, 1, "empirical_gain", open_one)
        assert calls == ["a"] and result["spent"] == 1 and result["incumbent"] == 1
    result = trial(pool, samples, 100, 100, 3, "empirical_gain", outcomes.__getitem__)
    assert result["spent"] == 2 and result["incumbent"] == 1.05


def test_empirical_stop_and_model_bound_have_different_support():
    pool = [request("a", 30, 10, 15)]
    samples = [sample("other", 50, 20, 0.8)]
    assert pick(pool, samples, 100, 100, 1, "empirical_gain") == (None, 0)
    assert pick(pool, samples, 100, 100, 1, "point_with_bound")[0] == pool[0]


def test_identical_gain_uses_point_policy_and_lexical_tiebreak():
    rows = [request("z", 90, 10), request("a", 80, 10)]
    assert pick(rows, [sample("obs", 10, 0, 1)], 100, 100, 1, "empirical_gain")[0].identity == "a"


def test_live_budget_screen_prices_crc32_at_the_actual_budget(tmp_path):
    import json
    import replay_selection_headroom as live

    output = tmp_path / "first.json"
    study = ROOT / "results/cpu-node-pace/build-acquisition"
    args = ["rank-next", "--placement", str(ROOT / "hw/engine/results/placeability.csv"), "--program", "crc32",
            "--base217-budget-screen", str(study / "base-predictions.json"), "--stock-cycles", "22461391",
            "--cap", "500", "--builds", "3"]
    live.main([*args, "--output", str(output)])
    first = json.loads(output.read_bytes())
    request = first["next_request"]
    assert request["formula"] == "srli(slli(add(in0,in1),1),1)"
    assert any(r["integrated_point"] == 620 for r in first["predicted_over_cap"])
    assert first["probes"] == {} and "headroom_rule" in first
    past = tmp_path / "past.json"
    past.write_text(json.dumps([dict(candidate_id=request["candidate_id"], verified=True, lut_delta=51, speedup=1.0661)]))
    result = tmp_path / "done.json"
    live.main([*args, "--attempts", str(past), "--output", str(result)])
    last = json.loads(result.read_bytes())
    assert last["status"] == "complete" and last["observed_best_speedup"] == 1.0661
    assert last["requests_already_made"] == 1 and last["unrequested_build_slots"] == 2


def test_calibration_ignores_all_target_identities_before_any_measurement():
    from types import SimpleNamespace
    from build_acquisition import calibrate

    held = SimpleNamespace(identity="h", formula="eval")
    duplicate = SimpleNamespace(identity="d", formula="eval")
    unplaced = SimpleNamespace(identity="z", formula="zero_placement_in_eval")
    other = SimpleNamespace(identity="v", formula="valid")
    points = {c.identity: 30 for c in (held, duplicate, unplaced, other)}
    pools = {"eval_program": [held], "other_program": [duplicate, unplaced, other]}
    def measure(c):
        assert c is other
        return dict(verified=True, build="other_core", fmax_mhz=61, lut_delta=55)
    samples = calibrate("eval_program", {held.formula, unplaced.formula}, pools, points,
                        {"other_program": {"fmax_mhz": 62}}, measure)
    assert len(samples) == 1 and samples[0].residual == 25 and samples[0].clock_ratio == 61/62


def test_live_budget_screen_keeps_an_entirely_unsupported_program_eligible(tmp_path):
    import json
    import replay_selection_headroom as live

    study = ROOT / "results/cpu-node-pace/build-acquisition"
    receipt = json.loads((study / "base-predictions.json").read_bytes())
    receipt["predictions"] = [row for row in receipt["predictions"] if row["benchmark"] != "crc32"]
    receipt["candidate_count"] = len(receipt["predictions"])
    points = tmp_path / "other-programs.json"
    points.write_text(json.dumps(receipt))
    out = tmp_path / "request.json"
    live.main(["rank-next", "--placement", str(ROOT / "hw/engine/results/placeability.csv"),
               "--program", "crc32", "--base217-budget-screen", str(points),
               "--stock-baseline", str(ROOT / "hw/results/baseline.csv"),
               "--cap", "100", "--builds", "1", "--output", str(out)])
    answer = json.loads(out.read_bytes())
    assert answer["status"] == "request_build" and answer["predicted_over_cap"] == []
    assert len(answer["missing_points"]) == 10
    assert answer["next_request"]["candidate_id"] in answer["missing_points"]


def test_malformed_base_receipt_produces_a_validation_error(tmp_path):
    import json
    import pytest
    from replay_cycle_selection import base_shadow_points

    receipt = dict(model="base", fits=0, calibration_status="uncalibrated", candidate_count=1)
    path = tmp_path / "points.json"
    for invalid in ({}, [], {**receipt, "predictions": [None]},
                    {**receipt, "predictions": [{"benchmark": "crc32"}]}):
        path.write_text(json.dumps(invalid))
        with pytest.raises(ValueError):
            base_shadow_points(path, "crc32", [], allow_empty_program=True)
