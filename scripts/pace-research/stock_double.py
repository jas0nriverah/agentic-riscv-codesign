"""Verify the EDN and Huffbench one-bit shift rewrite on the FUSED=0 observer."""

import argparse
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from struct import iter_unpack
import subprocess
import sys
from tempfile import TemporaryDirectory

from constant_operand_sites import ROOT, from_flat
from tracing import COMMIT, REGISTER_VALUE

sys.path.insert(0, str(ROOT))

from hw.engine.cycle_cost import instruction_cycles
from hw.isaforge.features import parse_formula

SOURCES = ROOT / "results/cpu-node-pace/stock-shifts"
OBSERVER_RECEIPT = ROOT / "results/cpu-node-pace/cubic/cubic-stock-and-sites.json"
BASE = 0x80000000
HISTORICAL_BUILD = ROOT / "hw/engine/results/builds/4cb53bc9f1b4.json"
FLAT_PINS = {
    "edn": ("534b00ac6a324cb86146d07742d4b7f2f51fbb61e0ce742e7acfac4f6f30662d",
            "d6fd527d090bf01d8cea7957007386885a9c915f64b94d9845cdc4d3886cb773"),
    "huffbench": ("0929ebd2df829f7dbce6ab8e2f02470c66bb3e3385351e09ab2fb3ece81a985b",
                  "52795eb9415cca10b7ef71d7d67a00a92654768055c34bb35cc2e66a16497681"),
}
SYMBOL_NAMES = ("tohost", "instret_start", "instret_stop")
SPIKE_STARTUP = bytes.fromhex("73905230")
PICO_STARTUP = bytes.fromhex("13000000")
MAX_CYCLES = 100_000_000
TIMEOUT_SECONDS = 120


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def replace_shifts(image, text_base, text_size):
    """Replace every SLLI with shamt=1, preserving rd, the source, and layout."""
    patched = bytearray(image)
    sites = []
    for pc, word in from_flat(image, text_base, text_size).items():
        if word & 0xFFF0707F != 0x00101013:
            continue
        rs = (word >> 15) & 31
        rd = (word >> 7) & 31
        new_word = (rs << 20) | (rs << 15) | (rd << 7) | 0x33
        offset = pc - text_base
        patched[offset:offset + 4] = new_word.to_bytes(4, "little")
        sites.append({"pc": hex(pc), "stock_word": f"0x{word:08x}", "control_word": f"0x{new_word:08x}",
                      "rd": rd, "rs": rs})
    return bytes(patched), sites


def linked_layout(elf, readelf):
    output = subprocess.check_output([readelf, "-W", "-h", "-S", "-s", str(elf)],
                                     text=True, encoding="ascii", env={**os.environ, "LC_ALL": "C"}, timeout=15)
    for label, value in (("Class", "ELF32"), ("Data", "2's complement, little endian"),
                         ("Type", "EXEC (Executable file)"), ("Machine", "RISC-V"),
                         ("Entry point address", f"{BASE:#x}"), ("Flags", "0x0")):
        check(re.search(rf"^\s*{label}:\s+{re.escape(value)}\s*$", output, re.MULTILINE),
              f"Unexpected authenticated ELF {label}")
    sections = re.findall(r"^\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)"
                          r"\s+([0-9a-f]+)\s+[0-9a-f]+\s+([A-Z]*)[ \t]+\d+",
                          output, re.MULTILINE)
    executable = [section for section in sections if "X" in section[-1]]
    check(len(executable) == 1, "Expected one executable section")
    name, kind, address, offset, size, flags = executable[0]
    text_base, text_offset, text_size = (int(value, 16) for value in (address, offset, size))
    check(name == ".text" and kind == "PROGBITS" and flags == "AX" and text_base == BASE and text_size,
          "Expected an allocated flat .text section at the linked entry")

    symbols = {}
    for name in SYMBOL_NAMES:
        occurrences = re.findall(rf"^\s*\d+:\s+([0-9a-f]+)\s+\d+\s+\S+\s+GLOBAL"
                                 rf"\s+DEFAULT\s+\d+\s+{name}[ \t]*$", output, re.MULTILINE)
        check(len(occurrences) == 1, f"Expected one defined global {name}")
        symbols[name] = int(occurrences[0], 16)
    return {"base": hex(text_base), "size": text_size, "elf_file_offset": text_offset}, symbols


