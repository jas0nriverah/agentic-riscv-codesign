"""Run the production signed-16 site proof on authenticated stock firmware and ordered PCs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.engine.find_signed16_multiply import FORMULA, analyze
from hw.engine.stock_elf import read_elf

RESULTS = ROOT / "results/cpu-node-pace"


def digest(data):
    return sha256(data).hexdigest()


def scan(elf, flat, trace, program, prefix, expected_flat, expected_trace, cycles, out):
    if (digest(flat), digest(trace)) != (expected_flat, expected_trace):
        raise ValueError(f"Unmatched stock input for {prefix}")
    _, receipt = analyze(elf, trace, program, flat)
    (out / f"{prefix}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    sites = receipt["sites"]
    return dict(program=program, baseline_cycles=cycles, stock_flat_sha256=expected_flat,
                timed_pcs_sha256=expected_trace, timed_mul=receipt["timed_mul_executions"],
                certified_sites=len(sites), certified_executions=sum(site["runs"] for site in sites),
                unsupported_control=receipt.get("unsupported_control_flow"),
                candidate_flat_sha256=receipt["patched_flat_sha256_by_formula"].get(FORMULA))


def transfer(archive, fir, blocked, four, typed, out):
    out.mkdir(exist_ok=False)
    rows = {}
    for pin in sorted((RESULTS / "early-capture/transfer").glob("*.json")):
        d = json.loads(pin.read_bytes())
        name = d["program"]
        source = archive / name
        rows[name] = scan((source / "stock-pico.elf").read_bytes(), (source / "stock-pico.bin").read_bytes(),
                          (source / "stock.pcs").read_bytes(), name, name, d["stock_flat_sha256"],
                          d["stock_roi_pcs_sha256"], d["stock_cpu"]["window_cycles"], out)

    sw = RESULTS / "software"
    pin = json.loads((sw / "edn-fir-unroll.json").read_bytes())["variants"]["unrolled"]
    # FIR exports a Spike-startup ELF and a Pico-startup flat file differing only at mtvec.
    elf = (fir / "double.elf").read_bytes()
    flat = (fir / "pico.bin").read_bytes()
    linked = read_elf(elf)
    if (digest(elf) != pin["elf_sha256"] or linked.text_base != linked.flat_base
            or len(flat) != len(linked.flat) or linked.flat[:8] != flat[:8] or linked.flat[12:] != flat[12:]):
        raise ValueError("FIR ELF and flat differ outside the pinned startup change")
    offset = linked.text_offset + 8
    pico_elf = elf[:offset] + flat[8:12] + elf[offset + 4:]
    rows["edn-fir"] = scan(pico_elf, flat, (fir / "pico.pcs").read_bytes(), "edn", "edn-fir",
                           pin["pico_flat_sha256"], pin["pico_roi_pcs_sha256"], pin["stock_cpu"]["window_cycles"], out)
    expected = json.loads((RESULTS / "narrow-multiply/shared-fir-preflight.json").read_bytes())
    patch = expected["workloads"]["edn-fir-unrolled"]["files_sha256"]["edn-fir-signed16.bin"]
    if rows["edn-fir"]["candidate_flat_sha256"] != patch:
        raise ValueError("Generic FIR placement differs from the functionally verified serial firmware")
    pin = json.loads((sw / "matmult-two-column.json").read_bytes())["rows"]["blocked"]
    rows["matmult-blocked"] = scan((blocked / "pico.elf").read_bytes(), (blocked / "pico.bin").read_bytes(),
                                   (blocked / "pico.pcs").read_bytes(), "matmult-int", "matmult-blocked",
                                   pin["stock_flat_sha256"], pin["stock_roi_pcs_sha256"],
                                   pin["stock_cpu"]["window_cycles"], out)
    measured_four = json.loads((sw / "matmult-four-column.json").read_bytes())["rows"]["4"]
    measured_typed = json.loads((sw / "matmult-four-column-typed.json").read_bytes())
    for source, label, flat_sha, trace_sha, cycles in (
        (four, "matmult-four-column", measured_four["stock_flat_sha256"], measured_four["stock_roi_pcs_sha256"],
         measured_four["stock_cpu"]["window_cycles"]),
        (typed, "matmult-typed", measured_typed["pico_flat_sha256"], measured_typed["spike"]["roi_pcs_sha256"],
         measured_typed["stock_after"]["window_cycles"]),
    ):
        rows[label] = scan((source / "pico.elf").read_bytes(), (source / "pico.bin").read_bytes(),
                           (source / "pico.pcs").read_bytes(), "matmult-int", label, flat_sha, trace_sha, cycles, out)
    typed_patch = json.loads((sw / "matmult-four-column-typed-serial.json").read_bytes())
    if rows["matmult-typed"]["candidate_flat_sha256"] != typed_patch["patched_pico_flat_sha256"]:
        raise ValueError("Typed stock proof differs from the exact Spike-verified firmware")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("archive", "fir", "blocked", "four", "typed", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(transfer(**vars(args)), indent=2))
