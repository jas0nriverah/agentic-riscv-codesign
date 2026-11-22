"""Validate the two matmult-int serial MUL replacements using the existing EDN Spike model."""

import argparse
import json
import os
from pathlib import Path

from aha_bound_firmware import require, symbols, verify_assembly_tools
from edn_narrow_execution import CUSTOM, DECODE_MASK, file_digest, patch_muls, pico_startup, run_spike, scan
from matmult_software import RESULTS, audit
from stock_double import BASE, digest, linked_layout

SOFTWARE = RESULTS / "software"
SITES = {0x8000029c: 0x02d706b3, 0x800002a0: 0x03c70733}
EQUAL_FIELDS = ("logged_commits", "roi_commits", "instret_markers", "tohost_exit_word",
                "ordered_pc_privilege_and_effects_sha256", "ordered_mul_operands_and_results_sha256")


def patch(image, text_offset, text_size):
    patched = patch_muls(image, text_offset, text_size, SITES)
    changed = {index // 4 * 4 for index, (a, b) in enumerate(zip(image, patched)) if a != b}
    require(len(image) == len(patched) and changed == {text_offset + pc - BASE for pc in SITES},
            "Changed words differ from the authenticated patch sites")
    return patched


def replay(args):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Pin one CPU and use an empty work directory")
    software = SOFTWARE / "matmult-two-column.json"
    edn = SOFTWARE / "edn-narrow-execution.json"
    reference = json.loads(software.read_bytes())
    control = reference["rows"]["blocked"]
    edn_model = json.loads(edn.read_bytes())["provenance"]
    spike_hash, extension_hash = file_digest(args.spike), file_digest(args.extension)
    require(spike_hash == edn_model["spike_sha256"] == reference["spike_sha256"]
            and extension_hash == edn_model["extension_sha256"], "Wrong retained Spike or EDN model")
    verify_assembly_tools(args.cross)
    elf_path = args.blocked / "spike.elf"
    original = elf_path.read_bytes()
    spike_flat = (args.blocked / "spike.bin").read_bytes()
    pico_flat = (args.blocked / "pico.bin").read_bytes()
    require(digest(original) == control["spike_elf_sha256"]
            and digest(pico_flat) == control["stock_flat_sha256"]
            and pico_startup(spike_flat) == pico_flat, "Wrong blocked firmware")
    layout, markers = linked_layout(elf_path, args.cross / "riscv-none-elf-readelf")
    labels, _ = symbols(elf_path, str(args.cross / "riscv-none-elf-"))
    require(all(labels[key] == addr for key, addr in markers.items()), "ELF marker addresses disagree")
    offset, size = layout["elf_file_offset"], layout["size"]
    require(offset % 4 == 0 and original[offset:offset + size] == spike_flat[:size],
            "Blocked ELF and flat code disagree")
    patched = patch(original, offset, size)
    patched_spike_flat = patch(spike_flat, 0, size)
    patched_pico_flat = patch(pico_flat, 0, size)
    require(patched[offset:offset + size] == patched_spike_flat[:size]
            and pico_startup(patched_spike_flat) == patched_pico_flat, "Patched ELF and flat code disagree")

    custom_elf = args.work / "serial-spike.elf"
    custom_elf.write_bytes(patched)
    stock_log, custom_log = (args.work / name for name in ("blocked.log", "serial.log"))
    stock_process = run_spike(args.spike, elf_path, stock_log)
    custom_process = run_spike(args.spike, custom_elf, custom_log, args.extension)
    require(stock_process.stdout == custom_process.stdout and stock_process.stderr == custom_process.stderr,
            "Spike process output differs")

    stock_trace = scan(stock_log, original[offset:offset + size], labels["tohost"])
    custom_trace = scan(custom_log, patched[offset:offset + size], labels["tohost"], SITES)
    require(all(stock_trace[key] == custom_trace[key] for key in EQUAL_FIELDS),
            "Whole-run Spike effects or multiply results differ")
    require(custom_trace["roi_commits"] + 1 == control["stock_cpu"]["instret"],
            "Retirements differ from retained Pico run")
    custom_counts = {row["pc"]: row["phases"] for row in custom_trace["sites"] if int(row["pc"], 16) in SITES}
    expected_counts = control["spike"]["timed_mul_sites"]
    require(set(custom_counts) == set(expected_counts), "Timed instruction sites differ from verified blocked firmware")
    sites = []
    for pc, word in SITES.items():
        phases = custom_counts[hex(pc)]
        for phase in ("before_roi", "roi", "after_roi"):
            counts = phases[phase]
            require(counts.get("executions", 0) == counts.get("signed16_pairs", 0)
                    == counts.get("signed16_products_equal", 0), f"Operand or product exceeds proof at {pc:#x}")
        require(phases["roi"]["executions"] == expected_counts[hex(pc)], f"Wrong timed instruction count at {pc:#x}")
        sites.append({"pc": f"{pc:#010x}", "old_word": f"{word:#010x}",
                      "new_word": f"{(word & ~DECODE_MASK) | CUSTOM:#010x}",
                      "timed_executions": phases["roi"]["executions"],
                      "before_window_executions": phases["before_roi"]["executions"]})
    require(audit(custom_log, labels, blocked=True, custom_pcs=SITES) == control["spike"],
            "Patched run differs from the prior independent matmult operand, copy and output audit")
    (args.work / "serial-pico.bin").write_bytes(patched_pico_flat)
    return {
        "schema": "isaforge.matmult_serial_spike.v1",
        "simulator": "Spike",
        "provenance": {
            "blocked_receipt_sha256": file_digest(software), "edn_execution_receipt_sha256": file_digest(edn),
            "spike_sha256": spike_hash, "edn_extension_sha256": extension_hash,
            "blocked_elf_sha256": digest(original), "blocked_pico_flat_sha256": digest(pico_flat),
            "patched_elf_sha256": digest(patched), "patched_pico_flat_sha256": digest(patched_pico_flat),
        },
        "encoding": {"match": f"{CUSTOM:#010x}", "mask": f"{DECODE_MASK:#010x}"},
        "all_other_firmware_bytes_equal": True,
        "sites": sites,
        "blocked_commits_sha256": stock_trace["commits_sha256"],
        "serial_commits_sha256": custom_trace["commits_sha256"],
        "common_ordered_effects_sha256": custom_trace["ordered_pc_privilege_and_effects_sha256"],
        "common_mul_operands_and_results_sha256": custom_trace["ordered_mul_operands_and_results_sha256"],
        "common_timed_pcs_sha256": control["spike"]["roi_pcs_sha256"],
        "common_output_matrices_sha256": control["spike"]["matrices_sha256"],
        "timed_multiplications": control["spike"]["counts"]["MUL"],
        "timed_complete_matrices": control["spike"]["counts"]["matrices"],
        "timed_retirements_from_markers": control["stock_cpu"]["instret"],
        "logged_commits": custom_trace["logged_commits"],
        "tohost_exit_word": custom_trace["tohost_exit_word"],
        "measured_blocked_pico_cycles": control["stock_cpu"]["window_cycles"],
        "projected_serial_pico_cycles": reference["serial_projection_on_blocked"]["projected_cycles"],
        "measured_serial_pico_cycles": None,
        "hardware_builds": 0,
        "hardware_simulations": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("blocked", "work", "cross", "spike", "extension"):
        parser.add_argument("--" + key, required=True, type=lambda v: Path(v).resolve())
    print(json.dumps(replay(parser.parse_args()), indent=2, allow_nan=False))
