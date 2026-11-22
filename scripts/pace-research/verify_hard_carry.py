"""Verify the integrated hard-carry experiment against the archived LUT serial run."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import stat
from statistics import median
import tarfile
from tempfile import TemporaryDirectory

from measure_hard_carry import OBSERVER_INPUTS
from measure_edn_serial import ADDITIONAL_RUNS
from verify_edn_serial import (
    EVIDENCE_ERRORS, MANIFEST_SHA256, RESULTS, SOURCE, check, digest, read, require_hash,
    verify_complete as verify_lut_serial, verify_core, verify_dual, verify_retained_simulators,
)

SCHEMA = "isaforge-edn-hard-carry-measurement-v1"
PROTOCOL = RESULTS / "hard-carry/protocol.json"
PROTOCOL_SHA256 = "3812ed2bed77450d52f2c57b938d886feec38e2b00924cd554edaabbcb1b0b27"
ARCHIVE = RESULTS / "shared-serial-measurement/raw-evidence.tar.xz"
ARCHIVE_SHA256 = "e452d9e078073d928c11ed8e6520ecfc56cb9003ab228192606ab056effaa617"
DEVELOPMENT = RESULTS / "shared-serial-measurement/development/hard-carry.json"
PREPARED = RESULTS / "narrow-multiply/prepared.json"
UNIT = "genblk1.engine.unit.unit."
YOSYS_INSTALL = re.compile(r'/[^\s"\\|]+/oss-cad-suite/(?:lib/\.\./)?share/yosys/')


def normalized_yosys_text(path):
    # Yosys embeds its installation directory in source locations and derived names.
    return YOSYS_INSTALL.sub("share/yosys/", path.read_text())


def check_variant(receipt, protocol):
    expected = {
        "schema": SCHEMA, "source_commit": SOURCE, "protocol_sha256": PROTOCOL_SHA256,
        "baseline_receipt_sha256": protocol["baseline_receipt_sha256"],
        "development_receipt_sha256": protocol["development_witness_sha256"],
        "candidate_rtl_sha256": protocol["candidate_rtl_sha256"],
        "implementation_id": protocol["implementation_id"],
    }
    check(all(receipt[key] == value for key, value in expected.items()),
          "Hard-carry receipt provenance disagrees with the frozen protocol")


def verify_inputs(evidence, receipt, protocol, previous):
    check_variant(receipt, protocol)
    require_hash(PREPARED, MANIFEST_SHA256)
    manifest = read(PREPARED)
    manifest["files_sha256"]["signed_mul16.v"] = protocol["candidate_rtl_sha256"]
    manifest["standalone"] = protocol["standalone_cells"]
    expected = (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode()
    check((evidence / "manifest.json").read_bytes() == expected
          and receipt["manifest_sha256"] == hashlib.sha256(expected).hexdigest(),
          "Hard-carry manifest differs from the exact derived package")
    for name, sha in manifest["files_sha256"].items():
        require_hash(evidence / name, sha)

    for key in ("source_sha256", "tool_sha256", "constraint_mhz", "route_seeds", "cap_integrated_lut4",
                "fpga", "max_native_workers", "stage_timeout_seconds", "wall_timeout_seconds", "max_sim_cycles"):
        check(receipt[key] == previous[key], f"Frozen baseline differs for {key}")
    check(type(receipt["candidate_builds_spent"]) is int and receipt["candidate_builds_spent"] == 1,
          "Expected one charged hard-carry build")
    check(set(receipt["cores"]) == {"stock", "candidate"}, "Expected one stock core and one hard-carry core")
    check(set(receipt["workloads"]) == set(protocol["primary_workloads"] + protocol["control_workloads"]),
          "Unexpected workload inventory for the hard-carry experiment")
    return manifest


def verify_stock(evidence, archive, fresh, previous):
    check(all(fresh["stock"][key] == previous["stock"][key] for key in ("luts", "seed_mhz", "median_mhz")),
          "Fresh stock LUT count or paired seed clocks differ from the archive")
    check(normalized_yosys_text(evidence / "stock-netlist.json") ==
          normalized_yosys_text(archive / "stock-netlist.json"),
          "Fresh stock mapped netlist differs from the archive")


def verify_observer_inputs(evidence, receipt):
    records = receipt["retained_observer_inputs"]
    check(set(records) == {"stock", "candidate"}, "Missing retained observer roles")
    for role, files in records.items():
        folder = evidence / f"observer-{role}"
        check(stat.S_ISDIR(folder.lstat().st_mode) and set(files) == set(OBSERVER_INPUTS)
              and {path.name for path in folder.iterdir()} == set(OBSERVER_INPUTS),
              f"Unexpected retained observer inventory for {role}")
        for name, entry in files.items():
            relative = f"observer-{role}/{name}"
            path = evidence / relative
            info = path.lstat()
            check(set(entry) == {"path", "bytes", "sha256"} and entry["path"] == relative
                  and stat.S_ISREG(info.st_mode) and type(entry["bytes"]) is int
                  and entry["bytes"] == info.st_size > 0,
                  f"Invalid retained observer file {relative}")
            require_hash(path, entry["sha256"])
        check(files["Vcore_top"]["sha256"] == receipt["cores"][role]["simulator_sha256"]
              and (folder / "Vcore_top").stat().st_mode & stat.S_IXUSR,
              f"Observer executable differs from the measured simulator for {role}")
    return records


def verify_chain(evidence):
    cells = read(evidence / "candidate-netlist.json")["modules"]["core_top"]["cells"]
    unit_carries = {name for name, cell in cells.items() if name.startswith(UNIT) and cell["type"] == "SB_CARRY"}
    names = [f"{UNIT}hard_carry_{i}" for i in range(16)]
    check(unit_carries == set(names), "Integrated serial unit does not contain the expected 16 hard carries")
    connections = [cells[name]["connections"] for name in names]
    for left, right in zip(connections, connections[1:]):
        co = left["CO"]
        check(len(co) == 1 and type(co[0]) is int and co == right["CI"],
              "Integrated hard carries are not joined into the expected chain")
    return len(unit_carries)


def critical_path(report_path):
    report = read(report_path)
    clock, = report["fmax"]
    clock_domain = f"posedge {clock}"
    path, = (item["path"] for item in report["critical_paths"] if item["from"] == item["to"] == clock_domain)
    check(path and path[0]["type"] == "clk-to-q" and path[-1]["type"] == "setup",
          f"Expected a registered critical path in {report_path.name}")
    delay = {kind: 0.0 for kind in ("clk-to-q", "routing", "logic", "setup")}
    for edge in path:
        value = edge["delay"]
        check(type(value) in (int, float) and math.isfinite(value) and value >= 0,
              f"Invalid edge delay in {report_path.name}")
        delay[edge["type"]] += value
    total = sum(delay.values())
    mhz = report["fmax"][clock]["achieved"]
    check(math.isclose(total, 1000 / mhz, abs_tol=0.002), f"Critical path and clock disagree in {report_path.name}")
    cells = {edge[end]["cell"] for edge in path for end in ("from", "to")}
    carry_nets = [edge["net"] for edge in path if edge.get("net", "").startswith(UNIT + "carry_")]
    carry_cells = sorted(cell for cell in cells if cell.startswith((UNIT + "hard_carry_", UNIT + "lut_carry_")))
    return {
        "start_cell": path[0]["from"]["cell"], "end_cell": path[-1]["to"]["cell"],
        "serial_unit_on_path": any(cell.startswith(UNIT) for cell in cells),
        "serial_carry_on_path": bool(carry_nets or carry_cells),
        "serial_carry_cells": carry_cells, "serial_carry_nets": carry_nets,
        "total_ns": total, "routing_ns": delay["routing"], "logic_ns": delay["logic"],
        "clk_to_q_ns": delay["clk-to-q"], "setup_ns": delay["setup"],
    }


def path_comparisons(evidence, archive, seeds, cores):
    roles = {"stock": (evidence, "stock"), "lut_serial": (archive, "candidate"),
             "hard_carry": (evidence, "candidate")}
    pairs = []
    for seed in seeds:
        row = {"seed": seed}
        for name, (directory, role) in roles.items():
            row[name] = {"mhz": cores[name]["seed_mhz"][str(seed)],
                         **critical_path(directory / f"{role}-seed{seed}.json")}
        row["hard_carry_minus_lut_serial_mhz"] = row["hard_carry"]["mhz"] - row["lut_serial"]["mhz"]
        row["hard_carry_over_lut_serial_mhz"] = row["hard_carry"]["mhz"] / row["lut_serial"]["mhz"]
        pairs.append(row)
    paths = {}
    for name in roles:
        paths[name] = {
            "paths_with_serial_unit": sum(row[name]["serial_unit_on_path"] for row in pairs),
            "paths_with_serial_carry": sum(row[name]["serial_carry_on_path"] for row in pairs),
            **{f"median_{field}": median(row[name][field] for row in pairs)
               for field in ("total_ns", "routing_ns", "logic_ns", "clk_to_q_ns", "setup_ns")},
        }
    return pairs, paths


def compare_workloads(fresh, previous, protocol, pairs, receipt, manifest):
    rows = {}
    for name, hard in fresh["workloads"].items():
        lut = previous["workloads"][name]
        check(hard["status"] in ("complete", "over_cap") and lut["status"] == "complete",
              f"Expected successful raw firmware checks for {name}")
        for key in ("stock", "stock_control", "candidate"):
            check(hard[key] == lut[key], f"{name} {key} counters differ from the matched archive")
        hard_score = hard["scores"]["timing_adjusted"]
        lut_score = lut["scores"]["timing_adjusted"]
        if hard["best_feasible"] > lut["best_feasible"]:
            winner = "hard_carry"
        else:
            winner = "lut_serial" if lut["winner"] == "candidate" else "stock"
        rows[name] = {
            "files_sha256": ({file: manifest["files_sha256"][file] for file in ("stock.bin", "edn-signed16.bin")}
                             if name == "edn" else receipt["workloads"][name]["files_sha256"]),
            "stock": hard["stock"], "hard_carry_stock_control": hard["stock_control"],
            "lut_serial": lut["candidate"], "hard_carry": hard["candidate"],
            "cycle_only_vs_stock": hard["scores"]["cycle_only"],
            "lut_serial_vs_stock": lut_score, "hard_carry_vs_stock": hard_score,
            "hard_carry_vs_lut_serial": hard_score / lut_score,
            "hard_carry_fits": hard["status"] == "complete",
            "winner": winner, "best_feasible": max(hard["best_feasible"], lut["best_feasible"]),
            "paired_seed_scores": [
                {"seed": row["seed"],
                 **{role: hard["scores"]["cycle_only"] * min(1, row[role]["mhz"] / row["stock"]["mhz"])
                    for role in ("hard_carry", "lut_serial")}}
                for row in pairs
            ],
        }
    primary = [rows[name] for name in protocol["primary_workloads"]]
    return rows, {
        "recommendation": "hard_carry" if all(row["winner"] == "hard_carry" for row in primary) else "lut_serial",
        "both_primary_reach_1_25": all(row["hard_carry_fits"] and row["hard_carry_vs_stock"] >= 1.25
                                      for row in primary),
    }


def verify_physical_cores(evidence, manifest, receipt):
    # Workload stage names are frozen. The ranking reads no workload logs or counters.
    stages = {"stock": {"firmware"}, "candidate": {"firmware", "stock_control"}}
    for name in set(receipt["workloads"]) - {"edn"}:
        stock_stage, _, custom_stage, _, _ = ADDITIONAL_RUNS[name]
        stages["stock"].add(stock_stage)
        stages["candidate"].update((stock_stage, custom_stage))
    cores = {role: verify_core(evidence, manifest, role, receipt["cores"][role], workload_stages=names)
             for role, names in stages.items()}
    delta = cores["candidate"]["luts"] - cores["stock"]["luts"]
    over_cap = delta > manifest["cap_integrated_lut4"]
    status = "over_cap" if over_cap else "complete"
    check(receipt["status"] == status and receipt["cores"]["stock"]["status"] == "verified"
          and receipt["cores"]["candidate"]["status"] == ("over_cap" if over_cap else "verified")
          and type(receipt["cores"]["candidate"]["lut_delta"]) is int
          and receipt["cores"]["candidate"]["lut_delta"] == delta
          and type(receipt["cores"]["stock"]["lut_delta"]) is int
          and receipt["cores"]["stock"]["lut_delta"] == 0, "Physical status or LUT delta disagrees")
    return {"status": status, **cores}


def verify_complete(evidence, *, physical_only=False):
    require_hash(PROTOCOL, PROTOCOL_SHA256)
    protocol = read(PROTOCOL)
    require_hash(DEVELOPMENT, protocol["development_witness_sha256"])
    development = read(DEVELOPMENT)
    check(development["development_rtl_sha256"] == protocol["candidate_rtl_sha256"]
          and development["development_mapped_primitives"] == protocol["standalone_cells"]
          and development["verification"]["clock_edges_capture_through_ready_inclusive"] == 17,
          "Development proof evidence disagrees with the integrated variant")
    receipt = read(evidence / "receipt.json")
    check_variant(receipt, protocol)
    require_hash(ARCHIVE, ARCHIVE_SHA256)
    with TemporaryDirectory(prefix="hard-carry-audit-") as directory:
        archive = Path(directory)
        with tarfile.open(ARCHIVE, "r:xz") as bundle:
            # The exact archive bytes are authenticated above.
            bundle.extractall(archive)
        require_hash(archive / "receipt.json", protocol["baseline_receipt_sha256"])
        archived_receipt = read(archive / "receipt.json")
        previous = verify_lut_serial(archive, archived_receipt)
        manifest = verify_inputs(evidence, receipt, protocol, archived_receipt)
        retained = verify_retained_simulators(evidence, receipt)
        check(retained, "Missing retained hard-carry experiment simulators")
        observers = verify_observer_inputs(evidence, receipt)
        if physical_only:
            fresh = verify_physical_cores(evidence, manifest, receipt)
        else:
            fresh = verify_dual(evidence, receipt, manifest)
        verify_stock(evidence, archive, fresh, previous)
        chain = verify_chain(evidence)
        cores = {}
        for role, validated, raw, name in (
            ("stock", fresh, receipt, "stock"),
            ("candidate", fresh, receipt, "hard_carry"),
            ("candidate", previous, archived_receipt, "lut_serial"),
        ):
            cores[name] = {**validated[role], "lut_delta": raw["cores"][role]["lut_delta"],
                           "mapped_netlist_sha256": raw["cores"][role]["mapped_netlist_sha256"]}
        cores["stock"]["archived_mapped_netlist_sha256"] = archived_receipt["cores"]["stock"]["mapped_netlist_sha256"]
        pairs, paths = path_comparisons(evidence, archive, manifest["route_seeds"], cores)
        comparison = {}
        if not physical_only:
            workloads, decision = compare_workloads(fresh, previous, protocol, pairs, receipt, manifest)
            comparison = {"workloads": workloads, **decision}
    return {
        "status": fresh["status"], "implementation_id": protocol["implementation_id"],
        "baseline_implementation_id": protocol["baseline_implementation_id"],
        "cap_integrated_lut4": manifest["cap_integrated_lut4"], "fpga": manifest["fpga"],
        "constraint_mhz": manifest["constraint_mhz"], "route_seeds": manifest["route_seeds"],
        "latency_unchanged": True, "clock_edges_capture_through_ready_inclusive": 17,
        "hard_carries_in_one_chain": chain, **cores,
        "receipt_sha256": digest(evidence / "receipt.json"),
        "retained_observer_inputs": observers, **retained,
        "paired_seeds": pairs, "critical_paths": paths, **comparison,
    }


def verify(evidence, *, physical_only=False):
    try:
        return verify_complete(evidence, physical_only=physical_only)
    except (*EVIDENCE_ERRORS, tarfile.TarError, ArithmeticError) as exc:
        return {"status": "inconclusive", "recommendation": "lut_serial", "reason": str(exc)}


def verify_physical(evidence):
    return verify(evidence, physical_only=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--physical-only", action="store_true")
    args = parser.parse_args()
    result = verify(args.evidence, physical_only=args.physical_only)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(result["status"] == "inconclusive")
