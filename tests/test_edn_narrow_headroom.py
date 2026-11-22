import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from edn_narrow_headroom import project


def test_custom_latency_is_charged_on_every_one_for_one_replacement():
    # Fifty one-for-one replacements still save cycles on a sequential-MUL stock core.
    projected = project(5000, 50, 21, 100)
    assert projected["modeled_cycles_saved"] == 950
    assert projected["min_clock_ratio_to_beat_best_other_at_stock_clock"] == 4050 / 4900
    with pytest.raises(ValueError):
        project(1000, 50, 5, 50)


def test_published_choices_use_firmware_specific_counts_and_physical_implementation():
    root = ROOT / "results/cpu-node-pace"
    result = json.loads((root / "narrow-multiply/headroom.json").read_bytes())
    spike = json.loads((root / "software/edn-narrow-execution.json").read_bytes())
    assert result["certified_timed_mul_executions"] == spike["replay"]["patched_roi_executions"]
    assert result["retired_saved"] == 0
    assert result["serial"]["integrated_lut_delta"] is None
    assert not any(result["combinational"]["predicted_fits"].values())
    for row in result["one_build_prebuild_choices"]:
        assert row["forecast_serial_fits"] == (row["cap"] >= result["serial"]["screening_point_including_historical_reserve"])
        assert bool(row["candidate_if_certified"]) == row["forecast_serial_fits"]
    assert result["serial"]["modeled_cycles_saved"] > max(
        r["occurrence_savings_upper"] for r in result["ordinary_singletons"]
    )


def test_prepared_singleton_matches_spike_verified_firmware_and_witness():
    from prepare_edn_serial import prepare
    manifest, files = prepare()
    path = ROOT / "results/cpu-node-pace/narrow-multiply/prepared.json"
    assert manifest == json.loads(path.read_bytes())
    assert manifest["route_seeds"] == list(range(1, 11))
    assert manifest["cap_integrated_lut4"] == 250 and manifest["candidate_build_allowance"] == 1
    assert files["stock.bin"] != files["edn-signed16.bin"]
    assert manifest["files_sha256"]["signed_mul16.v"] == "48788e57737fb6611a252af42cace6017a94ab62ceaaf444c639dc9e06146f3e"
