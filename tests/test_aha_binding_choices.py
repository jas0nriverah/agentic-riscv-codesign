import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from aha_binding_choices import order


def test_missing_isolated_forecast_remains_eligible_at_all_caps():
    stats = {"modeled_cycles_saved": 10, "retired_saved": 6}
    rows = [dict(formula="missing", predicted_integrated_lut4=None, merged=stats),
            dict(formula="expensive", predicted_integrated_lut4=101, merged=stats)]
    assert [r["formula"] for r in order(rows, 100, bound=True)] == ["missing", "expensive"]
    assert [r["formula"] for r in order(rows, 250, bound=True)] == ["expensive", "missing"]


def test_physical_prefix_is_independent_of_hidden_outcomes():
    archive = ROOT / "results/cpu-node-pace/semantic-reuse"
    decision = json.loads((archive / "aha-choices.json").read_bytes())
    changed = copy.deepcopy(decision["candidates"])
    for i, candidate in enumerate(changed):
        candidate.update(measured_delta=-200 + i, fmax_mhz=200 - i, program_cycles=i + 1,
                         speedup=1000 + i, verified=False)
    for case in decision["prefixes"]:
        for field, bound in [("single_formula", False), ("proved_binding", True)]:
            picks = order(changed, case["cap"], bound=bound)[:case["build_allowance"]]
            assert [r["build"] for r in picks] == case[field]
    top = order(changed, 100, bound=True)[0]
    assert top["build"] == "ec5462b8cfca"
    assert top["merged"]["executions"] == 379_008
    assert top["merged"]["modeled_cycles_saved"] == 6_443_136
