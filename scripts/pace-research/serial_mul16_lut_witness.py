"""Emit and verify a constructive standalone LUT4/DFF network for serial signed MUL16."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
MODULE = "pcpi_signed_mul16_serial"
REFERENCE = ROOT / f"hw/engine/prototypes/{MODULE}.v"
BENCH = ROOT / f"hw/engine/prototypes/tb_{MODULE}.sv"
STATES = {"busy": 1, "done": 1, "bit_index": 4, "multiplicand": 16, "product": 32}
ZERO = "1'b0"


def bit(name, index):
    return f"{name}[{index}]"


def mux(select, on_true, on_false):
    return on_true if select else on_false


def network():
    lines = [f"module {MODULE}(input clk, resetn, valid, input [31:0] insn, rs1, rs2,",
             "    output wr, wait_req, ready, output [31:0] rd);"]
    for name, width in STATES.items():
        width_text = "" if width == 1 else f"[{width - 1}:0] "
        lines.append(f"wire {width_text}{name};")

    def lut(name, inputs, function):
        if not 1 <= len(inputs) <= 4:
            raise ValueError(inputs)
        table = 0
        for row in range(16):
            values = [(row >> i) & 1 for i in range(len(inputs))]
            table |= int(function(*values)) << row
        pins = inputs + [ZERO] * (4 - len(inputs))
        ports = ", ".join(f".I{i}({pin})" for i, pin in enumerate(pins))
        lines.append(f"wire {name};")
        lines.append(f"SB_LUT4 #(.LUT_INIT(16'h{table:04x})) lut_{name} ({ports}, .O({name}));")
        return name

    def ff(name, d, q):
        lines.append(f"SB_DFF ff_{name} (.C(clk), .D({d}), .Q({q}));")

    # Compare every fixed encoding bit; rd, rs1 and rs2 fields are free.
    mask, match = 0xfe00707f, 0x0400000b
    fixed = [i for i in range(32) if mask >> i & 1]
    groups = []
    for start in range(0, len(fixed), 4):
        indices = fixed[start:start + 4]
        expected = tuple((match >> i) & 1 for i in indices)
        groups.append(lut(f"decode_{start}", [bit("insn", i) for i in indices],
                          lambda *values: values == expected))
    hit = lut("opcode_hit", groups[:4], lambda *xs: all(xs))
    selected = lut("selected", [hit, *groups[4:], "valid", "resetn"], lambda *xs: all(xs))
    capture = lut("capture", [selected, "busy", "done"], lambda s, b, d: s and not (b or d))
    step = lut("step", [selected, "busy"], lambda s, b: s and b)
    last = lut("last", [bit("bit_index", i) for i in range(4)], lambda *xs: all(xs))
    ff("busy", lut("busy_d", [capture, step, last], lambda c, s, l: c or (s and not l)), "busy")
    ff("done", lut("done_d", [selected, "done", step, last], lambda s, d, t, l: s and (d or t and l)), "done")
    ack = lut("ack", [selected, "done"], lambda s, d: s and d)
    wait = lut("waiting", [selected, "done"], lambda s, d: s and not d)
    lines.extend([f"assign wr = {ack}, ready = {ack}, wait_req = {wait};", "assign rd = product;"])

    # During deselection and after completion the RTL holds the datapath.
    for i in range(16):
        q = bit("multiplicand", i)
        ff(f"x_{i}", lut(f"x_d_{i}", [capture, bit("rs1", i), q], mux), q)

    index_bits = [bit("bit_index", i) for i in range(4)]
    for i, q in enumerate(index_bits):
        incremented = lut(f"inc_{i}", index_bits[:i + 1], lambda *xs: xs[-1] ^ all(xs[:-1]))
        d = lut(f"idx_d_{i}", [capture, step, incremented, q], lambda c, t, v, old: not c and mux(t, v, old))
        ff(f"idx_{i}", d, q)

    # Ripple full adders implement high + (masked multiplicand XOR subtract) + subtract.
    subtract = lut("subtract", [last, bit("product", 0)], lambda l, b: l and b)
    carry = subtract
    sums = []
    terms = []
    for i in range(17):
        high = bit("product", min(16 + i, 31))
        if i < 16:
            terms.append(lut(f"term_{i}", [bit("multiplicand", i), bit("product", 0), subtract],
                             lambda x, b, sub: (x & b) ^ sub))
        inputs = [high, terms[min(i, 15)], carry]
        sums.append(lut(f"sum_{i}", inputs, lambda a, b, c: a ^ b ^ c))
        if i < 16:
            carry = lut(f"carry_{i}", inputs, lambda a, b, c: (a + b + c) >= 2)

    for i in range(32):
        old = bit("product", i)
        shifted = bit("product", i + 1) if i < 15 else sums[i - 15]
        if i < 16:
            held = lut(f"load_{i}", [capture, bit("rs2", i), old], mux)
            d = lut(f"product_d_{i}", [step, shifted, held], mux)
        else:
            d = lut(f"product_d_{i}", [capture, step, shifted, old],
                    lambda c, t, v, q: not c and mux(t, v, q))
        ff(f"product_{i}", d, old)
    return "\n".join([*lines, "endmodule", ""])


def cell_counts(verilog):
    counts = Counter(re.findall(r"^(SB_\w+)\b", verilog, re.MULTILINE))
    if set(counts) != {"SB_LUT4", "SB_DFF"}:
        raise ValueError(f"Unexpected primitives: {counts}")
    return dict(sorted(counts.items()))


def verify(cad, verilog):
    cad = cad.resolve()
    cells = cad / "share/yosys/ice40/cells_sim.v"
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        def run(args):
            result = subprocess.run(args, cwd=work, timeout=30, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(result.stdout[-4000:])
            return result.stdout
        (work / "witness.v").write_text(verilog)
        run([cad / "bin/iverilog", "-g2012", "-s", f"tb_{MODULE}", "-o", "sim",
             cells, "witness.v", BENCH])
        simulation = run([cad / "bin/vvp", "sim"])
        summary = re.search(r"^PASS cases=\d+ iterations=\d+$", simulation, re.MULTILINE)
        if not summary:
            raise ValueError(simulation)
        # Expose each state word in both modules. With arbitrary symbolic inputs
        # and equal current state, require equal next state and output ports.
        state_wires = " ".join(f"{module}/w:{name}" for module in ("ref_impl", "gate_impl") for name in STATES)
        hypotheses = " ".join(f"-set-at 1 cmp_{name} 1" for name in STATES)
        commands = [
            f'read_verilog "{REFERENCE}"', f"rename {MODULE} ref_impl",
            f'read_verilog -defer -DNO_ICE40_DEFAULT_ASSIGNMENTS "{cells}"',
            "read_verilog witness.v", f"rename {MODULE} gate_impl",
            f"expose {state_wires}",
            "miter -equiv -make_outcmp ref_impl gate_impl miter",
            "hierarchy -check -top miter", "proc", "flatten", "setattr -unset init w:*", "opt_clean",
            f"sat -verify -seq 1 {hypotheses} -prove trigger 0 miter",
            f"sat -verify -seq 2 {hypotheses} -prove-skip 1 -prove trigger 0 miter",
        ]
        (work / "check.ys").write_text("\n".join(commands) + "\n")
        formal = run([cad / "bin/yosys", "-s", "check.ys"])
        success = "SAT proof finished - no model found: SUCCESS!"
        if formal.count(success) != 2 or formal.count("No constraints for initial state found.") != 2:
            raise ValueError(formal[-3000:])
        return {
            "schema": "isaforge.serial_mul16_lut_witness.v1",
            "scope": "Constructive standalone LUT4 and plain D flip-flop bound. Integrated area and routed timing are unmeasured.",
            "module": MODULE, "cell_counts": cell_counts(verilog),
            "netlist_sha256": sha256(verilog.encode()).hexdigest(),
            "reference_sha256": sha256(REFERENCE.read_bytes()).hexdigest(),
            "testbench_sha256": sha256(BENCH.read_bytes()).hexdigest(),
            "primitive_model_sha256": sha256(cells.read_bytes()).hexdigest(),
            "icarus_version": run([cad / "bin/iverilog", "-V"]).splitlines()[0].strip(),
            "yosys_version": run([cad / "bin/yosys", "-V"]).strip(),
            "testbench_result": summary.group(),
            "state_widths": STATES, "sat_result": success,
            "sat_properties": [
                "For arbitrary equal current state and inputs, all current output ports agree.",
                "For arbitrary equal current state and inputs, all 54 next-state bits and the next cycle's output ports agree.",
            ],
            "unconstrained_initial_state": True,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emit", type=Path, help="write optional port-compatible structural Verilog")
    parser.add_argument("--verify", type=Path, metavar="OSS_CAD_SUITE", help="simulate and SAT-check, emitting a JSON receipt")
    args = parser.parse_args()
    verilog = network()
    if args.emit:
        args.emit.write_text(verilog)
    if args.verify:
        print(json.dumps(verify(args.verify, verilog), indent=2))
    elif not args.emit:
        print(verilog, end="")


if __name__ == "__main__":
    main()
