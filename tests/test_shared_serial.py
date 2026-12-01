"""Exercise the shared evaluation without executing native tools."""

import json

import pytest

from test_verify_edn_serial import evidence, write
import shared_serial as evaluation


def test_no_measurement_uses_verified_software():
    result = evaluation.evaluate()
    assert result["status"] == "inconclusive"
    assert result["physical"] is result["candidate_wins_both"] is None
    assert result["additional_candidate_builds"] == 0
    assert {name: row["stock"]["window_cycles"] for name, row in result["workloads"].items()} == {
        "edn-fir-unrolled": 32_912_956, "matmult-int": 22_545_062,
    }
    assert all(row["winner"] == "stock" and row["scores"] is None for row in result["workloads"].values())


def test_legacy_physical_measurement_has_no_matched_workload_runs(tmp_path):
    evidence(tmp_path, delta=251)
    result = evaluation.evaluate(tmp_path)
    assert result["physical"]["status"] == "over_cap"
    assert result["physical"]["delta_integrated_lut4"] == 251
    assert result["physical"]["candidate_builds_spent"] == 1
    assert result["status"] == "inconclusive"
    assert all(row["candidate"] is None for row in result["workloads"].values())


def test_preflight_is_not_measurement(tmp_path):
    source = evaluation.audit.RESULTS / "narrow-multiply/shared-fir-preflight.json"
    (tmp_path / "receipt.json").write_bytes(source.read_bytes())
    result = evaluation.evaluate(tmp_path)
    assert result["physical"] is None
    assert all(row["reason"] == "Measurement did not complete" for row in result["workloads"].values())


@pytest.mark.parametrize("fault", ["wrong_pin", "altered_binary", "bad_stock_control", None])
def test_replay_uses_pinned_retained_pair_and_matched_counters(tmp_path, monkeypatch, fault):
    original = tmp_path / "measurement"
    original.mkdir()
    output = tmp_path / "replay"
    output.mkdir()
    receipt = evidence(original, candidate_clock=100)
    simulator_dir = original / evaluation.driver.SIMULATOR_DIR
    simulator_dir.mkdir()
    retained = receipt["retained_simulators"] = {}
    for role in evaluation.driver.ROLES:
        binary = simulator_dir / f"{role}-Vcore_top"
        binary.write_text(role)
        binary.chmod(0o700)
        sha = evaluation.audit.digest(binary)
        retained[role] = {"sha256": sha, "bytes": binary.stat().st_size, "path": str(binary.relative_to(original))}
        receipt["cores"][role]["simulator_sha256"] = sha
    receipt_sha = write(original / "receipt.json", receipt)
    if fault == "altered_binary":
        binary.write_bytes(b"x" * binary.stat().st_size)
    if fault == "wrong_pin":
        receipt_sha = "0" * 64

    stock = evaluation.baseline_rows()["matmult-int"]
    custom = {**stock, "window_cycles": stock["window_cycles"] - 100_000}
    files = {evaluation.driver.MATMULT_STOCK: b"stock image", evaluation.driver.MATMULT_CUSTOM: b"patched image"}
    workload = {
        "stock_cpu": stock,
        "symbols": {marker: hex(i + 0x80000000) for i, marker in enumerate(evaluation.MARKERS)},
        "files_sha256": {name: evaluation.hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }
    monkeypatch.setattr(evaluation.driver, "prepare_matmult", lambda *_: (workload, files))
    calls = []

    def run_stage(command, work, env, timeout, stream):
        simulator, image, *markers, limit = command
        role = "stock" if "stock-" in simulator else "candidate"
        assert evaluation.audit.digest(evaluation.Path(simulator)) == retained[role]["sha256"]
        assert (work / image).read_bytes() == files[image]
        assert markers == list(workload["symbols"].values())
        assert limit == str(evaluation.driver.CYCLE_LIMIT)
        calls.append((role, image))
        run = custom if image == evaluation.driver.MATMULT_CUSTOM or (role == "candidate" and fault == "bad_stock_control") else stock
        stream.write(json.dumps(run).encode())
        return 0

    monkeypatch.setattr(evaluation.driver, "run_stage", run_stage)
    monkeypatch.setattr(evaluation.os, "sched_getaffinity", lambda _: {4}, raising=False)
    result = evaluation.evaluate(original, receipt_sha256=receipt_sha, replay_output=output,
                                 matmult_blocked=tmp_path / "blocked.bin")
    matmult = result["workloads"]["matmult-int"]
    assert result["status"] == "inconclusive"
    if fault in ("altered_binary", "wrong_pin"):
        assert calls == []
        assert result["physical"] is None
    elif fault == "bad_stock_control":
        assert len(calls) == 2
        assert matmult["candidate"] is None
        assert "stock counters" in matmult["reason"]
    else:
        assert calls == [("stock", evaluation.driver.MATMULT_STOCK), ("candidate", evaluation.driver.MATMULT_STOCK),
                         ("candidate", evaluation.driver.MATMULT_CUSTOM)]
        assert matmult["run_source"] == "retained_simulator_replay"
        assert matmult["winner"] == "candidate"
        assert matmult["scores"]["timing_adjusted"] == stock["window_cycles"] / custom["window_cycles"]
        fastest = matmult["fastest_software_comparison"]
        assert fastest["matched_software"] == "matmult-two-column"
        assert fastest["matched_stock_cycles"] == 22_545_062
        assert fastest["fastest_software"] == evaluation.driver.FOUR_PROGRAM
        assert fastest["timing_adjusted"] == 21_012_342 / custom["window_cycles"]
        assert fastest["clamped_candidate_time_in_stock_cycles"] == custom["window_cycles"]
        assert fastest["winner"] == "stock"
        for log in matmult["replay_logs"].values():
            assert evaluation.audit.digest(output / log["log"]) == log["sha256"]
