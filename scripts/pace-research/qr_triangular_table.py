"""Measure one shared uint16_t QR triangular table on the retained stock PicoRV32."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from shutil import copyfile
from struct import pack
import subprocess

from aha_bound_firmware import FLAGS, ROOT, require, run, verify_assembly_tools
from edn_fir_trace import RDINSTRET, RDINSTRET_MASK
from edn_narrow_execution import COMMIT, REG, file_digest, pico_startup, run_spike
from stock_double import BASE, linked_layout

STUDY = ROOT / "results/cpu-node-pace"
NATIVE = ROOT / "results/pace-cycle-selection/native"
QR = Path("benchmarks/embench/src/qrduino")
SUPPORT = Path("benchmarks/embench/support")
LINK = Path("src/spike-setup/memory-layout.ld")
SOURCES = (Path("benchmarks/embench-hooks.c"), SUPPORT / "main.c", SUPPORT / "beebsc.c",
           *(QR / f"{name}.c" for name in ("qrencode", "qrframe", "qrtest")))
MASK_WRITE = """  // y*y = 1+3+5...
  bt = y;
  bt *= y;
  bt += y;
  bt >>= 1;
  bt += x;"""
MASK_READ = """  bt = y;
  bt += y * y;
#if 0
  // bt += y*y;
  unsigned s = 1;
  while (y--)
    {
      bt += s;
      s += 2;
    }
