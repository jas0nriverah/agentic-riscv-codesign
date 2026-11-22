"""Run the generically selected typed matmult-int serial firmware in retained Spike."""

import argparse
import json
import os
from pathlib import Path
from time import monotonic

from aha_bound_firmware import require, symbols, verify_assembly_tools
from edn_narrow_execution import file_digest, pico_startup, run_spike, scan
from hw.engine.find_signed16_multiply import FORMULA
from matmult_four_column import RESULTS, audit, cpu_seconds
from matmult_four_column_serial import authenticated_patch, check_trace_pair
from stock_double import digest, linked_layout

SOFTWARE = RESULTS / "software"
TYPED = SOFTWARE / "matmult-four-column-typed.json"
TYPED_SHA256 = "701c99fffa4607100c600e9c20348cfadd0dd7bd744454de76f6331a682d8a6f"


def replay(args):
    start, start_cpu = monotonic(), cpu_seconds()
    require(os.environ.get("SLURM_JOB_ID") == "7241215" and os.sched_getaffinity(0) == {5}
            and not any(args.work.iterdir()), "Use CPU5 of allocation 7241215 and an empty work directory")
    require(file_digest(TYPED) == TYPED_SHA256, "Typed measurement differs")
    typed = json.loads(TYPED.read_bytes())
    model = json.loads((SOFTWARE / "edn-narrow-execution.json").read_bytes())["provenance"]
    require(file_digest(args.spike) == model["spike_sha256"] == typed["spike_sha256"]
            and file_digest(args.extension) == model["extension_sha256"], "Wrong Spike or EDN extension")
    verify_assembly_tools(args.cross)
    certificate = typed["generic_signed16_proof"]
    sites = {entry["pc"]: entry["stock_word"] for entry in certificate["sites"]}
    expected_hits = {hex(entry["pc"]): entry["runs"] for entry in certificate["sites"]}
    require(typed["chosen_firmware"] == "typed-four-column"
            and expected_hits == typed["spike"]["timed_mul_sites"], "Wrong certified typed firmware")

    source, work = args.typed, args.work
    spike_path, stock_log = source / "spike.elf", source / "spike.log"
    original = spike_path.read_bytes()
    spike_flat, pico_flat = ((source / name).read_bytes() for name in ("spike.bin", "pico.bin"))
    require(digest(original) == typed["spike_elf_sha256"]
            and digest(pico_flat) == typed["pico_flat_sha256"] == certificate["stock_flat_sha256"]
            and file_digest(source / "pico.elf") == typed["pico_elf_sha256"] == certificate["stock_elf_sha256"]
            and file_digest(source / "pico.pcs") == certificate["timed_pcs_sha256"]
            and file_digest(stock_log) == typed["spike"]["spike_commits_sha256"]
            and pico_startup(spike_flat) == pico_flat, "Stock images or trace differ")
    prefix = args.cross / "riscv-none-elf-"
    layout, markers = linked_layout(spike_path, str(prefix) + "readelf")
    labels, _ = symbols(spike_path, str(prefix))
    require(all(labels[key] == addr for key, addr in markers.items()), "Marker addresses differ")
    offset, size = layout["elf_file_offset"], layout["size"]
    require(offset % 4 == 0 and original[offset:offset + size] == spike_flat[:size],
            "Stock ELF and flat text differ")
    patched_elf = authenticated_patch(original, offset, size, sites)
    patched_spike_flat = authenticated_patch(spike_flat, 0, size, sites)
    patched_pico_flat = authenticated_patch(pico_flat, 0, size, sites)
    require(patched_elf[offset:offset + size] == patched_spike_flat[:size]
            and pico_startup(patched_spike_flat) == patched_pico_flat
            and digest(patched_pico_flat) == certificate["patched_flat_sha256_by_formula"][FORMULA],
            "Patched images disagree with the generic certificate")
    patched = work / "serial-spike.elf"
    patched.write_bytes(patched_elf)
    (work / "serial-pico.bin").write_bytes(patched_pico_flat)

    custom, canonical = (work / name for name in ("serial.log", "serial-canonical.log"))
    run_spike(args.spike, patched, custom, args.extension)
    check_trace_pair(stock_log, custom, canonical, sites)
    trace = scan(custom, patched_elf[offset:offset + size], labels["tohost"], sites)
    require(audit(canonical, labels, 4) == typed["spike"], "Independent timed audit differs")
    verified = [site for site in trace["sites"] if int(site["pc"], 16) in sites]
    require({site["pc"]: site["phases"]["roi"]["executions"] for site in verified} == expected_hits
            and trace["roi_commits"] + 1 == typed["stock_after"]["instret"], "Timed coverage differs")
    for site in verified:
        for counts in site["phases"].values():
            require(counts.get("executions", 0) == counts.get("signed16_pairs", 0)
                    == counts.get("signed16_products_equal", 0), "Signed-16 operand or result differs")
    return {
        "typed_measurement_sha256": TYPED_SHA256, "runner_sha256": file_digest(Path(__file__)),
        "spike_sha256": model["spike_sha256"], "extension_sha256": model["extension_sha256"],
        "allocation_id": os.environ["SLURM_JOB_ID"], "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "layout": layout, "markers": {key: hex(addr) for key, addr in markers.items()},
        "stock_elf_sha256": digest(original), "stock_flat_sha256": digest(pico_flat),
        "patched_elf_sha256": digest(patched_elf), "patched_pico_flat_sha256": digest(patched_pico_flat),
        "sites": verified, "stock_commit_sha256": typed["spike"]["spike_commits_sha256"],
        "serial_commit_sha256": trace["commits_sha256"],
        "identical_ordered_commits_except_certified_words": True,
        "effects_sha256": trace["ordered_pc_privilege_and_effects_sha256"],
        "operands_and_products_sha256": trace["ordered_mul_operands_and_results_sha256"],
        "total_commits": trace["logged_commits"], "timed_counts": typed["spike"]["counts"],
        "timed_pc_sha256": typed["spike"]["roi_pcs_sha256"],
        "timed_matrix_sha256": typed["spike"]["matrices_sha256"],
        "timed_retirements_from_markers": typed["stock_after"]["instret"],
        "stock_pico_window_cycles": typed["stock_after"]["window_cycles"],
        "exit_word": trace["tohost_exit_word"], "measured_serial_pico_window_cycles": None,
        "hardware_builds": 0, "candidate_core_simulations": 0,
        "elapsed_seconds": monotonic() - start, "cpu_seconds": cpu_seconds() - start_cpu,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("typed", "work", "cross", "spike", "extension"):
        parser.add_argument("--" + key, required=True, type=lambda value: Path(value).resolve())
    print(json.dumps(replay(parser.parse_args()), indent=2, allow_nan=False))
