"""Measure a single five-tap FIR unroll on the retained stock PicoRV32 simulator."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
from struct import iter_unpack
import time

from constant_operand_sites import from_flat
from constant_operand_transfer import elf_text, memset_targets
from edn_fir_trace import audit
from edn_narrow_headroom import ordinary_inventory
from edn_narrow_execution import file_digest, pico_startup, run_spike
from narrow_multiply_sites import prove
from stock_double import BASE, ROOT, check, digest, linked_layout, observe, replace_shifts

RESULTS = ROOT / "results/cpu-node-pace"
EDN = Path("benchmarks/embench/src/edn/libedn.c")
SUPPORT = Path("benchmarks/embench/support")
SETUP = ("src/spike-setup/startup.S", "src/spike-setup/memory-layout.ld", "benchmarks/embench-hooks.c")
FIR_SOURCE = "e94f8a6707d37be7cf6b5ed2227903da41988cfcd3ac145b791c756714420ff5"
LOOP = """      for (j = 0; j < ORDER; j++)
\t{
\t  sum += array1[i + j] * coeff[j];
\t}"""


def unroll(source):
    check(digest(source) == FIR_SOURCE, "Unexpected EDN translation unit")
    code = source.decode()
    check(code.count(LOOP) == 1 and "#define ORDER 50\n" in code, "Unexpected FIR trip count or body")
    body = "\n".join(f"\t  sum += array1[i + j + {k}] * coeff[j + {k}];" for k in range(5))
    return code.replace(LOOP, "      for (j = 0; j < ORDER; j += 5)\n\t{\n" + body + "\n\t}").encode()


def compile_variant(work, source, cross):
    (work / EDN).parent.mkdir(parents=True)
    (work / EDN).write_bytes(source)
    flags = ["-march=rv32im", "-mabi=ilp32", "-O2", "-std=gnu17", "-DCPU_MHZ=1", "-DWARMUP_HEAT=1"]
    env = {"PATH": str(cross) + ":/usr/bin:/bin", "LC_ALL": "C"}
    # GCC otherwise embeds a random temporary object name in the ELF symbol table.
    subprocess.run([cross / "riscv-none-elf-gcc", *flags, "-c", SETUP[0], "-o", "startup.o"],
                   cwd=work, env=env, check=True, timeout=60)
    args = [*flags, "-I", SUPPORT, "-nostartfiles", "-T", SETUP[1], "startup.o", SETUP[2], SUPPORT / "main.c",
            SUPPORT / "beebsc.c", EDN, "-lm", "-o", "linked.elf"]
    subprocess.run([cross / "riscv-none-elf-gcc", *args], cwd=work, env=env, check=True, timeout=60)
    subprocess.run([cross / "riscv-none-elf-objcopy", "-O", "binary", "linked.elf", "spike.bin"],
                   cwd=work, env=env, check=True, timeout=60)
    elf = work / "linked.elf"
    layout, symbols = linked_layout(elf, cross / "riscv-none-elf-readelf")
    flat = (work / "spike.bin").read_bytes()
    offset, size = layout["elf_file_offset"], layout["size"]
    contents = elf.read_bytes()
    check(contents[offset:offset + size] == flat[:size], "Flat text differs from linked ELF")
    doubled, shifts = replace_shifts(flat, BASE, size)
    control = work / "double.elf"
    control.write_bytes(contents[:offset] + doubled[:size] + contents[offset + size:])
    lines = subprocess.check_output([cross / "riscv-none-elf-nm", "-S", control], text=True, timeout=30)
    fir, = (line.split() for line in lines.splitlines() if line.endswith(" T fir"))
    start, length = int(fir[0], 16), int(fir[1], 16)
    out, = (line.split() for line in lines.splitlines() if line.endswith(" b output"))
    addr, size = int(out[0], 16), int(out[1], 16)
    check(size == 800, "Expected EDN's 200-word output array")
    return control, pico_startup(doubled), symbols, (start, start + length), (addr, addr + size), shifts


def width_summary(elf, flat, raw_pcs):
    text, _, entries, memset = elf_text(elf)
    words = from_flat(flat, BASE, text["size"])
    indirect = memset_targets({"memset": memset, "text": text, "elf_function_and_entry_pcs": entries}, flat, words)
    result = prove(words, entry_points=entries, indirect_targets=indirect)
    counts = Counter(pc for (pc,) in iter_unpack("<I", raw_pcs))
    check(not result["control_flow_gaps"] and not counts.keys() - words.keys(), "Incomplete control-flow proof")
    timed = [s for s in result["sites"] if counts[s["pc"]]]
    return {"timed_mul_executions": sum(counts[s["pc"]] for s in timed),
            "certified_signed16_executions": sum(counts[s["pc"]] for s in timed if s["signed16_pair"]),
            "timed_sites": len(timed), "certified_sites": sorted(hex(s["pc"]) for s in timed if s["signed16_pair"])}


def worker_seconds():
    return sum(r.ru_utime + r.ru_stime for r in
               (resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)))


def measure(args):
    start_time, start_cpu = time.monotonic(), worker_seconds()
    check(len(os.sched_getaffinity(0)) == 1, "Pin this experiment to one allocated CPU")
    check(not any(args.work.iterdir()), "Use an empty work directory")
    old = json.loads((RESULTS / "software/edn-stock-double.json").read_bytes())
    execution = json.loads((RESULTS / "software/edn-narrow-execution.json").read_bytes())
    pins = json.loads((RESULTS / "setup/tools.json").read_bytes())["executables"]
    tools_used = {"spike": args.spike, "stock_observer": args.observer}
    for name in ("gcc", "objcopy", "readelf", "nm", "objdump"):
        exe = args.cross / ("riscv-none-elf-" + name)
        tools_used[name] = exe
        keys = [p["sha256"] for k, p in pins.items() if k.split("/")[-1] == exe.name]
        if keys:
            check(file_digest(exe) in keys, f"Wrong pinned {name}")
    hashes = {name: file_digest(path) for name, path in tools_used.items()}
    check(hashes["stock_observer"] == old["provenance"]["observer_executable_sha256"]
          and hashes["spike"] == execution["provenance"]["spike_sha256"], "Stock observer or Spike hash mismatch")
    source = (args.embench / "src/edn/libedn.c").read_bytes()
    rows = {}
    inputs = {}
    stages = {}

    def timed(name, fn, *params, **kw):
        start, cpu = time.monotonic(), worker_seconds()
        result = fn(*params, **kw)
        stages[name] = {"elapsed_s": round(time.monotonic() - start, 3), "worker_cpu_s": round(worker_seconds() - cpu, 3)}
        return result

    for name, code in (("stock", source), ("unrolled", unroll(source))):
        work = args.work / name
        work.mkdir()
        for item in SETUP:
            dest = work / item
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / item, dest)
        (work / SUPPORT).parent.mkdir(parents=True)
        (work / SUPPORT).symlink_to(args.embench / "support", target_is_directory=True)
        elf, flat, symbols, fir, output, shifts = timed(name + "_compile", compile_variant, work, code, args.cross)
        raw, pcs = timed(name + "_stock_simulator", observe, args.observer, work, "pico", flat, symbols)
        check(raw["error"] is None and raw["exit_word"] == 1 and raw["instret"] == len(pcs) // 4 + 1,
              "Stock simulator verifier, markers or PC length failed")
        rows[name] = {"source_sha256": digest(code), "linked_sha256": file_digest(work / "linked.elf"),
                      "elf_sha256": file_digest(elf), "pico_flat_sha256": digest(flat),
                      "pico_flat_bytes": len(flat), "pico_text_bytes": elf_text(elf.read_bytes())[0]["size"],
                      "doubled_static_shifts": len(shifts), "fir_address": hex(fir[0]), "fir_bytes": fir[1] - fir[0],
                      "output_array_address": hex(output[0]), "output_array_bytes": output[1] - output[0],
                      "symbols": {k: hex(v) for k, v in symbols.items()}, "stock_cpu": raw,
                      "pico_roi_pcs_sha256": digest(pcs), **width_summary(elf.read_bytes(), flat, pcs)}
        _, signature, conventional = timed(name + "_finder", ordinary_inventory, elf, pcs,
                                           tools_used["objdump"], raw["instret"] - 1)
        rows[name]["ordinary_finder"] = {"max_size": 4, "inventory_sha256": signature,
                                        "formulas": len(conventional), "best_cycle_saving_ceiling": conventional[0]}
        if name == "stock":
            checked = json.loads((RESULTS / "software/edn-stock-double-finder.json").read_bytes())
            check(checked["updated_inventory_sha256"] == signature, "Prior finder inventory differs")
            check(file_digest(work / "spike.bin") == old["provenance"]["linked_spike_flat_sha256"] and
                  {k: hex(v) for k, v in symbols.items()} == old["observer_symbols"] and
                  digest(flat) == old["provenance"]["control_pico_flat_sha256"] and raw == old["control"]
                  and digest(pcs) == old["roi_pc_sha256"], "Reference compilation or simulation differs")
        trace = work / "spike.log"
        timed(name + "_spike", run_spike, args.spike, elf, trace)
        inputs[name] = (trace, fir, symbols["tohost"], output)

    a, b = inputs["stock"], inputs["unrolled"]
    comparison = timed("independent_trace_audit", audit, a[0], b[0], stock_fir=a[1], unrolled_fir=b[1],
                       stock_tohost=a[2], unrolled_tohost=b[2], stock_output=a[3], unrolled_output=b[3])
    stock, fast = (rows[name]["stock_cpu"]["window_cycles"] for name in ("stock", "unrolled"))
    for name, variant in rows.items():
        trace = comparison[name]
        check(trace["roi_commits"] + 1 == variant["stock_cpu"]["instret"]
              and trace["ordered_roi_pcs_sha256"] == variant["pico_roi_pcs_sha256"]
              and trace["timed_mul_streams"]["all"]["executions"] == variant["timed_mul_executions"],
              f"Spike and stock CPU ROI differ for {name}")
    frozen = json.loads((RESULTS / "narrow-multiply/headroom.json").read_bytes())
    hits = rows["unrolled"]["certified_signed16_executions"]
    assumed_service = frozen["serial"]["service_cycles"]
    estimated_new_cycles = fast - hits * (40 - assumed_service)
    best_conventional = rows["unrolled"]["ordinary_finder"]["best_cycle_saving_ceiling"]["occurrence_savings_upper"]
    check(0 < estimated_new_cycles <= fast and 0 <= best_conventional < fast, "Invalid projected cycle budget")
    check(stock == frozen["stock_cycles"] and frozen["certified_timed_mul_executions"]
          == rows["stock"]["certified_signed16_executions"], "Pre-unroll model replay differs")
    stages["total"] = {"elapsed_s": round(time.monotonic() - start_time, 3),
                       "worker_cpu_s": round(worker_seconds() - start_cpu, 3),
                       "cpu_affinity": sorted(os.sched_getaffinity(0)), "allocation": os.environ.get("SLURM_JOB_ID")}
    return {"schema": "isaforge.edn_fir_unroll.v1", "configuration": old["configuration"],
            "unroll_factor": 5, "variants": rows, "spike": comparison, "tool_sha256": hashes,
            "speedup_same_cpu": stock / fast, "cycles_saved": stock - fast,
            "delta_integrated_lut4": 0, "new_hardware_builds": 0,
            "frozen_edn_spec_sha256": file_digest(RESULTS / "narrow-multiply/prepared.json"),
            "serial_headroom": {
                "candidate_cycles_and_fmax_measured": False,
                "assumed_service_cycles": assumed_service,
                "frozen_candidate_estimated_cycles": frozen["serial"]["projected_cycles"],
                "frozen_candidate_required_clock_ratio_vs_new_software": frozen["serial"]["projected_cycles"] / fast,
                "unrolled_candidate_estimated_cycles": estimated_new_cycles,
                "unrolled_candidate_estimated_speedup_at_stock_clock": fast / estimated_new_cycles,
                "unrolled_candidate_required_clock_ratio_vs_new_software": estimated_new_cycles / fast,
                "unrolled_candidate_required_clock_ratio_vs_best_ordinary_upper": estimated_new_cycles / (fast - best_conventional),
            }}, stages


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("embench", "cross", "spike", "observer", "work"):
        p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    args = p.parse_args()
    result, timing = measure(args)
    (args.work / "timings.json").write_text(json.dumps(timing, indent=2) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