#endif
  bt >>= 1;
  bt += x;"""
LOOKUP = "  bt = qr_triangular[y] + x;"
DECLARATION = "#include <stdint.h>\nextern const uint16_t qr_triangular[256];\n"
TABLE = tuple(y * (y + 1) // 2 for y in range(256))
TABLE_BYTES = pack("<256H", *TABLE)
MEM = re.compile(rb"\bmem (0x[0-9a-f]{8})(?: (0x[0-9a-f]+))?\b")
POINTERS = ("qrframe", "strinbuf", "framebase", "framask")


def toolchain(args, stock_pin):
    verify_assembly_tools(args.cross)
    require(file_digest(args.spike) == stock_pin["rebuild"]["spike_binary_sha256"], "Wrong pinned Spike")
    hardware = json.loads((STUDY / "software/edn-stock-double.json").read_bytes())
    require(file_digest(args.observer) == hardware["provenance"]["observer_executable_sha256"], "Wrong stock observer")
    return str(args.cross / "riscv-none-elf-")


def prepare(work, embench, pins, optimize):
    for name, digest in pins.items():
        relative = Path(name)
        if relative.is_relative_to("benchmarks/embench"):
            path = embench / relative.relative_to("benchmarks/embench")
        else:
            path = ROOT / relative
        require(file_digest(path) == digest, f"Wrong pinned source file {name}")
        target = work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(path, target)
    target = work / "hw/sw/startup.S"
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(ROOT / "hw/sw/startup.S", target)
    if not optimize:
        return
    for name, function, old in (("qrencode", "ismasked", MASK_READ), ("qrframe", "setmask", MASK_WRITE)):
        path = work / QR / f"{name}.c"
        content = path.read_text()
        require(content.count(old) == 1 and f"{function} (unsigned char x, unsigned char y)" in content,
                f"Unexpected triangular-index source or coordinate type in {name}")
        new = DECLARATION + content.replace(old, LOOKUP)
        if name == "qrframe":
            rows = [", ".join(str(x) for x in TABLE[i:i + 8]) for i in range(0, len(TABLE), 8)]
            new += "\nconst uint16_t qr_triangular[256] = {\n  " + ",\n  ".join(rows) + "\n};\n"
        path.write_text(new)


def build(work, prefix):
    flags = [*FLAGS, "-I", str(SUPPORT)]
    env = {"PATH": str(Path(prefix).parent) + ":/usr/bin:/bin", "LC_ALL": "C"}

    def call(*args):
        subprocess.run(args, cwd=work, env=env, check=True, timeout=60)

    for name, start in (("pico", "hw/sw/startup.S"), ("spike", "src/spike-setup/startup.S")):
        obj = f"{name}-startup.o"
        call(prefix + "gcc", *flags, "-c", start, "-o", obj)
        call(prefix + "gcc", *flags, "-nostartfiles", "-T", LINK, obj, *SOURCES, "-lm", "-o", f"{name}.elf")
        call(prefix + "objcopy", "-O", "binary", f"{name}.elf", f"{name}.bin")
    spike, pico = ((work / f"{role}.bin").read_bytes() for role in ("spike", "pico"))
    require(pico_startup(spike) == pico, "Pico and Spike flat images differ beyond startup")
    elf = work / "spike.elf"
    layout, markers = linked_layout(elf, prefix + "readelf")
    records = {}
    for line in run(prefix + "nm", "-S", elf).decode().splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] in {*POINTERS, "WD", "WDB", "heap", "freeframe", "qr_triangular"}:
            addr, size, kind, symbol = fields
            records[symbol] = (int(addr, 16), int(size, 16), kind)
    return elf, layout, markers, records, pico, spike


def snapshots(log, labels, symbols):
    """Reconstruct every complete frame directly from committed writes to the linked image."""
    heap, heap_size, _ = symbols["heap"]
    memory = bytearray(heap_size)
    written = bytearray(heap_size)
    global_addrs = {name: range(symbols[name][0], sum(symbols[name][:2])) for name in (*POINTERS, "WD", "WDB")}
    global_bytes = {addr: 0 for addresses in global_addrs.values() for addr in addresses}
    global_begin, global_end = min(global_bytes), max(global_bytes) + 1
    table, table_size, _ = symbols.get("qr_triangular", (0, 0, None))
    periods = Counter()
    frames, markers, exits = [], [], []
    raw, pcs = sha256(), sha256()
    table_indices = Counter()
    with log.open("rb") as stream:
        for commit, line in enumerate(stream, 1):
            raw.update(line)
            rec = COMMIT.fullmatch(line)
            require(rec is not None, f"Malformed commit {commit}")
            _, address, encoding, effects = rec.groups()
            pc, word = int(address, 16), int(encoding, 16)
            if word & RDINSTRET_MASK == RDINSTRET:
                [(_, value)] = REG.findall(effects)
                markers.append((commit, int(value, 16)))
                continue
            is_timed = len(markers) == 1
            if is_timed:
                pcs.update(pack("<I", pc))
            if pc == symbols["freeframe"][0]:
                vals = {name: int.from_bytes(bytes(global_bytes[i] for i in addresses), "little")
                        for name, addresses in global_addrs.items()}
                wd, wdb = vals["WD"], vals["WDB"]
                require(0 < wd <= 255 and wdb == (wd + 7) // 8, "Invalid QR dimensions at frame completion")
                frame = {"timed": is_timed, "dimensions": [wd, wdb], "buffers": {}}
                for name in POINTERS:
                    addr = vals[name] - heap
                    size = (TABLE[wd] + 7) // 8 if name == "framask" else wd * wdb
                    require(0 <= addr and addr + size <= heap_size and all(written[addr:addr + size]),
                            f"Unobserved or invalid snapshot for {name}")
                    data = memory[addr:addr + size]
                    frame["buffers"][name] = {"bytes": size, "sha256": sha256(data).hexdigest()}
                frames.append(frame)
            op = word & 0x7f
            if op in (0x03, 0x23) and (effect := MEM.search(effects)):
                addr = int(effect[1], 16)
                if op == 0x23:
                    require(effect[2] is not None, "Store missing committed value")
                    value = int(effect[2], 16)
                    width = 1 << ((word >> 12) & 7)
                    require(width in (1, 2, 4), "Unexpected store width")
                    value_bytes = value.to_bytes(4, "little")[:width]
                    if heap <= addr < heap + heap_size:
                        i = addr - heap
                        require(i + width <= heap_size, "Out-of-range heap store")
                        memory[i:i + width] = value_bytes
                        written[i:i + width] = b"\x01" * width
                    if addr < global_end and addr + width > global_begin:
                        for i, byte in enumerate(value_bytes, addr):
                            if i in global_bytes:
                                global_bytes[i] = byte
                    if addr == labels["tohost"]:
                        exits.append((commit, value))
                elif table <= addr < table + table_size:
                    require(word & 0x707f == 0x5003 and (addr - table) % 2 == 0, "Wrong table load encoding")
                    i = (addr - table) // 2
                    [(_, result)] = REG.findall(effects)
                    require(int(result, 16) == TABLE[i], "Wrong committed triangular table value")
                    periods["timed_table_loads" if is_timed else "outside_window_table_loads"] += 1
                    table_indices[i] += is_timed
    require(len(markers) == 2 and markers[1][1] - markers[0][1] == markers[1][0] - markers[0][0],
            "Incomplete retire window")
    require(len(exits) == 1 and exits[0][0] > markers[1][0] and exits[0][1] == 1, "Failed QR verifier")
    require(len(frames) == 6 and [f["timed"] for f in frames] == [False, True, True, True, True, True],
            "Expected one warmup and five timed frame completions")
    return {"commits_sha256": raw.hexdigest(), "ordered_timed_pc_sha256": pcs.hexdigest(),
            "instret": markers[1][1] - markers[0][1], "instret_start": markers[0][1], "instret_stop": markers[1][1],
            "full_frame_snapshots": frames, "table_loads": dict(periods),
            "timed_table_indices": {i: n for i, n in sorted(table_indices.items()) if n},
            "exit_word": exits[0][1]}


def measure(args):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()), "Use one allocated CPU and empty scratch")
    profile = json.loads((STUDY / "stock-shifts/qrduino-source.json").read_bytes())
    native_path = NATIVE / "stock.json"
    native = json.loads(native_path.read_bytes())
    require(file_digest(native_path) == profile["frozen_stock"]["receipt_sha256"], "QR archive identity differs")
    prefix = toolchain(args, profile)
    variants = {}
    for name in ("stock", "table"):
        work = args.work / name
        prepare(work, args.embench, profile["rebuild"]["stock_source_hashes"], name == "table")
        elf, layout, labels, symbols, pico, spike = build(work, prefix)
        table = symbols.get("qr_triangular")
        if name == "table":
            require(table is not None and table[1:] == (512, "R"), "Expected one readonly 512-byte triangular table")
            off = table[0] - BASE
            require(pico[off:off + 512] == TABLE_BYTES and spike[off:off + 512] == TABLE_BYTES,
                    "Table encoding differs from arithmetic for some uint8_t input")
        else:
            require(table is None and sha256(pico).hexdigest() == native["stock_flat_images"]["qrduino"]
                    and sha256(spike).hexdigest() == profile["stock_image_sha256"], "Rebuilt stock flat hashes differ")
        pcs_file = work / "pico.pcs"
        observed = json.loads(run(args.observer, work / "pico.bin",
                                  *(hex(labels[k]) for k in ("tohost", "instret_start", "instret_stop")),
                                  "100000000", pcs_file))
        require(observed["exit_word"] == 1 and observed["error"] is None, "Retained stock verifier failed")
        if name == "stock":
            old = native["stock"]["qrduino"]
            require(observed["window_cycles"] == int(old["cycles"]) and observed["instret"] == int(old["instret"]),
                    "Rebuilt stock counters differ from archived QR")
        log = work / "spike.log"
        run_spike(args.spike, elf, log)
        trace = snapshots(log, labels, symbols)
        require(trace["instret"] == observed["instret"] and trace["ordered_timed_pc_sha256"] == file_digest(pcs_file),
                "Spike and Pico ordered PCs or retirement count disagree")
        if name == "stock":
            require(trace["commits_sha256"] == profile["stock_trace_sha256"]
                    and trace["instret_start"] == profile["trace_window"]["instret_start"]
                    and trace["instret_stop"] == profile["trace_window"]["instret_stop"],
                    "Rebuilt stock Spike trace differs from archived QR")
        else:
            require(trace["table_loads"].get("timed_table_loads", 0) > 0, "No observed triangular table loads")
        variants[name] = {"pico_flat_bytes": len(pico), "pico_text_bytes": layout["size"],
                          "pico_flat_sha256": sha256(pico).hexdigest(), "spike_flat_sha256": sha256(spike).hexdigest(),
                          "spike_elf_sha256": file_digest(elf), "stock_cpu": observed, "spike": trace}
    stock, table = variants["stock"], variants["table"]
    require(stock["spike"]["full_frame_snapshots"] == table["spike"]["full_frame_snapshots"],
            "QR frame or mask changed")
    a, b = (row["stock_cpu"]["window_cycles"] for row in (stock, table))
    prior = json.loads((STUDY / "build-acquisition/qr-transfer.json").read_bytes())
    observed = prior["policies"]["empirical_gain"]["requests"][0]["observed_outcome"]
    challengers = [c for c in prior["candidates"] if c["identity"] != prior["policies"]["empirical_gain"]["requests"][0]["candidate_id"]
                   and a / (a - c["optimistic_saved"]) > observed["speedup"]]
    require(len(challengers) == 2 and prior["stock_cycles"] == a, "Different theoretical challengers or baseline")
    return {"schema": "isaforge.qr_triangular_table.v1", "configuration": native["config"],
            "qr_source_receipt_sha256": file_digest(STUDY / "stock-shifts/qrduino-source.json"),
            "retained_observer_sha256": file_digest(args.observer), "spike_sha256": file_digest(args.spike),
            "table_entries": len(TABLE), "table_bytes": len(TABLE_BYTES), "max_table_value": TABLE[-1],
            "table_sha256": sha256(TABLE_BYTES).hexdigest(), "firmware": variants, "cycles_saved": a - b,
            "stock_clock_speedup": a / b, "net_flat_bytes": table["pico_flat_bytes"] - stock["pico_flat_bytes"],
            "net_text_bytes": table["pico_text_bytes"] - stock["pico_text_bytes"],
            "historical_first_core": observed, "same_original_baseline_ratio_to_historical_first": (a / b) / observed["speedup"],
            "challenger_original_cycle_bounds": [{
                "formula": c["formula"], "max_modeled_cycles_saved": c["optimistic_saved"],
                "max_modeled_speedup_at_stock_clock": a / (a - c["optimistic_saved"])} for c in challengers],
            "new_candidate_hardware_simulations": 0, "new_hardware_builds": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("work", "cross", "embench", "spike", "observer"):
        parser.add_argument("--" + key, type=lambda v: Path(v).resolve(), required=True)
    print(json.dumps(measure(parser.parse_args()), indent=1, allow_nan=False))
