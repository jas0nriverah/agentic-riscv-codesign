from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from edn_fir_decision import compare


def test_speed_rebased_to_fastest_stock_and_clamped_clock():
    # The candidate beats its original 120-cycle control but loses to 100-cycle software.
    slower = compare(100, 110, 1.5, 200, 250)
    assert slower["timing_speedup_relative_to_software"] == pytest.approx(100 / 110)
    assert (slower["winner"], slower["best_verified_speedup"]) == ("software", 1.0)
    assert compare(100, 80, .90, 250, 250)["best_verified_speedup"] == pytest.approx(1.125)
    assert compare(100, 80, .80, 250, 250)["winner"] == "software"
    assert compare(100, 80, 1.0, 251, 250)["winner"] == "software"


@pytest.mark.parametrize("inputs", [(0, 1, 1., 1, 250), (1, 0, 1., 0, 250), (1, 1, float("nan"), 0, 250),
                                    (1, 1, float("inf"), 0, 250), (1, 1, 0., 0, 250), (1, 1, 1., 0, -1)])
def test_invalid_comparison(inputs):
    with pytest.raises(ValueError):
        compare(*inputs)


def test_archive_result_replays_and_stale_inventory_is_rejected(tmp_path):
    import json
    from edn_fir_decision import replay, SOFTWARE

    receipt = SOFTWARE / "edn-fir-unroll.json"
    result = replay(receipt)
    assert result == json.loads((SOFTWARE / "edn-fir-decision.json").read_bytes())
    assert result["archive_by_cap"]["250"] == {"within_cap": 10, "could_beat_software_even_at_stock_clock": 0}
    assert result["prior_firmware_prebuild"]["could_beat_software_at_ceiling"] == []
    assert result["unrolled_prebuild"]["one_build_request_by_cap"] == {
        "100": None, "250": "serial_signed_mul16", "500": "serial_signed_mul16", "750": "serial_signed_mul16"}
    changed = json.loads(receipt.read_bytes())
    changed["variants"]["stock"]["ordinary_finder"]["inventory_sha256"] = "0" * 64
    bad = tmp_path / "wrong.json"
    bad.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="candidate inventory"):
        replay(bad)