def archived_roi(path, source, words):
    """Hash the complete Spike log and extract PCs strictly between its rdinstret markers."""
    raw_hash = sha256()
    pcs = bytearray()
    markers = []
    with path.open("rb") as stream:
        for line in stream:
            raw_hash.update(line)
            match = COMMIT.match(line.decode("ascii"))
            check(match is not None and line.startswith(b"core   0:"), "Invalid stock Spike commit")
            address, raw, writes = match.groups()
            pc, word = int(address, 16), int(raw, 16)
            if word & 0xFFFFF07F == 0xC0202073:
                rd = (word >> 7) & 31
                values = {int(reg): int(value, 16) for reg, value in REGISTER_VALUE.findall(writes)}
                markers.append(values[rd])
            elif len(markers) == 1:
                check(words.get(pc) == word, "Archived Spike ROI instruction differs from linked text")
                pcs.extend(pc.to_bytes(4, "little"))
    check(raw_hash.hexdigest() == source["stock_trace_sha256"], "Untrusted stock Spike commit log")
    window = source["trace_window"]
    check(markers == [window["instret_start"], window["instret_stop"]], "Archived instret markers differ")
    return bytes(pcs)


def observe(executable, work, name, image, symbols):
    firmware, pcs_file = work / f"{name}.bin", work / f"{name}.pcs"
    firmware.write_bytes(image)
    command = [str(executable.resolve()), str(firmware), *(hex(symbols[name]) for name in SYMBOL_NAMES),
               str(MAX_CYCLES), str(pcs_file)]
    stdout = subprocess.check_output(command, timeout=TIMEOUT_SECONDS)
    return json.loads(stdout), pcs_file.read_bytes()


def audit(program, elf, flat, spike_log, observer, readelf, emit_elf=None, emit_flat=None, emit_pcs=None):
    check(len(os.sched_getaffinity(0)) == 1, "Pin the observer to one allocated CPU")
    source_bytes = (SOURCES / f"{program}-source.json").read_bytes()
    observer_receipt_bytes = OBSERVER_RECEIPT.read_bytes()
    source, observer_receipt = json.loads(source_bytes), json.loads(observer_receipt_bytes)
    observer_hash = digest(observer.read_bytes())
    check(observer_hash == observer_receipt["stock_observer"]["observer_executable_sha256"],
          "Observer differs from the retained FUSED=0 observer")
    elf_bytes, spike_flat = elf.read_bytes(), flat.read_bytes()
    elf_hash, spike_hash = digest(elf_bytes), digest(spike_flat)
    check(elf_hash == source["verification"]["linked_elf_sha256"] and spike_hash == source["stock_image_sha256"],
          "Firmware differs from the verified archive")
    text, symbols = linked_layout(elf, readelf)
    offset, size = text["elf_file_offset"], text["size"]
    check(elf_bytes[offset:offset + size] == spike_flat[:size],
          "Pinned ELF and flat executable section differ")
    check(spike_flat[8:12] == SPIKE_STARTUP, "Expected the Spike mtvec write at offset 8")
    # The existing PicoRV32 startup uses a same-size nop in place of the Spike mtvec write.
    stock_flat = spike_flat[:8] + PICO_STARTUP + spike_flat[12:]
    control_flat, sites = replace_shifts(stock_flat, BASE, size)
    stock_hash, control_hash = digest(stock_flat), digest(control_flat)
    check((stock_hash, control_hash) == FLAT_PINS[program], "PicoRV32 firmware differs from its pins")
    spike_pcs = archived_roi(spike_log, source, from_flat(spike_flat, BASE, size))
    with TemporaryDirectory(prefix="isaforge-stock-double-") as scratch:
        work = Path(scratch)
        stock, stock_pcs = observe(observer, work, "stock", stock_flat, symbols)
        control, control_pcs = observe(observer, work, "double", control_flat, symbols)
    historic_bytes = HISTORICAL_BUILD.read_bytes()
    historic = json.loads(historic_bytes)["programs"][program]
    check(historic["verified"] and stock["window_cycles"] == historic["baseline_cycles"]
          and stock["instret"] == historic["baseline_instret"], "Stock observer differs from historical baseline")
    check(stock_pcs == spike_pcs, "Ordered PicoRV32 stock and authenticated Spike ROI PCs differ")
    control_spike_text = control_flat[:8] + SPIKE_STARTUP + control_flat[12:size]
    control_elf = elf_bytes[:offset] + control_spike_text + elf_bytes[offset + size:]
    result = summarize(source, stock, stock_pcs, control, control_pcs, sites, {
        "receipt_sha256": digest(source_bytes), "linked_spike_elf_sha256": elf_hash,
        "linked_spike_flat_sha256": spike_hash, "stock_pico_flat_sha256": stock_hash,
        "control_pico_flat_sha256": control_hash, "control_spike_elf_sha256": digest(control_elf),
        "observer_receipt_sha256": digest(observer_receipt_bytes),
        "observer_executable_sha256": observer_hash,
        "historical_baseline_receipt_sha256": digest(historic_bytes),
        "archived_spike_commit_log_sha256": source["stock_trace_sha256"],
    })
    result.update({"text": text, "observer_symbols": {name: hex(addr) for name, addr in symbols.items()},
                   "ordered_roi_matches_archived_spike": True})
    export_verified(((emit_elf, control_elf), (emit_flat, control_flat), (emit_pcs, stock_pcs)))
    return result


