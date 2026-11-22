"""Map and verify a development-only hard-carry serial multiplier."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from serial_mul16_lut_witness import BENCH, MODULE, REFERENCE, ROOT, STATES, network

WITNESS = ROOT / "results/cpu-node-pace/narrow-multiply/serial-lut-witness.json"
CARRY_LUT = re.compile(
    r"^SB_LUT4 #\(\.LUT_INIT\(16'he8e8\)\) lut_carry_(\d+) "
    r"\(\.I0\(([^)]+)\), \.I1\(([^)]+)\), \.I2\(([^)]+)\), \.I3\(1'b0\), "
    r"\.O\((carry_\d+)\)\);$", re.MULTILINE,
)


def digest(data):
    return sha256(data).hexdigest()


def hard_carry(baseline):
    """Replace each carry LUT, keeping every original sum and state element."""
    def replace(match):
        index, a, b, ci, co = match.groups()
        return f"SB_CARRY hard_carry_{index} (.I0({a}), .I1({b}), .CI({ci}), .CO({co}));"

    result, changed = CARRY_LUT.subn(replace, baseline)
    if changed != 16:
        raise ValueError(f"Expected sixteen serial carry generators, found {changed}")
    return result


def route_evidence(routes):
    """Bind the optimization to the first five archived candidate routes."""
    reports = []
    for seed in range(1, 6):
        path = routes / f"candidate-seed{seed}.json"
        raw = path.read_bytes()
        paths = json.loads(raw)["critical_paths"]
        sync, = (item for item in paths if item["from"] == item["to"] and item["from"].startswith("posedge "))
        stages = [sync["path"][0]["from"]["cell"], *(
            stage["to"]["cell"] for stage in sync["path"] if stage["type"] in ("logic", "setup")
        )]
        stages = [cell.rsplit(".", 1)[-1] for cell in stages]
        expected = ["lut_idx_d_0_LC", "lut_last_LC", "lut_subtract_LC", "lut_term_0_LC",
                    *(f"lut_carry_{i}_LC" for i in range(16)), "lut_sum_16_LC", "lut_product_d_31_LC"]
        if stages != expected:
            raise ValueError(f"Baseline registered path differs in seed {seed}: {stages}")
        reports.append({"seed": seed, "sha256": digest(raw), "synchronous_stages": stages,
                        "path_delay_ns": sum(stage["delay"] for stage in sync["path"])})
    return reports


def audit(cad, routes, emitted):
    baseline = network()
    witness = json.loads(WITNESS.read_bytes())
    if digest(baseline.encode()) != witness["netlist_sha256"]:
        raise ValueError("Frozen serial multiplier generation changed")
    if (routes / "signed_mul16.v").exists() and (routes / "signed_mul16.v").read_text() != baseline:
        raise ValueError("Routed candidate RTL differs from frozen witness")
    paths = route_evidence(routes)
    variant = hard_carry(baseline)
    cells = cad / "share/yosys/ice40/cells_sim.v"
    if digest(cells.read_bytes()) != witness["primitive_model_sha256"]:
        raise ValueError("Use the iCE40 model from the frozen witness toolchain")
    timings = {}
    with tempfile.TemporaryDirectory(prefix="serial-carry-") as temporary:
        work = Path(temporary)

        def run(stage, tool, *arguments):
            start = time.monotonic()
            result = subprocess.run([cad / "bin" / tool, *arguments], cwd=work, timeout=25, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            timings[stage] = time.monotonic() - start
            if result.returncode:
                raise RuntimeError(f"{stage}: {result.stdout[-4000:]}")
            return result.stdout

        (work / "carry.v").write_text(variant)
        state_wires = " ".join(f"{module}/w:{name}" for module in ("ref_impl", "gate_impl") for name in STATES)
        hypotheses = " ".join(f"-set-at 1 cmp_{name} 1" for name in STATES)
        (work / "equivalence.ys").write_text("\n".join([
            f'read_verilog "{REFERENCE}"', f"rename {MODULE} ref_impl",
            f'read_verilog -defer -DNO_ICE40_DEFAULT_ASSIGNMENTS "{cells}"',
            "read_verilog carry.v", f"rename {MODULE} gate_impl",
            f"expose {state_wires}", "miter -equiv -make_outcmp ref_impl gate_impl miter",
            "hierarchy -check -top miter", "proc", "flatten", "setattr -unset init w:*", "opt_clean",
            f"sat -verify -seq 1 {hypotheses} -prove trigger 0 miter",
            f"sat -verify -seq 2 {hypotheses} -prove-skip 1 -prove trigger 0 miter",
        ]) + "\n")
        proof = run("sat", "yosys", "-s", "equivalence.ys")
        success = "SAT proof finished - no model found: SUCCESS!"
        if proof.count(success) != 2 or proof.count("No constraints for initial state found.") != 2:
            raise ValueError("Both arbitrary-state proofs must succeed")
        run("isolated_map", "yosys", "-p",
            f"read_verilog carry.v; synth_ice40 -top {MODULE} -json mapped.json; write_verilog -noattr mapped.v")
        mapped = (work / "mapped.json").read_bytes()
        netlist = json.loads(mapped)["modules"][MODULE]["cells"]
        counts = Counter(cell["type"] for cell in netlist.values())
        if counts["SB_CARRY"] != 16:
            raise ValueError(f"Expected sixteen hard carries in isolated mapping: {counts}")
        chain = [netlist[f"hard_carry_{index}"]["connections"] for index in range(16)]
        if any(prior["CO"] != following["CI"] for prior, following in zip(chain, chain[1:])):
            raise ValueError("Isolated mapping did not preserve the carry chain")
        run("microbench_compile", "iverilog", "-g2012", "-s", f"tb_{MODULE}", "-o", "sim",
            cells, "mapped.v", BENCH)
        sim = run("microbench", "vvp", "sim")
        verdict = "PASS cases=4145 iterations=16"
        if verdict not in sim.splitlines():
            raise ValueError(sim)
        yosys = run("yosys_version", "yosys", "-V").strip()

    if emitted:
        emitted.write_text(variant)
    return {
        "schema": "isaforge.shared-serial-hard-carry-development-v1",
        "scope": "Development-only technology map of the standalone unit. No placement, routing, integrated area or speedup.",
        "frozen_baseline_rtl_sha256": witness["netlist_sha256"],
        "development_rtl_sha256": digest(variant.encode()),
        "isolated_mapped_json_sha256": digest(mapped),
        "routed_baseline_evidence": paths,
        "frozen_standalone_primitives": witness["cell_counts"],
        "development_mapped_primitives": dict(sorted(counts.items())),
        "lut4_difference": counts["SB_LUT4"] - witness["cell_counts"]["SB_LUT4"],
        "hard_carries_in_one_chain": len(chain),
        "verification": {
            "testbench_sha256": digest(BENCH.read_bytes()),
            "reference_sha256": digest(REFERENCE.read_bytes()),
            "primitive_model_sha256": digest(cells.read_bytes()),
            "mapped_microbench": verdict,
            "transactions": {"signed_boundary_pairs": 49, "deterministic_random_pairs": 4096},
            "wait_before_ack": "16 iteration edges after operand-capture edge",
            "clock_edges_capture_through_ready_inclusive": 17,
            "formal": "Equal ports and all 54 next-state bits for equal arbitrary current state and primary inputs",
        },
        "yosys_version": yosys,
        "worker_cpu": next(iter(os.sched_getaffinity(0))),
        "stage_wall_seconds": timings,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--routes", type=Path, required=True)
    parser.add_argument("--emit", type=Path, help="Export the development Verilog")
    args = parser.parse_args()
    if len(os.sched_getaffinity(0)) != 1:
        parser.error("Pin the native assay to one allocated CPU")
    print(json.dumps(audit(args.cad.resolve(), args.routes, args.emit), indent=2))
