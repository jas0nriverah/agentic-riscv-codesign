import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import profile_fusion_shifts as stock


@pytest.fixture
def trace_inputs(tmp_path):
    rows = [
        dict(program="demo", formula="andi(sra(in0,in1),1)", size=2, placeable_saved=1,
             finder_saved=1, finder_sites=1, placeable_sites_executed=1, gap=0, gap_reasons=""),
        dict(program="demo", formula="addi(sll(in0,in1),1)", size=2, placeable_saved=1,
             finder_saved=1, finder_sites=1, placeable_sites_executed=1, gap=0, gap_reasons=""),
    ]
    placement = tmp_path / "placement.csv"
    with placement.open("w", newline="") as stream:
        csv_rows = csv.DictWriter(stream, fieldnames=rows[0])
        csv_rows.writeheader()
        csv_rows.writerows(rows)
    finder = tmp_path / "finder.json"
    finder.write_text(json.dumps([
        dict(formula=row["formula"], size=2, saved=1, traceTotalInstructions=4,
             occurrences=[dict(pcs=pcs, size=2, blockRuns=1, selectedForSavings=True)])
        for row, pcs in zip(rows, [("0x10", "0x14"), ("0x18", "0x1c")])
    ]))
    image = tmp_path / "stock.elf"
    image.write_bytes(b"Fixture stock image")
    commits = tmp_path / "commits.log"
    commits.write_text(
        "core 0: 3 0x00000008 (0x02700193) x3 0x00000027\n"
        "core 0: 3 0x0000000c (0xc02020f3) x1 0x00000001\n"
        "core 0: 3 0x00000010 (0x40325133) x2 0x00000000\n"
        "core 0: 3 0x00000014 (0x00117113) x2 0x00000000\n"
        "core 0: 3 0x00000018 (0x00321133) x2 0x00000000\n"
        "core 0: 3 0x0000001c (0x00110113) x2 0x00000001\n"
        "core 0: 3 0x00000020 (0xc02020f3) x1 0x00000006\n"
    )
    source = tmp_path / "source.json"
    source.write_text(json.dumps(dict(
        schema=stock.SOURCE_SCHEMA, configuration=stock.study.archive.CONFIG, program="demo",
        trace_window=dict(instret_start=1, instret_stop=6, trace_instructions=4),
        **{key: hashlib.sha256(path.read_bytes()).hexdigest()
           for key, path in dict(candidates_sha256=finder, placement_sha256=placement,
                                 stock_image_sha256=image, stock_trace_sha256=commits).items()},
    )))
    return commits, finder, placement, "demo", image, source


def test_batch_profiles_two_candidates_and_preserves_single_entry(trace_inputs):
    result = stock.profile_batch(*trace_inputs)
    assert result["status"] == "verified"
    for candidate in result["candidates"].values():
        assert candidate["status"] == "profiled"
        histogram = candidate["shift_amount_histogram"]
        assert len(histogram) == 32 and sum(histogram) == histogram[7] == 1
    commits, finder, placement, *_ = trace_inputs
    formula = "andi(sra(in0,in1),1)"
    with commits.open() as stream:
        result = stock.profile(stream, json.loads(finder.read_text()),
                               stock.study.archive.rows(placement)[0], formula)
    assert result["shift_amount_counts"] == {7: 1}


@pytest.mark.parametrize("index,reason", [(0, "stock_trace_digest_mismatch"),
                                         (1, "stock_source_identity_mismatch"),
                                         (2, "stock_source_identity_mismatch"),
                                         (4, "stock_source_identity_mismatch")])
def test_batch_abstains_when_a_pinned_input_changes(trace_inputs, index, reason):
    path = trace_inputs[index]
    with path.open("ab") as stream:
        stream.write(b"\n")
    result = stock.profile_batch(*trace_inputs)
    assert (result["status"], result["reason"]) == ("abstained", reason)
    assert all(row["status"] == "abstained" for row in result["candidates"].values())


def test_batch_abstains_on_duplicate_pc_without_losing_other_candidate(trace_inputs):
    _, finder, _, _, _, receipt = trace_inputs
    candidates = json.loads(finder.read_text())
    candidates[0]["occurrences"][0]["pcs"] = ["0x10", "0x10"]
    finder.write_text(json.dumps(candidates))
    revised_receipt = json.loads(receipt.read_text())
    revised_receipt["candidates_sha256"] = hashlib.sha256(finder.read_bytes()).hexdigest()
    receipt.write_text(json.dumps(revised_receipt))
    result = stock.profile_batch(*trace_inputs)
    assert result["status"] == "verified"
    first, second = result["candidates"].values()
    assert first["reason"] == "overlapping_or_invalid_stock_site"
    assert second["status"] == "profiled"


@pytest.mark.parametrize("first_unknown,expected", [
    ("0", "profiled"), ("1", "abstained"), ("", "abstained"),
])
def test_batch_uses_explicit_alternative_placement_receipt(trace_inputs, first_unknown, expected):
    _, _, placement, _, _, receipt = trace_inputs
    with placement.open() as stream:
        rows = list(csv.DictReader(stream))
    for row, unknown in zip(rows, (first_unknown, "0")):
        del row["gap"], row["gap_reasons"]
        row["unmatched_static_legal_sites_with_unknown_runs"] = unknown
    with placement.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    revised_receipt = json.loads(receipt.read_text())
    revised_receipt["placement_sha256"] = hashlib.sha256(placement.read_bytes()).hexdigest()
    receipt.write_text(json.dumps(revised_receipt))
    result = stock.profile_batch(*trace_inputs)
    assert result["status"] == "verified"
    first, second = result["candidates"].values()
    assert first["status"] == expected
    assert second["status"] == "profiled"


def test_reconciliation_requires_complete_and_consistent_placement():
    placement = dict(size="2", placeable_saved="1", placeable_sites_executed="1",
                     finder_saved="1", finder_sites="1")
    assert not stock.reconciled_shift_placement(placement)
    assert not stock.reconciled_shift_placement(dict(placement, gap="0"))
    assert not stock.reconciled_shift_placement(dict(placement, gap="0", gap_reasons="", finder_sites="2"))
    assert not stock.reconciled_shift_placement(dict(
        placement, gap="0", gap_reasons="", unmatched_static_legal_sites_with_unknown_runs="1",
    ))
