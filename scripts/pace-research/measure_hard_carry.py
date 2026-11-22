"""Run the pinned hard-carry comparison against a fresh stock control."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

from measure_crc32_joint import check, write
from measure_edn_serial import (CYCLE_LIMIT, FIR_CUSTOM, FIR_CUSTOM_ELF, FIR_STOCK, FIR_STOCK_ELF, ROLES, ROOT,
                                SOURCE, STAGE_LIMIT, WALL_LIMIT, execute, interrupt, preflight,
                                retain_simulators)
from serial_mul16_carry import hard_carry
from verify_edn_serial import EVIDENCE_ERRORS, MANIFEST_SHA256, digest, read, verify_complete

PROTOCOL = ROOT / "results/cpu-node-pace/hard-carry/protocol.json"
PROTOCOL_SHA256 = "3812ed2bed77450d52f2c57b938d886feec38e2b00924cd554edaabbcb1b0b27"
DEVELOPMENT = ROOT / "results/cpu-node-pace/shared-serial-measurement/development/hard-carry.json"
DEVELOPMENT_RECEIPT_SHA256 = "c5b0cfc096ed130d299af6f1340385345a8576336ad413863f5a2702c59f8bac"
BASELINE_RECEIPT_SHA256 = "7a303f883d8921ebfde22b00432a51e821646d62a4a8e95ecb10986049cd0b14"
CANDIDATE_RTL_SHA256 = "8eb74e5e73fd5b13d216be44d5f35c9281e18fd916839b83a028b678863ba833"
SCHEMA = "isaforge-edn-hard-carry-measurement-v1"
WORKLOADS = {"edn", "edn-fir-unrolled", "matmult-four-column-typed"}
TYPED_STOCK = "matmult-typed-stock.bin"
OBSERVER_INPUTS = ("Vcore_top.h", "Vcore_top___024root.h", "core_sim.o", "verilated.o",
                   "verilated_threads.o", "Vcore_top__ALL.a", "Vcore_top")


def authenticated_protocol():
    raw = PROTOCOL.read_bytes()
    check(sha256(raw).hexdigest() == PROTOCOL_SHA256, "Hard-carry protocol bytes changed")
    return json.loads(raw)


def candidate_provenance():
    protocol = authenticated_protocol()
    check(digest(DEVELOPMENT) == DEVELOPMENT_RECEIPT_SHA256 == protocol["development_witness_sha256"],
          "Hard-carry development witness changed")
    check(protocol["baseline_receipt_sha256"] == BASELINE_RECEIPT_SHA256
          and protocol["baseline_manifest_sha256"] == MANIFEST_SHA256
          and protocol["candidate_rtl_sha256"] == CANDIDATE_RTL_SHA256,
          "Hard-carry protocol pins disagree")
    return {"protocol_sha256": PROTOCOL_SHA256,
            "baseline_receipt_sha256": BASELINE_RECEIPT_SHA256,
            "development_receipt_sha256": DEVELOPMENT_RECEIPT_SHA256,
            "candidate_rtl_sha256": CANDIDATE_RTL_SHA256,
            "implementation_id": protocol["implementation_id"]}


def derive_manifest(manifest, original_rtl):
    protocol = authenticated_protocol()
    witness = read(DEVELOPMENT)
    multiplier = "signed_mul16.v"
    check(sha256(original_rtl).hexdigest() == manifest["files_sha256"][multiplier]
          == witness["frozen_baseline_rtl_sha256"], "Frozen LUT-carry RTL changed")
    candidate = hard_carry(original_rtl.decode()).encode()
    check(sha256(candidate).hexdigest() == CANDIDATE_RTL_SHA256 == witness["development_rtl_sha256"]
          and protocol["standalone_cells"] == witness["development_mapped_primitives"],
          "Hard-carry RTL or standalone primitive counts disagree with the development witness")
    return {**manifest, "standalone": protocol["standalone_cells"],
            "files_sha256": {**manifest["files_sha256"], multiplier: CANDIDATE_RTL_SHA256}}, candidate


def prepare_comparison(cad, work, receipt, baseline, readelf):
    baseline_receipt = baseline / "receipt.json"
    check(digest(baseline_receipt) == BASELINE_RECEIPT_SHA256, "Prior matched measurement receipt changed")
    previous = read(baseline_receipt)
    verified = verify_complete(baseline, previous)
    check(all(verified["workloads"][name]["status"] in ("complete", "over_cap") for name in WORKLOADS),
          "Prior matched measurement did not verify every comparison workload")

    # Supply the authenticated archived bytes in the source layout expected by the original preflight.
    stock, serial = work / "fir-stock", work / "fir-serial"
    stock.mkdir()
    serial.mkdir()
    for name, path in ((FIR_STOCK, stock / "pico.bin"), (FIR_STOCK_ELF, stock / "double.elf"),
                       (FIR_CUSTOM, serial / "fir-serial-pico.bin"), (FIR_CUSTOM_ELF, serial / "fir-serial.elf")):
        path.write_bytes((baseline / name).read_bytes())
    manifest, files, tools = preflight(cad, work, receipt, matmult_four_column_typed=baseline / TYPED_STOCK,
                                      edn_fir_stock=stock, edn_fir_serial=serial, fir_readelf=readelf)
    check(set(receipt["workloads"]) == WORKLOADS, "Comparison workload inventory changed")
    for name, data in files.items():
        check(data == (baseline / name).read_bytes(), f"Reconstructed {name} differs from the matched campaign")
    manifest, files["signed_mul16.v"] = derive_manifest(manifest, files["signed_mul16.v"])
    files["manifest.json"] = (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode()
    receipt["manifest_sha256"] = sha256(files["manifest.json"]).hexdigest()
    for name in ("manifest.json", "signed_mul16.v"):
        (work / name).write_bytes(files[name])
    return manifest, files, tools, previous


def retain_observer_inputs(evidence, work, simulators):
    records = {}
    with tempfile.TemporaryDirectory(prefix=".retain-observer-", dir=evidence) as staging:
        for role in ROLES:
            source = work / f"build-{role}"
            relative_folder = f"observer-{role}"
            folder = Path(staging) / relative_folder
            folder.mkdir()
            records[role] = {}
            for name in OBSERVER_INPUTS:
                binary = folder / name
                shutil.copyfile(source / name, binary)
                if name == "Vcore_top":
                    binary.chmod(0o700)
                size, sha = binary.stat().st_size, digest(binary)
                check(size > 0 and sha == digest(source / name), f"Observer input changed for {role}/{name}")
                records[role][name] = {"path": f"{relative_folder}/{name}", "bytes": size, "sha256": sha}
            check(records[role]["Vcore_top"]["sha256"] == simulators[role]["sha256"],
                  f"Observer executable differs from measured simulator for {role}")
        for role in ROLES:
            folder = Path(staging) / f"observer-{role}"
            folder.rename(evidence / folder.name)
    return records


def check_matched_runs(receipt, previous):
    check(receipt["status"] in ("complete", "over_cap") and
          all(workload["status"] == receipt["status"] for workload in receipt["workloads"].values()),
          "One or more required workload checks did not complete")
    stock, archived = receipt["cores"]["stock"], previous["cores"]["stock"]
    for key in ("luts", "seed_mhz", "run"):
        check(stock[key] == archived[key], f"Fresh stock {key} differs from the matched campaign")
    for key in ("run", "stock_control"):
        check(receipt["cores"]["candidate"][key] == previous["cores"]["candidate"][key],
              f"EDN candidate {key} differs from the matched campaign")
    for name in WORKLOADS - {"edn"}:
        check(receipt["workloads"][name]["runs"] == previous["workloads"][name]["runs"],
              f"{name} simulator counters differ from the matched campaign")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "measure"))
    parser.add_argument("--baseline-evidence", type=Path, required=True,
                        help="Directory containing the extracted, unmodified prior matched campaign evidence")
    parser.add_argument("--fir-readelf", type=Path, required=True, help="Pinned xPack riscv-none-elf-readelf")
    parser.add_argument("--cad", type=Path, help="Pinned OSS CAD Suite root")
    parser.add_argument("--output", type=Path, help="New durable evidence directory for measurement")
    args = parser.parse_args()
    if args.mode == "measure" and not (args.cad and args.output):
        parser.error("measurement requires --cad and --output")
    if args.mode == "preflight" and args.output:
        parser.error("--output applies to measurement")

    started = time.monotonic()
    cad = args.cad.resolve() if args.cad else None
    evidence = args.output.resolve() if args.output else None
    receipt = {"schema": SCHEMA, "source_commit": SOURCE,
               "max_native_workers": 1, "wall_timeout_seconds": WALL_LIMIT, "stage_timeout_seconds": STAGE_LIMIT,
               "max_sim_cycles": CYCLE_LIMIT, "candidate_builds_spent": 0, "cores": {}, "status": "preflight",
               "best_feasible": 1.0, "winner": "stock"}
    if evidence:
        evidence.mkdir()
        (evidence / "logs").mkdir()
        receipt["retained_simulators"] = {}
        write(evidence / "receipt.json", receipt)
        signal.signal(signal.SIGTERM, interrupt)
    try:
        receipt.update(candidate_provenance())
        with tempfile.TemporaryDirectory(prefix="isaforge-hard-carry-") as scratch:
            work = Path(scratch)
            manifest, files, tools, previous = prepare_comparison(cad, work, receipt, args.baseline_evidence.resolve(),
                                                                  args.fir_readelf.resolve())
            if evidence:
                for name, data in files.items():
                    (evidence / name).write_bytes(data)
                receipt["status"] = "running"
                execute(cad, evidence, work, manifest, tools, receipt, started)
                if receipt["status"] in ("complete", "over_cap"):
                    receipt["retained_simulators"] = retain_simulators(evidence, work, receipt["cores"])
                    receipt["retained_observer_inputs"] = retain_observer_inputs(evidence, work,
                                                                                 receipt["retained_simulators"])
                check_matched_runs(receipt, previous)
            else:
                receipt["status"] = "preflight_passed"
    except (*EVIDENCE_ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        receipt.update(status="inconclusive", error=str(exc), best_feasible=1.0, winner="stock")
        for core in receipt["cores"].values():
            if core["status"] == "running":
                core["status"] = "incomplete"
    finally:
        receipt["elapsed_s"] = time.monotonic() - started
        receipt["stage_worker_cpu_s"] = sum(stage.get("worker_cpu_s", 0) for core in receipt["cores"].values()
                                            for stage in core["stages"].values())
        if evidence:
            write(evidence / "receipt.json", receipt)
        else:
            print(json.dumps(receipt, indent=2, allow_nan=False))
    return int(receipt["status"] not in ("complete", "over_cap", "preflight_passed"))


if __name__ == "__main__":
    raise SystemExit(main())
