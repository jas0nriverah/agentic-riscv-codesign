import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from warm_core_selection import Estimate, campaign, main


def test_only_prior_charged_hardware_is_available_to_ranking():
    formula = "add(in0,in1)"
    early = Estimate(formula, "a-shared", 300, 100, 80)
    late = Estimate(formula, "b-shared", 300, 100, 80)
    skipped = Estimate("sub(in0,in1)", "a-hidden", 10, 10, 10)
    other = Estimate("xor(in0,in1)", "b-other", 200, 50, 60)
    pools = {"b": [late, other], "a": [early, skipped]}
    stock = {p: {"cycles": "1000", "fmax_mhz": "60.0"} for p in pools}

    def trial(first_clock, use_history, late_score):
        calls = []

        def measure(program, c):
            calls.append(c.identity)
            assert c != skipped
            return dict(candidate_id=c.identity, formula=c.formula, build=c.formula,
                        verified=True, lut_delta=80, cycles=700,
                        speedup=late_score if program == "b" else 1.1,
                        fmax_mhz=first_clock if c.formula == formula else 60.0)

        result = campaign(pools, stock, 100, 1, use_history, measure)
        assert result["b"]["known_before"] == {"b-shared": "a"}
        return calls

    assert trial(30, False, 1.02) == ["a-shared", "b-shared"]
    assert trial(30, True, 1.02) == trial(30, True, 9.99) == ["a-shared", "b-other"]
    assert trial(60, True, 1.02) == ["a-shared", "b-shared"]


def test_warm_receipt_matches_archive_and_independent_cold_prefixes():
    replay = main()
    assert replay == json.loads((ROOT / "results/cpu-node-pace/warm-core-selection.json").read_text())
    assert sum(r["changed_prefixes"] for r in replay["totals"]) == 2
    assert all(r["improved"] == r["regressed"] == 0 for r in replay["totals"])
