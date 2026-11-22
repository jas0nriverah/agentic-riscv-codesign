"""Measure a single signed-16 source annotation on four-column stock matmult-int."""

import argparse
import json
import os
from pathlib import Path
from time import monotonic

from hw.engine import find_signed16_multiply, operand_widths, stock_sites
from matmult_four_column import RESULTS, audit, cpu_seconds
from matmult_software import OBSERVER, compile_program, file_digest, require, run, run_spike, verify_assembly_tools

SOFTWARE = RESULTS / "software"
PROTOCOL = SOFTWARE / "matmult-four-column-typed.protocol.json"
PROTOCOL_SHA256 = "d3e5007d4767d9127b9efe6d9d99f0e5d645d0ab0c79f91d284eaad4c04f1289"


def annotate(stock):
    header = "#include <string.h>"
    source = "long a = A[row][index];"
    terms = [f"a * B[index][col{suffix}]" for suffix in ("", " + 1", " + 2", " + 3")]
    for original in (header, source, *terms):
        require(stock.count(original) == 1, f"Expected one source anchor {original}")
    stock = stock.replace(header, header + "\n#include <stdint.h>")
    stock = stock.replace(source, "long a = (int16_t) A[row][index];")
    for term in terms:
        stock = stock.replace(term, term.replace("a * ", "a * (int16_t) "))
    return stock


def measure(args):
    start, start_cpu = monotonic(), cpu_seconds()
    require(os.environ.get("SLURM_JOB_ID") == "7241215" and os.sched_getaffinity(0) == {5}
            and not any(args.work.iterdir()), "Use CPU5 of allocation 7241215 and an empty work directory")
    require(file_digest(PROTOCOL) == PROTOCOL_SHA256, "Frozen typed protocol differs")
    protocol = json.loads(PROTOCOL.read_bytes())
    reference_file = SOFTWARE / "matmult-four-column.json"
    require(file_digest(reference_file) == protocol["reference_stock_measurement_sha256"], "Wrong stock receipt")
    reference = json.loads(reference_file.read_bytes())
    stock = reference["rows"]["4"]
    stock_cycles = stock["stock_cpu"]["window_cycles"]
    require(stock_cycles == protocol["reference_stock_window_cycles"], "Wrong stock cycle reference")
    require(file_digest(args.source) == protocol["reference_source_sha256"] == stock["source_sha256"],
            "Wrong four-column source")
    verify_assembly_tools(args.cross)
    require(file_digest(args.observer) == OBSERVER == reference["observer_sha256"]
            and file_digest(args.spike) == reference["spike_sha256"], "Wrong retained simulator")

    work = args.work / "typed"
    elf, labels, flat = compile_program(annotate(args.source.read_text()), args, work)
    pcs = work / "pico.pcs"
    observed = json.loads(run(args.observer, work / "pico.bin",
                              *(hex(labels[key]) for key in ("tohost", "instret_start", "instret_stop")),
                              "100000000", pcs))
    require(observed["error"] is None and observed["exit_word"] == 1, "Pico benchmark verifier failed")
    trace = work / "spike.log"
    run_spike(args.spike, elf, trace)
    audited = audit(trace, labels, 4)
    require(audited["roi_pcs_sha256"] == file_digest(pcs)
            and audited["counts"]["retired"] + 1 == observed["instret"],
            "Pico and Spike timed retirements differ")
    require(audited["matrices_sha256"] == stock["spike"]["matrices_sha256"],
            "Typed matrix stream differs from the archived stock stream")

    pico_elf = work / "pico.elf"
    objdump = args.cross / "riscv-none-elf-objdump"
    listing = run(objdump, "-d", "--disassemble=multiply_benchmark", pico_elf).decode("ascii")
    (work / "private.dis").write_text(listing)
    loads = [{"pc": f"0x{pc.strip().removesuffix(':')}", "opcode": mnemonic, "operands": operands.strip()}
             for line in listing.splitlines() if len(fields := line.split("\t")) == 4
             for pc, _, mnemonic, operands in [fields] if mnemonic in ("lh", "lhu", "lw")]
    try:
        _, proof = find_signed16_multiply.analyze(pico_elf.read_bytes(), pcs.read_bytes(), "matmult-int", flat)
    except ValueError as error:
        proof = {"sites": [], "analysis_error": str(error)}
    (work / "signed16-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    certified = {hex(site["pc"]): site["runs"] for site in proof["sites"]}
    exact_proof = (len(certified) == 4 and certified == audited["timed_mul_sites"]
                   and sum(certified.values()) == audited["counts"]["products"])
    typed_cycles = observed["window_cycles"]
    return {
        "protocol_sha256": PROTOCOL_SHA256, "reference_measurement_sha256": file_digest(reference_file),
        "runner_sha256": file_digest(Path(__file__)),
        "analysis_source_sha256": {Path(module.__file__).name: file_digest(Path(module.__file__))
                                   for module in (find_signed16_multiply, operand_widths, stock_sites)},
        "allocation_id": os.environ["SLURM_JOB_ID"], "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "observer_sha256": OBSERVER, "spike_sha256": reference["spike_sha256"],
        "source_sha256": file_digest(work / "matmult-int.c"), "pico_elf_sha256": file_digest(pico_elf),
        "spike_elf_sha256": file_digest(elf), "pico_flat_sha256": file_digest(work / "pico.bin"),
        "flat_bytes": len(flat), "stock_before": stock["stock_cpu"], "stock_after": observed, "spike": audited,
        "private_loads": loads, "generic_signed16_proof": proof, "full_generic_site_coverage": exact_proof,
        "window_cycles_saved": stock_cycles - typed_cycles, "stock_speedup": stock_cycles / typed_cycles,
        "chosen_firmware": "typed-four-column" if exact_proof and typed_cycles <= stock_cycles else "four-column",
        "candidate_core_simulations": 0, "hardware_builds": 0,
        "elapsed_seconds": monotonic() - start, "cpu_seconds": cpu_seconds() - start_cpu,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "work", "cross", "embench", "observer", "spike"):
        parser.add_argument("--" + key, required=True, type=lambda value: Path(value).resolve())
    print(json.dumps(measure(parser.parse_args()), indent=2, allow_nan=False))
