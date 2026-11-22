"""Regression tests for the offline PACE SHA-256 receipt audit."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from scripts.validate_cpu_sha256 import (
    ALLOCATION, ARCHIVE, PROTOCOL, PROTOCOL_INPUT, SEEDS, SIGMA, frozen_candidates,
    load_run_inputs, read_json, stage_totals, validate_clocks, validate_evidence,
)


class ReceiptAuditTests(unittest.TestCase):
    def test_replica_inputs_allow_only_cpu_allocation_change(self):
        protocol = read_json(PROTOCOL)
        allocation = read_json(ALLOCATION)
        protocol["native_budget"]["allocation_id"] = "9999999"
        allocation["slurm"]["JobIDRaw"] = "9999999"
        allocation["host"] = "replica.pace.gatech.edu"
        with TemporaryDirectory() as temp:
            protocol_path, allocation_path = (Path(temp) / name for name in ("protocol.json", "allocation.json"))

            def write_inputs():
                protocol_path.write_text(json.dumps(protocol))
                allocation["input_sha256"][PROTOCOL_INPUT] = sha256(protocol_path.read_bytes()).hexdigest()
                allocation_path.write_text(json.dumps(allocation))

            write_inputs()
            self.assertEqual(load_run_inputs(protocol_path, allocation_path)[:2], (protocol, allocation))

            protocol["routing_seeds"][0] = 11
            write_inputs()
            with self.assertRaisesRegex(ValueError, "Only the allocation ID may change"):
                load_run_inputs(protocol_path, allocation_path)
            protocol["routing_seeds"][0] = 1
            allocation["slurm"]["AllocTRES"] += ",gres/gpu=1"
            write_inputs()
            with self.assertRaisesRegex(ValueError, "CPU-only PACE ICE"):
                load_run_inputs(protocol_path, allocation_path)
            allocation["slurm"]["AllocTRES"] = read_json(ALLOCATION)["slurm"]["AllocTRES"]
            allocation["input_sha256"]["hw/synth/core_top.pcf"] = "a" * 64
            write_inputs()
            with self.assertRaisesRegex(ValueError, "changes frozen scientific inputs"):
                load_run_inputs(protocol_path, allocation_path)

    def test_frozen_candidates_are_independently_reconciled(self):
        candidates = frozen_candidates(read_json(SIGMA), read_json(ARCHIVE))
        for name, candidate in candidates.items():
            with self.subTest(name=name):
                self.assertEqual(len(candidate["sites"]), 24)
                self.assertEqual(sum(runs for _, runs in candidate["sites"]), 60_800)
                self.assertEqual({len(pcs) for pcs, _ in candidate["sites"]}, {candidate["size"]})
        self.assertEqual(candidates["incumbent"]["expected_cycles"], 19_060_586)
        self.assertEqual(candidates["sum1"]["expected_cycles"], 16_202_986)

    def test_clock_and_single_cpu_checks(self):
        core = {
            "seed_mhz": {seed: 62.125 for seed in SEEDS},
            "seed_report_sha256": {seed: "a" * 64 for seed in SEEDS},
            "median_mhz": 62.125, "luts": 2439,
        }
        self.assertEqual(validate_clocks(core, "stock"), 62.125)
        wrong = deepcopy(core)
        wrong["median_mhz"] = 62.13
        with self.assertRaisesRegex(ValueError, "median clock differs"):
            validate_clocks(wrong, "stock")
        core["seed_mhz"].pop("10")
        with self.assertRaisesRegex(ValueError, "seeds 1 through 10"):
            validate_clocks(core, "stock")

        phase = {"wall_s": 2.0, "user_s": 1.7, "system_s": 0.2, "exit_code": 0}
        self.assertAlmostEqual(stage_totals({"map": phase}, "stock")["worker_cpu_s"], 1.9)
        with self.assertRaisesRegex(ValueError, "exceeds single-worker wall time"):
            stage_totals({"map": {**phase, "user_s": 2.0}}, "stock")

    def test_evidence_recomputes_luts_and_checks_route_constraint(self):
        stock_image, finder = b"stock", b"finder"
        log = b"nextpnr-ice40 --hx8k --package ct256 --pcf hw/synth/core_top.pcf --freq 12 --seed 1 --threads 1"
        stock_run = {"window_cycles": 100}
        netlist = {"modules": {"top": {"cells": {"n": {"type": "SB_LUT4"}}}}}
        route = {"fmax": {"clk": {"constraint": 12, "achieved": 62.125}}}

        def encode(value):
            return json.dumps(value).encode()

        def digest(data):
            return sha256(data).hexdigest()

        files = {
            "work/generated/hw/programs/nettle-sha256.bin": stock_image,
            "work/generated/hw/programs/nettle-sha256.elf": b"elf",
            "work/generated/hw/engine/finder/nettle-sha256.json": finder,
            "logs/stock-route_seed1.log": log,
            "work/generated/hw/synth/core_top.json": encode(netlist),
            "work/generated/hw/route/seed1/report.json": encode(route),
            "work/generated/hw/runs/nettle-sha256.json": encode(stock_run),
            "work/hw/synth/core_top.pcf": b"pins",
            "work/hw/synth/ice40.ys": b"stock script",
        }
        receipt = {
            "input_sha256": {"stock_bin": digest(stock_image), "stock_elf": digest(b"elf"), "finder": digest(finder)},
            "constraint_mhz": 12,
            "source_sha256": {
                "hw/synth/core_top.pcf": digest(b"pins"),
                "hw/synth/ice40.ys": digest(b"stock script"),
            },
            "cores": {"stock": {
                "stages": {"route_seed1": {"log_sha256": digest(log)}},
                "runs": {"stock": stock_run}, "luts": 1, "mapped_netlist_sha256": digest(encode(netlist)),
                "seed_mhz": {"1": 62.125}, "seed_report_sha256": {"1": digest(encode(route))},
            }},
        }
        with TemporaryDirectory() as temp:
            path = Path(temp) / "evidence.tar.xz"
            with tarfile.open(path, "w:xz") as archive:
                for name, data in files.items():
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    archive.addfile(info, BytesIO(data))
            validate_evidence(path, receipt)
            receipt["constraint_mhz"] = 13
            with self.assertRaisesRegex(ValueError, "Route constraint differs"):
                validate_evidence(path, receipt)
            receipt["constraint_mhz"] = 12
            receipt["cores"]["stock"]["luts"] = 2
            with self.assertRaisesRegex(ValueError, "Mapped LUT4 count differs"):
                validate_evidence(path, receipt)


if __name__ == "__main__":
    unittest.main()
