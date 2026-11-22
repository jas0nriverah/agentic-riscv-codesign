"""Regression checks for full-inventory comparisons and the public/private outcome boundary."""

import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from crc32_bound_choice import ADDER, SIMPLE, SMALL, STUDY, prefixes
from matmult_serial_spike import SITES, patch
from matmult_software import model
from original_pool_opportunity import scan


def test_original_measurements_are_counted_by_executed_placement():
    result = scan()
    assert result == json.loads((STUDY / "original-measured.json").read_bytes())
    programs = list(result["programs"].values())
    assert result["program_core_measurements"] == 520
    assert result["measured_eligible"] == sum(len(p["measured"]) for p in programs) == 79
    assert sum(len(p["off_shortlist"]) for p in programs) == 9
    assert sum(len(p["unmeasured"]) for p in programs) == 134
    for program in programs:
        assert all(r["cycles_saved"] <= r["estimated_max_cycles_saved"] for r in program["measured"])
        for cap in program["caps"]:
            assert cap["archive_best_core"] not in program["off_shortlist"]


def test_crc32_requests_ignore_unopened_results():
    source = json.loads((STUDY / "crc32.json").read_bytes())
    points = {r["candidate_id"]: r["predicted_integrated_lut4"] for r in source["candidates"]}
    changed = copy.deepcopy(source)
    for i, r in enumerate(changed["candidates"]):
        r.update(speedup=i+5, delta_lut4=30*i, verified=False, cycles=1, median_mhz=-99)
        r["early"].update(speedup=i+5, delta_lut4=30*i)
    before = prefixes(source, points)
    assert before == prefixes(changed, points)
    assert before["500"][:2] == [ADDER, SIMPLE]
    receipt = json.loads((STUDY / "crc32-binding.json").read_bytes())
    assert receipt["ranks"]["resource_ridge"] == before
    assert receipt["ranks"]["mixed_base217"]["500"][0] == SMALL
    assert receipt["measured_rebound_cycles"] is None


def test_formal_binding_recovers_only_audited_physical_requests():
    candidates = []
    folds = json.loads((ROOT / "results/pace-cycle-selection/folds.json").read_bytes())
    for program in json.loads((STUDY / "original-measured.json").read_bytes())["programs"]:
        data = json.loads((STUDY / f"{program}.json").read_bytes())
        assert not data["unresolved_binding_proofs"]
        fold = folds[program]
        assert fold["excluded_program"] == program
        assert data["held_out_median_offset"] == fold["median_offset"]
        for field in ("build", "formula"):
            assert {r[field] for r in fold["training_cores"]}.isdisjoint(r[field] for r in data["candidates"])
        for row in data["candidates"]:
            assert row["byte_identical_marked_stock_in_both_modes"]
            candidates.append(row)
    assert len(candidates) == 348
    assert len({c["candidate_id"] for c in candidates}) == 348
    assert len({c["formula"] for c in candidates}) == 309
    recovered = [c for c in candidates if not c["original_executed_sites"] and c["early"]["executed_sites"]]
    assert len(recovered) == 41
    assert all(c["original_zero_to_early"] == "bound" and c["ordinary"]["executed_sites"] for c in recovered)


def test_matrix_reordering_preserves_each_dot_product():
    ordinary, inputs, matrix = model(False)
    blocked, blocked_inputs, blocked_matrix = model(True)
    assert sorted(ordinary) == sorted(blocked)
    assert (blocked_inputs, blocked_matrix) == (inputs, matrix)
    assert len(matrix) == 400 and len(blocked) == 8000


def test_patch_rejects_an_unexpected_instruction():
    base = 0x80000000
    data = bytearray(max(SITES) - base + 4)
    for pc, word in SITES.items():
        data[pc-base:pc-base+4] = word.to_bytes(4, "little")
    assert patch(bytes(data), 0, len(data)) != data
    data[min(SITES) - base] = 0
    with pytest.raises(ValueError, match="Certified MUL encoding differs"):
        patch(bytes(data), 0, len(data))


def test_mask_lifetime_rejects_a_clobbered_or_unsaved_return_register():
    from wikisort_mask import verify_mask_lifetime

    code = ["start:", "sw ra,60(sp)", "mask:", "slli a1,a2,16", "lw ra,60(sp)", "jr ra"]
    verify_mask_lifetime(code, "mask", [(4, 4)])
    with pytest.raises(ValueError, match="before saving"):
        verify_mask_lifetime(code, "start", [(4, 4)])
    code.insert(3, "call helper")
    with pytest.raises(ValueError, match="Mask unavailable"):
        verify_mask_lifetime(code, "mask", [(5, 5)])


def test_real_software_controls_change_build_eligibility():
    from hw.engine.cycle_cost import cycles_per_fusion, software_cycle_headroom

    study = STUDY.parent
    software = study / "software"
    wiki_mul = json.loads((software / "wikisort-mask.json").read_bytes())["measurements"]
    wiki_div = json.loads((software / "wikisort-divmask.json").read_bytes())["measurements"]
    cubic = json.loads((study / "cubic/mask-transfer.json").read_bytes())["measurements"]
    assert wiki_mul["masked"]["cpu_binary_sha256"] == wiki_div["marked"]["cpu_binary_sha256"]
    wiki_sites = wiki_mul["marked"]["sites"] + wiki_div["marked"]["sites"]
    cubic_sites = [row for member in cubic["stock"]["sites"].values() for row in member]
    control_pairs = [
        (wiki_mul["marked"], wiki_div["masked"], wiki_sites, 20_000),
        (cubic["stock"], cubic["both"], cubic_sites, 115_700),
    ]
    cost = cycles_per_fusion("srli(slli(in0,16),16)", 2, upper_bound=True)
    for stock, revised, sites, margin in control_pairs:
        start, end = (run["cpu"]["window_cycles"] for run in (stock, revised))
        decision = software_cycle_headroom(start, end, cost * sum(r["executions"] for r in sites))
        assert not decision["could_beat_software_at_stock_clock"]
        assert decision["optimistic_candidate_cycles"] - end == margin
    serial = json.loads((software / "matmult-serial-spike.json").read_bytes())
    blocked = serial["measured_blocked_pico_cycles"]
    decision = software_cycle_headroom(blocked, blocked, blocked - serial["projected_serial_pico_cycles"])
    assert decision["could_beat_software_at_stock_clock"] and serial["measured_serial_pico_cycles"] is None
