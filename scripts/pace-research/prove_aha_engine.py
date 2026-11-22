"""Prove AHA-Mont64 single-slot PCPI aliasing against the archived two-slot engine."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
BUILDS = {
    "singleton": ("ec5462b8cfca", "07d32f3e5d3eb78efdff020b9bf20faaee94bcd0"),
    "pair": ("bd4b30362fb1", "ca721229e7f584d0d6704a07c9288e8be343fb41"),
}
SOURCES = ("hw/engine/units.py", "hw/isaforge/__init__.py", "hw/isaforge/features.py", "hw/isaforge/rtl.py")
GENERATOR = """
import json
import sys
import units
from pathlib import Path
manifest = json.loads(Path('receipt.json').read_text())
slots = manifest['slots']
assert units.plan(slots, '--allow-mul' in sys.argv)['id'] == manifest['id']
rtl = ''.join(units.generate_rtl(s['formula'], s['module']) for s in slots)
Path('engine.v').write_text(rtl + units.decoder(manifest))
"""
MITER = """
module miter(input clk, resetn, valid, input [31:0] insn, rs1, rs2,
             output same_state, same_outputs, ok);
    wire is_alias = (insn & 32'hfe00707f) == 32'h0400100b;
    wire [31:0] translated = is_alias ? (insn & ~32'h00001000) : insn;
    wire [31:0] s_rd, p_rd, s_result, p_result;
    wire s_active, p_active;
    wire [2:0] s_ack, p_ack;
    singleton s(.clk(clk), .resetn(resetn), .valid(valid), .insn(translated),
                .rs1(rs1), .rs2(rs2), .wr(s_ack[0]), .wait_req(s_ack[1]), .ready(s_ack[2]),
                .rd(s_rd), .active(s_active), .result(s_result));
    pair p(.clk(clk), .resetn(resetn), .valid(valid), .insn(insn),
           .rs1(rs1), .rs2(rs2), .wr(p_ack[0]), .wait_req(p_ack[1]), .ready(p_ack[2]),
           .rd(p_rd), .active(p_active), .result(p_result));
    assign same_state = {s_active,s_result} == {p_active,p_result};
    assign same_outputs = {s_ack,s_rd} == {p_ack,p_rd};
    assign ok = same_state && same_outputs;
endmodule
"""


def archived_source(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT, timeout=15)


def generate(directory, build, revision, *, program="aha-mont64", allow_mul=False):
    directory.mkdir()
    hashes = {}
    for path in SOURCES:
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        data = archived_source(revision, path)
        target.write_bytes(data)
        hashes[path] = hashlib.sha256(data).hexdigest()
    path = f"hw/engine/results/builds/{build}.json"
    data = archived_source(revision, path)
    (directory / "receipt.json").write_bytes(data)
    receipt = json.loads(data)
    assert receipt["id"] == build
    assert set(receipt["microtest"]["cycles_per_insn"].values()) == {5.0}
    assert receipt["programs"][program]["verified"]
    subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, 'hw/engine')\n" + GENERATOR,
                    *(["--allow-mul"] if allow_mul else [])],
                   cwd=directory, check=True, timeout=30)
    return {"id": build, "revision": revision, "generator_source_sha256": hashes,
            "receipt_sha256": hashlib.sha256(data).hexdigest(),
            "regenerated_rtl_sha256": hashlib.sha256((directory / "engine.v").read_bytes()).hexdigest(),
            "archived_core_cycles_per_instruction": receipt["microtest"]["cycles_per_insn"]}


def prove(yosys):
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        builds = {}
        script = []
        for name, (build, revision) in BUILDS.items():
            builds[name] = generate(directory / name, build, revision)
            script.extend([f"read_verilog {name}/engine.v", "hierarchy -top pcpi_engine", "proc",
                           "expose pcpi_engine/w:active pcpi_engine/w:result", "flatten",
                           f"rename pcpi_engine {name}", f"design -stash {name}"])
        script.extend([f"design -copy-from {name} {name}" for name in BUILDS])
        script += ["read_verilog miter.v", "prep -top miter -flatten"]
        checks = {
            "reset_establishes_relation": "sat -verify -seq 2 -set-at 1 resetn 0 -prove ok 1 -prove-skip 1",
            "arbitrary_related_state_outputs": "sat -verify -seq 1 -set-at 1 same_state 1 -prove same_outputs 1",
            "arbitrary_related_state_step": "sat -verify -seq 2 -set-at 1 same_state 1 -prove ok 1 -prove-skip 1",
        }
        modes = [
            (MITER, list(checks.values())),
            (MITER.replace(".insn(translated)", ".insn(insn)"),
             ["sat -falsify -seq 1 -set-at 1 same_state 1 -prove same_outputs 1"]),
            (MITER.replace(".rs1(rs1), .rs2(rs2)", ".rs1(rs2), .rs2(rs1)", 1),
             ["sat -falsify -seq 2 -set-at 1 same_state 1 -prove ok 1 -prove-skip 1"]),
        ]
        for miter, commands in modes:
            (directory / "miter.v").write_text(miter)
            (directory / "check.ys").write_text("\n".join(script + commands) + "\n")
            subprocess.run([yosys, "-Q", "-q", "-s", "check.ys"], cwd=directory, check=True, timeout=30)
    return {"builds": builds, "yosys": subprocess.check_output([yosys, "-V"], text=True, timeout=15).strip(),
            "proofs": list(checks), "counterexamples": ["missing_funct3_remap", "swapped_singleton_operands"],
            "scope": "External PCPI outputs wr, wait_req, ready and rd after synchronous reset for every subsequent input sequence. Full-core timing, source placement, the remapped firmware and integrated execution are outside the miter."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", default="yosys")
    print(json.dumps(prove(parser.parse_args().yosys), indent=2))