def export_verified(outputs):
    """Exclusively create each requested artifact and remove partial exports on failure."""
    with ExitStack() as rollback:
        for path, payload in outputs:
            if path is not None:
                with path.open("xb") as stream:
                    rollback.callback(path.unlink, missing_ok=True)
                    stream.write(payload)
        rollback.pop_all()


def summarize(source, stock, stock_pcs, control, control_pcs, sites, provenance):
    trace = source["trace_window"]
    check(stock_pcs == control_pcs, "Ordered stock and control ROI PCs differ")
    instret = trace["instret_stop"] - trace["instret_start"]
    check(all(mode["instret"] == instret and mode["error"] is None and mode["exit_word"] == 1
              for mode in (stock, control)), "Observer verification or instret disagrees")
    check(len(stock_pcs) == 4 * trace["trace_instructions"] == 4 * (instret - 1),
          "ROI PC length disagrees with the trace receipt")
    executions = Counter(pc for (pc,) in iter_unpack("<I", stock_pcs))
    for site in sites:
        site["roi_hits"] = executions[int(site["pc"], 16)]
    slli_cost = instruction_cycles(parse_formula("slli(in0,1)"))
    add_cost = instruction_cycles(parse_formula("add(in0,in0)"))
    hits = sum(site["roi_hits"] for site in sites)
    expected = (slli_cost - add_cost) * hits
    measured = stock["window_cycles"] - control["window_cycles"]
    check(measured == expected and measured > 0, "Cycle savings disagree with dynamic rewrite hits")
    return {
        "schema": "isaforge.stock_double.v1", "program": source["program"],
        "configuration": "Retained PicoRV32 stock FUSED=0, ENABLE_MUL=1 ENABLE_DIV=1 FAST_MUL=0",
        "scope": "Identical linked layout with each executable SLLI by one replaced by ADD rd,rs,rs. "
                 "Both instructions write identical low 32 bits for every source value, preserve x0, "
                 "access no data memory, and continue at PC+4. The observer verifies benchmark exit "
                 "and ordered ROI PCs, with no store-data capture. The PC stream is little-endian uint32 "
                 "addresses strictly between the two rdinstret instructions, with no header.",
        "provenance": provenance,
        "stock_pico_startup_change_from_spike": {"offset": 8, "spike_word": "0x30529073", "pico_word": "0x00000013"},
        "stock": stock, "control": control, "sites": sites,
        "ordered_roi_pc_traces_equal": True, "roi_pc_sha256": digest(stock_pcs),
        "roi_pc_count": len(stock_pcs) // 4, "roi_shift_executions": hits,
        "stock_cycles_per_shift": slli_cost, "stock_cycles_per_doubled_add": add_cost,
        "expected_roi_cycles_saved": expected, "measured_roi_cycles_saved": measured,
        "roi_cycle_reduction_fraction": measured / stock["window_cycles"],
        "speedup_at_unchanged_clock": stock["window_cycles"] / control["window_cycles"],
        "hardware_builds": 0, "lut_delta": 0,
        "native_limits": {"cpus": 1, "timeout_seconds_per_run": TIMEOUT_SECONDS, "max_cycles_per_run": MAX_CYCLES},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", required=True, choices=FLAT_PINS)
    for name in ("elf", "flat", "observer", "spike-log"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--readelf", default="readelf")
    parser.add_argument("--emit-elf", type=Path)
    parser.add_argument("--emit-flat", type=Path)
    parser.add_argument("--emit-pcs", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.program, args.elf, args.flat, args.spike_log, args.observer, args.readelf,
                           args.emit_elf, args.emit_flat, args.emit_pcs), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
