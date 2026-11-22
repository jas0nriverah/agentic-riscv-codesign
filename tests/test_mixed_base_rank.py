"""Validate mixed Base217 provenance and its opt-in cycle-selection policy."""

import csv
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as selection

EXACT = selection.PORTABLE_INFERENCE / "exact-source"
REQUEST = EXACT / "mixed-sha-request.json"
DIAGNOSTIC = EXACT / "mixed-sha-diagnostic.json"
CRC32 = ROOT / "results/cpu-node-pace"


def read(path):
    return json.loads(path.read_text())


@pytest.fixture
def sha_inventory():
    rows = read(REQUEST)
    program = rows[0]["benchmark"]
    inventory = [
        selection.archive.Candidate(program, row["formula"], row["candidate_id"], rank, 1, 12, None)
        for rank, row in enumerate(rows, 1)
    ]
    return program, inventory, inventory


def test_checks_pinned_release_descriptor_and_keeps_null_linux_comparator(sha_inventory):
    points, origins, provenance = selection.mixed_base_points(DIAGNOSTIC, REQUEST, *sha_inventory)
    hit, cold = read(REQUEST)
    hit = hit["candidate_id"]
    cold = cold["candidate_id"]
    assert origins[hit]["descriptor_source"] == "release_exact_cache"
    assert points[hit] == origins[hit]["release_reference_isolated_lut4"] == 32
    assert origins[cold]["descriptor_source"] == "exact_source_linux_diagnostic"
    assert points[cold] == origins[cold]["diagnostic_isolated_lut4"]
    assert origins[cold]["release_reference_isolated_lut4"] is None
    assert provenance["linux_cold_formula_count"] == 1


@pytest.mark.parametrize("field", [
    "source_build_receipt_sha256", "model", "release_tool", "independent_linux_tool",
    "frozen_cache_source_sha256", "request_sha256",
])
def test_rejects_stale_provenance(field, sha_inventory, tmp_path):
    receipt = read(DIAGNOSTIC)
    receipt[field] = None
    altered = tmp_path / "mixed.json"
    altered.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="provenance"):
        selection.mixed_base_points(altered, REQUEST, *sha_inventory)


@pytest.mark.parametrize("falsification", ["id", "foreign", "duplicate", "missing"])
def test_rejects_invalid_candidate_bindings(falsification, sha_inventory, tmp_path):
    requests = read(REQUEST)
    receipt = read(DIAGNOSTIC)
    if falsification == "id":
        requests[0]["candidate_id"] = "1" * 64
    elif falsification == "foreign":
        requests[0]["benchmark"] = "crc32"
        requests[0]["candidate_id"] = selection.archive.candidate_id("crc32", requests[0]["formula"])
    elif falsification == "duplicate":
        requests[1] = requests[0]
    else:
        requests.pop()
        receipt["diagnostics"].pop()
    request_path = tmp_path / "request.json"
    request_path.write_text(json.dumps(requests))
    receipt["request_sha256"] = selection.archive.digest(request_path.read_bytes())
    for row, request in zip(receipt["diagnostics"], requests):
        row.update(request)
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="candidate|shortlist"):
        selection.mixed_base_points(receipt_path, request_path, *sha_inventory)


@pytest.mark.parametrize("index,changes", [
    (0, {"descriptor_sha256": "1" * 64}),
    (0, {"descriptor_source": "exact_source_linux_diagnostic", "release_reference_isolated_lut4": None}),
    (1, {"release_reference_isolated_lut4": 1.0}),
    (1, {"descriptor_source": "release_exact_cache", "release_reference_isolated_lut4": 34.86333333333334}),
])
def test_rejects_wrong_descriptor_source_or_comparator(index, changes, sha_inventory, tmp_path):
    receipt = read(DIAGNOSTIC)
    receipt["diagnostics"][index].update(changes)
    altered = tmp_path / "mixed.json"
    altered.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="source or release comparator"):
        selection.mixed_base_points(altered, REQUEST, *sha_inventory)


