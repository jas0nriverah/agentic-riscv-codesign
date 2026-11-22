"""Transfer the verified EDN signed-16 serial opcode to the FIR-unrolled image in Spike."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from shutil import copyfile
from struct import iter_unpack, unpack_from

from edn_fir_software import RESULTS, SETUP, SUPPORT, compile_variant, unroll, width_summary
from edn_fir_trace import scan as scan_fir
from edn_narrow_execution import CUSTOM, DECODE_MASK, PHASES, file_digest, patch_muls, pico_startup, run_spike, scan
from stock_double import BASE, ROOT, check, digest, linked_layout

SOFTWARE = RESULTS / "software"
EFFECT_FIELDS = ("logged_commits", "roi_commits", "instret_markers", "tohost_exit_word",
                 "ordered_pc_privilege_and_effects_sha256", "ordered_mul_operands_and_results_sha256")


def patch(image, offset, size, words):
    result = patch_muls(image, offset, size, words)
    changed = {i // 4 * 4 for i, (a, b) in enumerate(zip(image, result)) if a != b}
    check(len(image) == len(result) and changed == {offset + pc - BASE for pc in words}, "Unexpected changed words")
    return result


def rebuild(args, document, control):
    tools = {name: args.cross / f"riscv-none-elf-{name}" for name in ("gcc", "objcopy", "readelf", "nm")}
    check(all(file_digest(path) == document["tool_sha256"][name] for name, path in tools.items()),
          "Cross-tool identities differ")
    work = args.work / "compile"
    for item in SETUP:
        dest = work / item
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / item, dest)
    (work / SUPPORT).parent.mkdir(parents=True, exist_ok=True)
    (work / SUPPORT).symlink_to(args.embench / "support", target_is_directory=True)
    code = unroll((args.embench / "src/edn/libedn.c").read_bytes())
    elf, pico, labels, fir, output, shifts = compile_variant(work, code, args.cross)
    image = elf.read_bytes()
    retained = args.unrolled
    check(digest(code) == control["source_sha256"] and file_digest(work / "linked.elf") == control["linked_sha256"]
          and digest(image) == control["elf_sha256"] and image == (retained / "double.elf").read_bytes()
          and digest(pico) == control["pico_flat_sha256"] and pico == (retained / "pico.bin").read_bytes()
          and len(shifts) == control["doubled_static_shifts"], "FIR-unrolled rebuilt firmware differs")
    expected_ranges = tuple((int(control[address], 16), control[length])
                            for address, length in (("fir_address", "fir_bytes"),
                                                    ("output_array_address", "output_array_bytes")))
    check(tuple((a, b - a) for a, b in (fir, output)) == expected_ranges
          and {k: hex(v) for k, v in labels.items()} == control["symbols"], "FIR-unrolled layout differs")
    return elf, pico, labels, fir, output


def replay(args):
    check(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Use one CPU and an empty work directory")
    software_path, execution_path = (SOFTWARE / name for name in ("edn-fir-unroll.json", "edn-narrow-execution.json"))
    software = json.loads(software_path.read_bytes())
    control = software["variants"]["unrolled"]
    recorded_trace = software["spike"]["unrolled"]
    edn_pins = json.loads(execution_path.read_bytes())["provenance"]
    spike_hash, extension_hash = file_digest(args.spike), file_digest(args.extension)
    check(spike_hash == edn_pins["spike_sha256"] == software["tool_sha256"]["spike"]
          and extension_hash == edn_pins["extension_sha256"], "Spike or EDN extension differs")
    elf, pico, labels, fir, output = rebuild(args, software, control)
    original = elf.read_bytes()
    layout, _ = linked_layout(elf, args.cross / "riscv-none-elf-readelf")
    offset, size = layout["elf_file_offset"], layout["size"]
    text = original[offset:offset + size]
    check(offset % 4 == 0 and size == control["pico_text_bytes"] and pico_startup(text) == pico[:size],
          "FIR-unrolled executable text differs from stock flat image")
    raw_pcs = (args.unrolled / "pico.pcs").read_bytes()
    check(digest(raw_pcs) == control["pico_roi_pcs_sha256"]
          and len(raw_pcs) // 4 + 1 == control["stock_cpu"]["instret"], "FIR-unrolled stock PC stream differs")
    proof = width_summary(original, pico, raw_pcs)
    check(all(proof[key] == control[key] for key in proof), "Unrolled width proof differs from prior receipt")
    words = {int(pc, 16): unpack_from("<I", text, int(pc, 16) - BASE)[0] for pc in proof["certified_sites"]}
    check(len(words) == 19, "Unexpected certified site count")
    custom_image = patch(original, offset, size, words)
    custom_pico = patch(pico, 0, size, words)
    custom_text = custom_image[offset:offset + size]
    check(pico_startup(custom_text) == custom_pico[:size], "Patched ELF and flat text differ")
    patched_elf = args.work / "fir-serial.elf"
    patched_elf.write_bytes(custom_image)
    (args.work / "fir-serial-pico.bin").write_bytes(custom_pico)

    stock_log = args.unrolled / "spike.log"
    stock_trace = scan(stock_log, text, labels["tohost"])
    check(stock_trace["commits_sha256"] == recorded_trace["commits_sha256"], "Untrusted original Spike commit log")
    custom_log = args.work / "fir-serial.log"
    run_spike(args.spike, patched_elf, custom_log, args.extension)
    custom_trace = scan(custom_log, custom_text, labels["tohost"], words)
    check(all(stock_trace[key] == custom_trace[key] for key in EFFECT_FIELDS),
          "Spike whole-run architectural effects or operands differ")
    check(custom_trace["roi_commits"] + 1 == control["stock_cpu"]["instret"], "Unexpected timed retirements")
    fir_trace, _ = scan_fir(custom_log, fir, labels["tohost"], output, custom_pcs=words)
    del fir_trace["commits_sha256"]  # The whole-run digests differ at the replaced instruction encodings.
    check(fir_trace == {key: value for key, value in recorded_trace.items() if key != "commits_sha256"},
          "Custom run differs from original FIR products, stores or timed PCs")
    counts = Counter(pc for (pc,) in iter_unpack("<I", raw_pcs))
    custom_sites = {int(site["pc"], 16): site for site in custom_trace["sites"] if int(site["pc"], 16) in words}
    check(custom_sites.keys() == words.keys(), "Custom site coverage differs from the proof")
    phases = Counter()
    sites = []
    for pc, word in words.items():
        site = custom_sites[pc]
        check(site["phases"]["roi"]["executions"] == counts[pc], f"Wrong timed count at {pc:#x}")
        site_counts = {}
        for phase in PHASES:
            data = site["phases"][phase]
            n = data.get("executions", 0)
            check(n == data.get("signed16_pairs", 0) == data.get("signed16_products_equal", 0),
                  f"Outside certified signed-16 domain at {pc:#x}")
            site_counts[phase] = n
            phases[phase] += n
        sites.append({"pc": hex(pc), "mul_word": f"{word:#010x}", "custom_word": site["word"],
                      "executions_by_phase": site_counts})
    check(phases["roi"] == proof["certified_signed16_executions"] == 546273, "Wrong timed replacement count")
    return {
        "schema": "isaforge.edn_fir_serial_spike.v1",
        "provenance": {
            "unrolled_software_receipt_sha256": file_digest(software_path),
            "edn_serial_execution_receipt_sha256": file_digest(execution_path),
            "spike_sha256": spike_hash, "extension_sha256": extension_hash,
            "unrolled_elf_sha256": digest(original), "unrolled_pico_flat_sha256": digest(pico),
            "patched_elf_sha256": digest(custom_image), "patched_pico_flat_sha256": digest(custom_pico),
        },
        "encoding": {"match": f"{CUSTOM:#010x}", "mask": f"{DECODE_MASK:#010x}"},
        "unchanged_outside_certified_words": True, "sites": sites,
        "custom_executions_by_phase": dict(phases),
        "original_commits_sha256": stock_trace["commits_sha256"], "custom_commits_sha256": custom_trace["commits_sha256"],
        "common_ordered_effects_sha256": custom_trace["ordered_pc_privilege_and_effects_sha256"],
        "common_ordered_mul_operands_and_results_sha256": custom_trace["ordered_mul_operands_and_results_sha256"],
        "common_timed_pcs_sha256": fir_trace["ordered_roi_pcs_sha256"],
        "common_timed_fir_products": fir_trace["timed_mul_streams"]["fir"],
        "common_timed_fir_output_stores": fir_trace["timed_fir_output_stores"],
        "logged_commits": custom_trace["logged_commits"], "timed_retirements": custom_trace["roi_commits"] + 1,
        "tohost_exit_word": custom_trace["tohost_exit_word"],
        "measured_unrolled_stock_cycles": control["stock_cpu"]["window_cycles"],
        "projected_unrolled_serial_cycles": software["serial_headroom"]["unrolled_candidate_estimated_cycles"],
        "measured_unrolled_serial_cycles": None, "candidate_hardware_simulations": 0, "hardware_builds": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("unrolled", "embench", "cross", "spike", "extension", "work"):
        parser.add_argument("--" + key, type=lambda v: Path(v).resolve(), required=True)
    print(json.dumps(replay(parser.parse_args()), indent=2, allow_nan=False))
