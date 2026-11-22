import csv
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as cycle
import replay_selection_headroom as live

MUL = "mul(in0,addi(lui(1103515648),-403))"
FUSED = "add(in0,slli(andi(in1,255),2))"
STOCK = "0" * 64
PATCH = "1" * 64


def site_receipt():
    # MUL x8,x9,x10, with x9 carrying the live variable.
    word = 0x02000033 | 8 << 7 | 9 << 15 | 10 << 20
    site = dict(pc=0x80000260, runs=174080, stock_word=word, formula=MUL,
                constant=1103515245, variable_reg=9, custom_rd=8)
    return dict(schema="isaforge.stock-invariant-mul.v1", program="crc32", stock_flat_sha256=STOCK,
                stock_elf_sha256="2"*64, timed_pcs_sha256="3"*64, timed_pc_count=2266124, sites=[site],
                patched_flat_sha256_by_formula={MUL: PATCH})


def paths(tmp_path, receipt):
    placement = tmp_path / "placement.csv"
    rows = [dict(program="crc32", formula=FUSED, rank=1, size=3, placeable_sites_executed=1,
                 placeable_saved=348160, stock_flat_sha256=STOCK, timed_pcs_sha256="3"*64)]
    with placement.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    sites = tmp_path / "sites.json"
    sites.write_text(json.dumps(receipt))
    return placement, sites


def test_invariant_supplement_uses_same_pool_and_prices_one_word_replacement(tmp_path):
    placement, sites = paths(tmp_path, site_receipt())
    requests = cycle.mixed_request(placement, "crc32", sites)
    assert [r["formula"] for r in requests] == [FUSED, MUL]
    assert [r["formula"] for r in cycle.mixed_request(placement, "crc32")] == [FUSED]
    predictions = tmp_path / "base.json"
    predictions.write_text(json.dumps(dict(model="base", fits=0, calibration_status="uncalibrated", candidate_count=2,
        predictions=[dict(**r, model="mapping_v6", calibration_status="uncalibrated", predicted_lut4=point)
                     for r, point in zip(requests, (30, 574))])))
    args = ["rank-next", "--program", "crc32", "--stock-cycles", "15852102", "--builds", "1",
            "--placement", str(placement), "--invariant-mul-sites", str(sites)]
    def invoke(name, more):
        dest = tmp_path / name
        live.main([*args, *more, "--output", str(dest)])
        return json.loads(dest.read_bytes())
    freq = invoke("freq", ["--placement-frequency", "--cap", "750"])
    assert freq["next_request"]["formula"] == FUSED
    policies = ["--base217-budget-screen", str(predictions)]
    high = invoke("high", [*policies, "--cap", "750"])
    req = high["next_request"]
    assert req["formula"] == MUL
    assert req["stock_executions"] == 174080 and req["retired_saved"] == 0
    assert req["estimated_cycles_saved"] == 6092800 and req["candidate_firmware_sha256"] == PATCH
    assert high["stock_flat_sha256"] == STOCK and req["integrated_lut4_estimate"] <= 750
    low = invoke("low", [*policies, "--cap", "500"])
    assert low["next_request"]["formula"] == FUSED and low["predicted_over_cap"][0]["formula"] == MUL
    assert req["gate_estimated_cycle_only_speedup"] == 15852102 / (15852102 - 6092800)
    paid = dict(candidate_id=req["candidate_id"], verified=True, lut_delta=624, speedup=1.5,
                stock_flat_sha256=STOCK, candidate_firmware_sha256=PATCH, timed_pcs_sha256="3"*64)
    history = tmp_path / "history.json"
    history.write_text(json.dumps([paid]))
    assert invoke("paid", [*policies, "--cap", "750", "--attempts", str(history)])["observed_best_speedup"] == 1.5
    for wrong in (dict(stock_flat_sha256=PATCH), dict(candidate_firmware_sha256=STOCK), dict(timed_pcs_sha256=PATCH)):
        history.write_text(json.dumps([{**paid, **wrong}]))
        with pytest.raises(SystemExit):
            invoke("reject", [*policies, "--cap", "750", "--attempts", str(history)])


@pytest.mark.parametrize("defect", ["stock", "trace", "excess_runs", "duplicate_pc", "opcode", "formula", "unpatched"])
def test_invariant_selection_rejects_inconsistent_public_identity(tmp_path, defect):
    doc = site_receipt()
    if defect == "stock":
        doc["stock_flat_sha256"] = PATCH
    elif defect == "trace":
        doc["timed_pcs_sha256"] = PATCH
    elif defect == "excess_runs":
        doc["timed_pc_count"] = 100
    elif defect == "duplicate_pc":
        doc["sites"] *= 2
    elif defect == "opcode":
        doc["sites"][0]["stock_word"] = 0x13
    elif defect == "formula":
        doc["sites"][0]["constant"] += 1
    else:
        doc["patched_flat_sha256_by_formula"][MUL] = STOCK
    placement, sites = paths(tmp_path, doc)
    with pytest.raises(ValueError):
        cycle.mixed_request(placement, "crc32", sites)


def test_newly_admitted_formula_keeps_its_better_ordinary_implementation(tmp_path):
    doc = site_receipt()
    doc["sites"][0]["runs"] = 1
    placement, sites = paths(tmp_path, doc)
    rows = cycle.archive.rows(placement)
    inventory = [
        cycle.archive.Candidate("crc32", f"addi(in0,{i})", str(i), i, 1, 10, None, 2)
        for i in range(1, 11)
    ]
    ordinary = cycle.archive.Candidate("crc32", MUL, cycle.archive.candidate_id("crc32", MUL),
                                       11, 1, 200, None, 3)
    inventory.append(ordinary)
    assert ordinary not in cycle.archive.shortlist(inventory)["crc32"]
    for frequency in (True, False):
        pool = cycle.invariant_pool(inventory, rows, "crc32", sites, frequency=frequency)
        assert pool[-1] == ordinary and len(pool) == 11
