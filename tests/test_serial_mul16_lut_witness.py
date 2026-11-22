"""Verify reproducibility and independently interpret the emitted primitive wiring."""

from hashlib import sha256
import json
import random
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
import serial_mul16_lut_witness as witness


class SerialMul16WitnessTests(unittest.TestCase):
    def test_retained_witness_identity(self):
        receipt = json.loads((ROOT / "results/cpu-node-pace/narrow-multiply/serial-lut-witness.json").read_text())
        verilog = witness.network()
        assert receipt["netlist_sha256"] == sha256(verilog.encode()).hexdigest()
        assert receipt["reference_sha256"] == sha256(witness.REFERENCE.read_bytes()).hexdigest()
        assert receipt["testbench_sha256"] == sha256(witness.BENCH.read_bytes()).hexdigest()
        assert witness.cell_counts(verilog) == receipt["cell_counts"] == {"SB_LUT4": 136, "SB_DFF": 54}


    def test_arbitrary_one_step(self):
        verilog = witness.network()
        luts, flops = [], []
        for line in verilog.splitlines():
            if line.startswith("SB_LUT4 "):
                table = int(re.search(r"16'h([0-9a-f]+)", line)[1], 16)
                inputs = re.findall(r"\.I[0-3]\(([^)]+)\)", line)
                output = re.search(r"\.O\((\w+)\)", line)[1]
                luts.append((output, table, inputs))
            if line.startswith("SB_DFF "):
                d, q = re.search(r"\.D\((\w+)\), \.Q\(([^)]+)\)", line).groups()
                flops.append((q, d))
        rng = random.Random(20261122)
        ports = {"insn": 32, "rs1": 32, "rs2": 32, "resetn": 1, "valid": 1}
        widths = {**witness.STATES, **ports}
        for sample in range(512):
            state = {name: rng.getrandbits(width) for name, width in widths.items()}
            if sample % 2 == 0:
                state["insn"] = (state["insn"] & ~0xfe00707f) | 0x0400000b
                state["resetn"] = state["valid"] = 1
            if sample % 4 == 0:
                state["bit_index"] = 15
            bits = {"1'b0": 0}
            for name, width in widths.items():
                for i in range(width):
                    bits[name if width == 1 else f"{name}[{i}]"] = state[name] >> i & 1
            for output, table, inputs in luts:
                address = sum(bits[signal] << n for n, signal in enumerate(inputs))
                bits[output] = (table >> address) & 1
            selected = state["resetn"] and state["valid"] and (state["insn"] & 0xfe00707f) == 0x0400000b
            assert bits["ack"] == bool(selected and state["done"])
            assert bits["waiting"] == bool(selected and not state["done"])
            expected = dict(state)
            if not selected:
                expected.update(busy=0, done=0)
            elif not state["busy"] and not state["done"]:
                expected.update(busy=1, product=state["rs2"] & 65535,
                                multiplicand=state["rs1"] & 65535, bit_index=0)
            elif state["busy"]:
                product = state["product"]
                last = state["bit_index"] == 15
                signed_high = ((product >> 16) ^ 32768) - 32768
                signed_x = (state["multiplicand"] ^ 32768) - 32768
                term = (product & 1) * (-signed_x if last else signed_x)
                expected["product"] = (((signed_high + term) << 15) | ((product & 65535) >> 1)) & 0xffffffff
                expected["bit_index"] = (state["bit_index"] + 1) & 15
                if last:
                    expected.update(busy=0, done=1)
            for q, d in flops:
                name, _, index = q.partition("[")
                position = int(index[:-1]) if index else 0
                assert bits[d] == (expected[name] >> position) & 1
