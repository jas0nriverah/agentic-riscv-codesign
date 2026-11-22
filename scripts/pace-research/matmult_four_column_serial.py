"""Authenticate and functionally replay four private matmult-int MUL replacements."""

import argparse
from itertools import zip_longest
import json
import os
from pathlib import Path
from time import monotonic

from aha_bound_firmware import require, run, symbols, verify_assembly_tools
from edn_narrow_execution import COMMIT, CUSTOM, DECODE_MASK, PHASES, file_digest, patch_muls, pico_startup, run_spike, scan
from matmult_four_column import RESULTS, audit, cpu_seconds
from matmult_serial_spike import EQUAL_FIELDS
from stock_double import BASE, digest, linked_layout

SOFTWARE = RESULTS / "software"
PROTOCOL = SOFTWARE / "matmult-four-column-serial.protocol.json"
PROTOCOL_SHA256 = "9f5f766de41895184b8025adb6e97c4fb0ab20b90fa6fff8cc2fbb5882545f9f"


def authenticated_patch(image, offset, size, sites):
    patched = patch_muls(image, offset, size, sites)
    words_changed = {i // 4 * 4 for i, (a, b) in enumerate(zip(image, patched)) if a != b}
    require(len(image) == len(patched) and words_changed == {offset + pc - BASE for pc in sites},
            "Changed bytes lie outside the certified words")
    return patched


def check_trace_pair(original, custom, canonical, sites):
    """Compare each commit and restore just its stock opcode for the independent matrix audit."""
    changes = {
        f"{pc:#010x}".encode(): (f"{word:#010x}".encode(), f"{(word & ~DECODE_MASK) | CUSTOM:#010x}".encode())
        for pc, word in sites.items()
    }
    with original.open("rb") as stock, custom.open("rb") as patched, canonical.open("wb") as out:
        for index, (expected, actual) in enumerate(zip_longest(stock, patched), 1):
            require(expected is not None and actual is not None, "Commit stream lengths differ")
            match = COMMIT.fullmatch(actual)
            require(match is not None, f"Malformed patched commit {index}")
            if change := changes.get(match[2]):
                old_word, new_word = change
                require(match[3] == new_word, f"Wrong custom opcode at commit {index}")
                start, end = match.span(3)
                actual = actual[:start] + old_word + actual[end:]
            require(actual == expected, f"Commit privilege, PC, opcode or effects differ at commit {index}")
            out.write(actual)


def replay(args):
    start, start_cpu = monotonic(), cpu_seconds()
    require(os.environ.get("SLURM_JOB_ID") == "7241215" and os.sched_getaffinity(0) == {5}
            and not any(args.work.iterdir()), "Use CPU5 of allocation 7241215 and an empty work directory")
    require(file_digest(PROTOCOL) == PROTOCOL_SHA256, "Frozen serial protocol differs")
    protocol = json.loads(PROTOCOL.read_bytes())
    reference = SOFTWARE / "matmult-four-column.json"
    require(file_digest(reference) == protocol["reference_measurement_sha256"], "Wrong software receipt")
    control = json.loads(reference.read_bytes())["rows"]["4"]
    edn = SOFTWARE / "edn-narrow-execution.json"
    model = json.loads(edn.read_bytes())["provenance"]
    require(file_digest(args.spike) == model["spike_sha256"]
            and file_digest(args.extension) == model["extension_sha256"], "Wrong Spike or EDN extension")
    verify_assembly_tools(args.cross)
    sites = {int(pc, 16): int(word, 16) for pc, word in protocol["linked_mul_sites"].items()}
    input_dir, work = args.columns_four, args.work
    elf, stock_log = input_dir / "spike.elf", input_dir / "spike.log"
    original = elf.read_bytes()
    spike_flat, pico_flat = ((input_dir / name).read_bytes() for name in ("spike.bin", "pico.bin"))
    require(digest(original) == protocol["reference_spike_elf_sha256"] == control["spike_elf_sha256"]
            and digest(pico_flat) == protocol["reference_pico_flat_sha256"] == control["stock_flat_sha256"]
            and file_digest(input_dir / "matmult-int.c") == protocol["reference_source_sha256"]
            and file_digest(stock_log) == control["spike"]["spike_commits_sha256"]
            and pico_startup(spike_flat) == pico_flat, "Stock firmware or archived run differs")
    prefix = args.cross / "riscv-none-elf-"
    layout, markers = linked_layout(elf, str(prefix) + "readelf")
    labels, _ = symbols(elf, str(prefix))
    sized_symbols = (line.split() for line in run(str(prefix) + "nm", "-S", elf).decode("ascii").splitlines())
    sizes = {name: int(length, 16) for _, length, _, name in (row for row in sized_symbols if len(row) == 4)}
    require(all(labels[key] == addr for key, addr in markers.items()), "Marker addresses differ")
    arrays = protocol["linked_arrays"]
    require(all(labels[name] == int(addr, 16) and sizes[name] == protocol["array_bytes"]
                for name, addr in arrays.items()), "Linked matrix spans differ")
    spans = sorted((labels[name], labels[name] + sizes[name]) for name in arrays)
    require(all(end <= next_start for (_, end), (next_start, _) in zip(spans, spans[1:])),
            "Linked matrix spans overlap")
    kernel = protocol["linked_private_kernel"]
    kernel_base, call_pc = (int(kernel[key], 16) for key in ("base", "call_pc"))
    require(labels["multiply_benchmark"] == kernel_base and sizes["multiply_benchmark"] == kernel["size"]
            and all(kernel_base <= pc < kernel_base + kernel["size"] for pc in sites),
            "Private kernel text range differs")
    offset, size = layout["elf_file_offset"], layout["size"]
    require(offset % 4 == 0 and original[offset:offset + size] == spike_flat[:size],
            "ELF and flat stock text differ")
    require(int.from_bytes(spike_flat[call_pc - BASE:call_pc - BASE + 4], "little") == int(kernel["call_word"], 16),
            "The certified direct call differs")
    patched_elf = authenticated_patch(original, offset, size, sites)
    patched_spike = authenticated_patch(spike_flat, 0, size, sites)
    patched_pico = authenticated_patch(pico_flat, 0, size, sites)
    require(patched_elf[offset:offset + size] == patched_spike[:size]
            and pico_startup(patched_spike) == patched_pico, "ELF and flat patched text differ")
    patched = work / "serial-spike.elf"
    patched.write_bytes(patched_elf)
    (work / "serial-spike.bin").write_bytes(patched_spike)
    (work / "serial-pico.bin").write_bytes(patched_pico)

    custom_log, canonical = (work / name for name in ("serial.log", "serial-canonical.log"))
    run_spike(args.spike, patched, custom_log, args.extension)
    check_trace_pair(stock_log, custom_log, canonical, sites)
    stock_trace = scan(stock_log, original[offset:offset + size], labels["tohost"])
    custom_trace = scan(custom_log, patched_elf[offset:offset + size], labels["tohost"], sites)
    require(all(stock_trace[key] == custom_trace[key] for key in EQUAL_FIELDS), "Full trace results differ")
    require(custom_trace["roi_commits"] + 1 == control["stock_cpu"]["instret"],
            "Marker retires differ from stock Pico measurement")
    require(audit(canonical, labels, 4) == control["spike"], "Independent matrix audit differs")

    observed_sites = [row for row in custom_trace["sites"] if int(row["pc"], 16) in sites]
    require(len(observed_sites) == len(sites), "A certified instruction was not exercised")
    for row in observed_sites:
        for phase in PHASES:
            counts = row["phases"][phase]
            require(counts.get("executions", 0) == counts.get("signed16_pairs", 0)
                    == counts.get("signed16_products_equal", 0), "Certified width differs during replay")
        require(row["phases"]["roi"]["executions"] == control["spike"]["timed_mul_sites"][row["pc"]],
                "Certified instruction coverage differs")

    two_column_spec = RESULTS / "narrow-multiply/matmult-transfer-spec.json"
    pico_cycles = control["stock_cpu"]["window_cycles"]
    products = control["spike"]["counts"]["products"]
    projected = pico_cycles - products * (40 - 21)
    return {
        "protocol_sha256": PROTOCOL_SHA256, "reference_measurement_sha256": file_digest(reference),
        "runner_sha256": file_digest(Path(__file__)), "edn_execution_receipt_sha256": file_digest(edn),
        "spike_sha256": model["spike_sha256"], "extension_sha256": model["extension_sha256"],
        "allocation_id": os.environ["SLURM_JOB_ID"], "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "layout": layout, "markers": {key: hex(addr) for key, addr in markers.items()},
        "stock_elf_sha256": digest(original), "stock_flat_sha256": digest(pico_flat),
        "patched_elf_sha256": digest(patched_elf), "patched_spike_flat_sha256": digest(patched_spike),
        "patched_pico_flat_sha256": digest(patched_pico), "all_other_bytes_preserved": True,
        "sites": observed_sites, "stock_commit_sha256": stock_trace["commits_sha256"],
        "serial_commit_sha256": custom_trace["commits_sha256"],
        "identical_ordered_commits_except_certified_words": True,
        "effects_sha256": custom_trace["ordered_pc_privilege_and_effects_sha256"],
        "operands_and_products_sha256": custom_trace["ordered_mul_operands_and_results_sha256"],
        "timed_pc_sha256": control["spike"]["roi_pcs_sha256"],
        "timed_matrix_sha256": control["spike"]["matrices_sha256"],
        "timed_counts": control["spike"]["counts"], "total_commits": custom_trace["logged_commits"],
        "timed_retirements_from_markers": control["stock_cpu"]["instret"],
        "exit_word": custom_trace["tohost_exit_word"], "stock_pico_window_cycles": pico_cycles,
        "projected_serial_pico_window_cycles": projected, "projected_clock_ratio_to_tie_stock": projected / pico_cycles,
        "measured_serial_pico_window_cycles": None, "hardware_builds": 0, "candidate_core_simulations": 0,
        "existing_two_column_physical_spec_sha256": file_digest(two_column_spec),
        "elapsed_seconds": monotonic() - start, "cpu_seconds": cpu_seconds() - start_cpu,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("columns-four", "work", "cross", "spike", "extension"):
        parser.add_argument("--" + key, required=True, type=lambda value: Path(value).resolve())
    print(json.dumps(replay(parser.parse_args()), indent=2, allow_nan=False))