def test_rank_cli_replays_real_crc32_prefixes_without_changing_other_policies(tmp_path):
    fixture = read(CRC32 / "retained-crc32-rank.json")
    reference = read(CRC32 / "retained-crc32-mixed-rank.json")
    receipt = reference["point_provenance"]
    request = [{key: row[key] for key in ("benchmark", "candidate_id", "formula")}
               for row in receipt["diagnostics"]]
    request_path = tmp_path / "request.json"
    request_path.write_text(json.dumps(request))
    assert selection.archive.digest(request_path.read_bytes()) == receipt["request_sha256"]
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(receipt))

    placements = {row["formula"]: row for row in fixture["placements"]}
    archive_rows = selection.archive.rows(selection.archive.RESULTS / "placeability.csv")
    placement_path = tmp_path / "placement.csv"
    with placement_path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "program", "formula", "rank", "size", "placeable_sites_executed", "placeable_saved",
            "retained_input_root",
        ])
        writer.writeheader()
        for row in archive_rows:
            if row["program"] == "crc32":
                place = placements[row["formula"]]
                writer.writerow({
                    **{key: row[key] for key in ("program", "formula", "rank", "size")},
                    "placeable_sites_executed": place["retained_sites"],
                    "placeable_saved": place["retained_saved"], "retained_input_root": True,
                })

    points = selection.model_points()
    resource = tmp_path / "resource.json"
    resource.write_text(json.dumps([
        {"benchmark": "crc32", "formula": formula, "candidate_id": place["candidate_id"],
         "predicted_lut4": points[place["candidate_id"]], "target": "isolated iCE40 mapped SB_LUT4 count"}
        for formula, place in placements.items() if place["candidate_id"] in points
    ]))
    original = tmp_path / "original.json"
    original.write_text("[]")

    output = tmp_path / "out.json"
    common = [sys.executable, "-B", str(ROOT / "scripts/replay_cycle_selection.py"), "rank",
              "--program", "crc32", "--placement", str(placement_path), "--original-points", str(original),
              "--resource-points", str(resource), "--output", str(output)]
    mixed_flags = ["--base-mixed-request", str(request_path), "--base-mixed-diagnostics", str(receipt_path)]
    for cap in (500, 750):
        command = common + ["--cap", str(cap), "--builds", "3"]
        subprocess.run(command, check=True)
        baseline = read(output)
        subprocess.run(command + mixed_flags, check=True)
        added = read(output)
        assert added["retained_input_root"] is True
        expected = reference["three_request_prefixes"]["retained"]
        for policy, label in (("integrated_cycle", "archived_resource_ridge"),
                              (selection.MIXED_BASE_POLICY, "base217_mixed")):
            rows = added["policies"][policy]
            prefix = expected[label][str(cap)]
            assert len(rows) == len(prefix)
            assert [{key: row[key] for key in ref} for row, ref in zip(rows, prefix)] == prefix
        mixed = added["policies"].pop(selection.MIXED_BASE_POLICY)
        added.pop("base_mixed_shadow_input")
        assert added == baseline

        if cap == 500:
            assert all(row["descriptor_source"] == "release_exact_cache" for row in mixed)
        else:
            assert mixed[0]["descriptor_source"] == "exact_source_linux_diagnostic"
            assert mixed[0]["release_reference_isolated_lut4"] is None
            assert mixed[0]["integrated_point"] == 650.85

    # Observe the loader directly on the shared path, then validate the normal CLI output.
    args = SimpleNamespace(program="crc32", placement=placement_path, original_points=original,
                           resource_points=resource, base_mixed_diagnostics=receipt_path,
                           base_mixed_request=request_path)
    grid_flags = ["--cap", "500", "--cap", "750", "--builds", "1", "--builds", "3"]
    with patch.object(selection, "release_descriptor_hashes", wraps=selection.release_descriptor_hashes) as loader:
        grid = {"decisions": selection.rank_decisions(args, (500, 750), (1, 3))}
        assert loader.call_count == 1
    subprocess.run(common + mixed_flags + grid_flags, check=True)
    assert read(output) == grid
    for decision in grid["decisions"]:
        subprocess.run(common + mixed_flags + ["--cap", str(decision["cap"]),
                                               "--builds", str(decision["allowance"])], check=True)
        assert output.read_text() == json.dumps(decision, indent=1, allow_nan=False) + "\n"

    # A fresh CLI process must still reject a modified receipt.
    receipt["diagnostics"][1]["descriptor_sha256"] = "1" * 64
    receipt_path.write_text(json.dumps(receipt))
    rejected = subprocess.run(common + mixed_flags + grid_flags, capture_output=True, text=True)
    assert rejected.returncode != 0
    assert "source or release comparator" in rejected.stderr
