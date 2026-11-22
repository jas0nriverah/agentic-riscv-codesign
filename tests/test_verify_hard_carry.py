"""Check frozen input and stock parity rejection without invoking native tools."""

import json
from pathlib import Path
import sys
import tarfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
import verify_hard_carry as audit
from serial_mul16_carry import hard_carry


@pytest.fixture
def inputs(tmp_path):
    audit.require_hash(audit.ARCHIVE, audit.ARCHIVE_SHA256)
    with tarfile.open(audit.ARCHIVE) as bundle:
        bundle.extractall(tmp_path)
    previous = audit.read(tmp_path / "receipt.json")
    protocol = audit.read(audit.PROTOCOL)
    receipt = {**previous, "schema": audit.SCHEMA, "protocol_sha256": audit.PROTOCOL_SHA256,
               "baseline_receipt_sha256": protocol["baseline_receipt_sha256"],
               "development_receipt_sha256": protocol["development_witness_sha256"],
               "candidate_rtl_sha256": protocol["candidate_rtl_sha256"],
               "implementation_id": protocol["implementation_id"]}
    receipt["workloads"] = {
        name: previous["workloads"][name] for name in protocol["primary_workloads"] + protocol["control_workloads"]
    }
    manifest = audit.read(audit.PREPARED)
    manifest["standalone"] = protocol["standalone_cells"]
    variant = tmp_path / "signed_mul16.v"
    variant.write_text(hard_carry(variant.read_text()))
    manifest["files_sha256"][variant.name] = audit.digest(variant)
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    receipt["manifest_sha256"] = audit.digest(target)
    return tmp_path, receipt, protocol, previous


def test_frozen_hard_carry_inputs(inputs):
    assert audit.verify_inputs(*inputs)["standalone"]["SB_CARRY"] == 16


@pytest.mark.parametrize(("key", "value"), [
    ("candidate_builds_spent", 2),
    ("source_sha256", {}),
    ("tool_sha256", {}),
    ("implementation_id", "f" * 64),
    ("protocol_sha256", "0" * 64),
])
def test_reject_changed_receipt_metadata(inputs, key, value):
    inputs[1][key] = value
    with pytest.raises(ValueError):
        audit.verify_inputs(*inputs)


def test_reject_self_consistent_changed_manifest(inputs):
    directory, receipt, _, _ = inputs
    path = directory / "manifest.json"
    manifest = audit.read(path)
    manifest["standalone"]["SB_LUT4"] = 119
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    receipt["manifest_sha256"] = audit.digest(path)
    with pytest.raises(ValueError, match="exact derived package"):
        audit.verify_inputs(*inputs)


def test_reject_changed_rtl(inputs):
    path = inputs[0] / "signed_mul16.v"
    path.write_text(path.read_text() + "// edited\n")
    with pytest.raises(ValueError, match="Hash mismatch for signed_mul16.v"):
        audit.verify_inputs(*inputs)


def test_stock_requires_each_seed_and_same_mapped_core(inputs, tmp_path):
    archive, _, _, archived_receipt = inputs
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    stock = archived_receipt["cores"]["stock"]
    previous = {"stock": stock}
    candidate_stock = {**stock, "seed_mhz": dict(stock["seed_mhz"])}
    fresh_physical = {"stock": candidate_stock}
    old = archive / "stock-netlist.json"
    new = fresh / old.name
    new.write_text(old.read_text().replace("/tmp/isaforge-serial-job7243955-pepx8Fh2/", "/tmp/new-cad/"))
    audit.verify_stock(fresh, archive, fresh_physical, previous)
    candidate_stock["seed_mhz"]["1"] += 1
    with pytest.raises(ValueError, match="paired seed clocks"):
        audit.verify_stock(fresh, archive, fresh_physical, previous)
    candidate_stock["seed_mhz"]["1"] = stock["seed_mhz"]["1"]
    new.write_text(new.read_text().replace("SB_LUT4", "SB_LUT3", 1))
    with pytest.raises(ValueError, match="mapped netlist"):
        audit.verify_stock(fresh, archive, fresh_physical, previous)


def test_reject_route_path_inconsistent_with_clock(inputs):
    original = inputs[0] / "candidate-seed1.json"
    report = audit.read(original)
    assert audit.critical_path(original)["serial_carry_on_path"]
    report["critical_paths"][0]["path"][0]["delay"] += 1
    original.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Critical path and clock disagree"):
        audit.critical_path(original)


def test_reject_relinked_observer_substituted_for_measured_executable(inputs):
    evidence, receipt, _, _ = inputs
    receipt["retained_observer_inputs"] = observers = {}
    for role, core in receipt["cores"].items():
        folder = evidence / f"observer-{role}"
        folder.mkdir()
        observers[role] = {}
        for name in audit.OBSERVER_INPUTS:
            path = folder / name
            if name == "Vcore_top":
                path.write_bytes((evidence / "simulators" / f"{role}-Vcore_top").read_bytes())
                path.chmod(0o700)
            else:
                path.write_text(name)
            observers[role][name] = {"path": f"observer-{role}/{name}", "bytes": path.stat().st_size,
                                     "sha256": audit.digest(path)}
    audit.verify_observer_inputs(evidence, receipt)
    candidate = evidence / "observer-candidate/Vcore_top"
    candidate.write_bytes(b"replacement")
    observers["candidate"]["Vcore_top"].update(bytes=candidate.stat().st_size, sha256=audit.digest(candidate))
    with pytest.raises(ValueError, match="differs from the measured simulator"):
        audit.verify_observer_inputs(evidence, receipt)


def test_physical_verification_does_not_use_firmware_logs(inputs):
    evidence, receipt, _, _ = inputs
    manifest = audit.verify_inputs(*inputs)
    for role, core in receipt["cores"].items():
        for stage in list(core["stages"]):
            if stage.startswith(("matmult_blocked", "matmult_custom", "matmult_four")):
                del core["stages"][stage]
        (evidence / "logs" / f"{role}-firmware.log").unlink()
    result = audit.verify_physical_cores(evidence, manifest, receipt)
    assert result["candidate"]["luts"] - result["stock"]["luts"] == 170
    assert "run" not in result["candidate"]
