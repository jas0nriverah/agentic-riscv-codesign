"""Reconstruct the EDN serial singleton and two verified firmware images from committed inputs."""

import argparse
import json
from pathlib import Path

from edn_narrow_execution import control_flats, patch_muls
from edn_narrow_headroom import DIRECTORY, EXPERIMENT, ROOT, SOFTWARE, digest, read
from serial_mul16_lut_witness import network
from stock_double import export_verified


def prepare():
    decision = read(EXPERIMENT / "headroom.json")
    witness = read(EXPERIMENT / "serial-lut-witness.json")
    proof = read(SOFTWARE / "edn-narrow-multiply.json")
    execution = read(SOFTWARE / "edn-narrow-execution.json")
    stock = read(SOFTWARE / "edn-stock-double.json")
    pins = execution["provenance"]
    replay = execution["replay"]
    if (replay["status"] != "verified" or not replay["all_ordered_commit_effects_equal"]
            or digest((SOFTWARE / "edn-narrow-multiply.json").read_bytes()) != pins["static_proof_sha256"]
            or digest((SOFTWARE / "edn-stock-double.json").read_bytes()) != pins["control_receipt_sha256"]):
        raise ValueError("Missing matching program verification")
    size = stock["text"]["size"]
    _, stock_flat = control_flats(read(DIRECTORY / "stock-shifts/edn-source.json"), stock, size)
    sites = {s["pc"]: s["word"] for s in proof["variants"]["upgraded_pico"]["sites"] if s["signed16_pair"] and s["roi_hits"]}
    if set(sites) != {int(pc, 16) for pc in replay["patched_sites"]}:
        raise ValueError("Prepared firmware differs from the executed site set")
    candidate = patch_muls(stock_flat, 0, size, sites)
    unit = network().encode()
    if (digest(stock_flat) != pins["control_pico_flat_sha256"] or digest(candidate) != pins["patched_pico_flat_sha256"]
            or digest(unit) != witness["netlist_sha256"] or digest(unit) != decision["serial_unit_netlist_sha256"]):
        raise ValueError("Prepared hardware or firmware differs from the verified implementation")
    adapter = ROOT / "hw/engine/prototypes/edn_serial_engine.v"
    files = {"stock.bin": stock_flat, "edn-signed16.bin": candidate,
             "signed_mul16.v": unit, "pcpi_engine.v": adapter.read_bytes()}
    std_inputs = ["hw/rtl/core_top.v", "hw/rtl/picorv32.v", "hw/synth/core_top.pcf", "hw/synth/ice40.ys"]
    choice, = (r for r in decision["one_build_prebuild_choices"] if r["cap"] == 250)
    if choice["candidate_if_certified"] != "serial_signed_mul16":
        raise ValueError("Expected the one-build +250 choice")
    manifest = dict(
        scope="Prepared EDN singleton measurement, prior development workload. This package performs no native measurement.",
        program="edn", cpu=stock["configuration"].replace("Retained PicoRV32 stock FUSED=0", "PicoRV32"),
        stock_fused=0, candidate_fused=2, cap_integrated_lut4=250,
        candidate_build_allowance=1, route_seeds=list(range(1, 11)), fpga="iCE40 HX8K CT256", constraint_mhz=12,
        stock_program_cycles=stock["control"]["window_cycles"], stock_instret=stock["control"]["instret"],
        symbols=stock["observer_symbols"], encoding=replay["instruction_encoding"], standalone=witness["cell_counts"],
        score="Verified stock/candidate cycles times min(1, candidate median MHz / stock median MHz). "
              "Keep stock at 1.0 if verification fails, the integrated delta exceeds +250 or the candidate is slower.",
        files_sha256={name: digest(data) for name, data in files.items()},
        cpu_and_constraints_sha256={name: digest((ROOT / name).read_bytes()) for name in std_inputs},
        inputs_sha256={p.name: digest(p.read_bytes()) for p in (EXPERIMENT / "headroom.json",
            EXPERIMENT / "serial-lut-witness.json", SOFTWARE / "edn-narrow-execution.json")},
    )
    return manifest, files



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Export to an existing directory with unused output names")
    args = parser.parse_args()
    manifest, files = prepare()
    payload = (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode()
    if args.output:
        export_verified((args.output / name, data) for name, data in {**files, "manifest.json": payload}.items())
    print(payload.decode(), end="")
