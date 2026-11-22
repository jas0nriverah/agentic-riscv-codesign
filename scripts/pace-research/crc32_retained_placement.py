"""Check retained-root placement at the two archived CRC32 random-generator sites.

Run with the pinned xPack bin directory on PATH. --observer is the existing
stock Vcore_top retirement observer documented in the Cubic stock qualification.
For the rank-one execution receipt, build the extension from the repository root
with the pinned Spike f8a060b source ($src) and configured build ($build):

    module load boost/1.82.0-atomic
    taskset -c 6 g++ -std=c++20 -O2 -shared -fPIC -iquote "$build" -iquote "$src/riscv" -iquote "$src" -iquote "$src/softfloat" -iquote "$src/disasm" scripts/pace-research/crc32_lcg_spike.cc -o "$scratch/crc32_lcg.so"
    env -i PATH="$cross:$dtc_bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" OMP_NUM_THREADS=1 taskset -c 6 timeout 300 /usr/bin/python3 -B scripts/pace-research/crc32_retained_placement.py --prefix "$cross/riscv-none-elf-" --embench "$embench" --observer "$observer" --spike "$build/spike" --extension "$scratch/crc32_lcg.so"

The hardware stock-only placement receipt uses the same Python command without
--spike and --extension. The functional receipt separately records retirement
and checked register results; Spike supplies no hardware timing measurements.
"""
import argparse
from array import array
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "hw/engine")]
import replay_cycle_selection as selection
from asmscan import scan
from cubic_source_rewrite import digest
from hw.isaforge.features import parse_formula
from hw.isaforge.rtl import evaluate_formula
from src.tracing import COMMIT, REGISTER_VALUE
from placeability import symbols
from rewrite import rewrite, write

ARCHIVE = selection.archive
BASE = ROOT / "results/pace-cycle-selection"
FLAGS = ["-march=rv32im", "-mabi=ilp32", "-O2", "-std=gnu17", "-DCPU_MHZ=1", "-DWARMUP_HEAT=1"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, timeout=60)


def functional_check(work, link, prefix, files, formula, spike, extension, expected_runs, stock_instret):
    require(selection.singleton_id(formula) == "05553fcb3faf", "Functional extension requires archived rank 1")
    _, marked = link([work / (Path(f).stem + ".marked.s") for f in files], "marked-spike", spike=True)
    hw = (work / "stock.bin").read_bytes()
    image = marked.read_bytes()
    require(hw[8:12] == bytes.fromhex("13000000") and image[8:12] == bytes.fromhex("73905230")
            and hw[:8] + hw[12:] == image[:8] + image[12:], "Unexpected marked Spike startup")
    labels, fused = link([work / (Path(f).stem + ".fused.s") for f in files], "fused-spike", spike=True)
    elf = fused.with_suffix(".elf")
    word = (2 << 25) | (15 << 20) | (10 << 15) | (10 << 7) | 0x0b  # a0, a0, a5
    listing = run(prefix + "objdump", "-d", "--disassemble=rand_beebs", elf).decode().splitlines()
    pc, = (int(parts[0][:-1], 16) for line in listing if len(parts := line.split()) > 2 and parts[1] == f"{word:08x}")
    pinned = json.loads((ROOT / "results/cpu-node-pace/cubic/source-execution.json").read_text())
    require(digest(spike) == pinned["execution"]["spike_sha256"], "Unexpected Spike executable")
    params = [spike, "--isa=rv32im_zicntr", "-m16"]
    run(*params, marked.with_suffix(".elf"))
    trace = work / "commits.log"
    run(*params, "--extlib=" + str(extension), "--extension=crc32_lcg", "--log-commits", "--log=" + str(trace), elf)
    tree = parse_formula(formula)
    registers = {0: 0}
    markers, verify_args = [], []
    total = in_window = retired = 0
    with trace.open() as stream:
        for line in stream:
            commit = COMMIT.match(line)
            if not commit:
                require(not line.startswith("core"), "Unrecognized Spike commit")
                continue
            address, raw, effects = commit.groups()
            address, insn = int(address, 16), int(raw, 16)
            writes = {int(reg): int(val, 16) for reg, val in REGISTER_VALUE.findall(effects)}
            if address == labels["verify_benchmark"]:
                verify_args.append(registers[10])
            if insn & 0x7f == 0x0b:
                require(address == pc and insn == word, "Unexpected custom instruction")
                expected = evaluate_formula(tree, registers[10], registers[15])
                require(writes == {10: expected}, "Custom result differs from pre-instruction formula evaluation")
                total += 1
                if len(markers) == 1:
                    in_window += 1
            if insn & 0xfffff07f == 0xc0202073:
                markers.append(writes[(insn >> 7) & 31])
            elif len(markers) == 1:
                retired += 1
            registers.update((reg, value) for reg, value in writes.items() if reg)
    require(verify_args == [11433] and len(markers) == 2 and markers[1] - markers[0] == retired + 1
            and in_window == expected_runs and stock_instret - (retired + 1) == 4 * in_window,
            "Benchmark result, site count, or measured retirement reduction mismatch")
    return {"archive_singleton": selection.singleton_id(formula), "emitted_word": hex(word), "fused_pc": hex(pc),
            "marked_spike_flat_sha256": digest(marked), "fused_spike_flat_sha256": digest(fused),
            "spike_sha256": digest(spike), "extension_sha256": digest(extension),
            "extension_source_sha256": digest(Path(__file__).with_name("crc32_lcg_spike.cc")),
            "commit_log_sha256": digest(trace), "marked_exit_status": 0, "fused_exit_status": 0,
            "verified_benchmark_value": verify_args[0], "all_custom_writes_checked": total,
            "roi_custom_writes_checked": in_window, "fused_instret_markers": markers,
            "fused_instret": retired + 1, "stock_instret": stock_instret,
            "measured_retired_reduction": stock_instret - (retired + 1)}


def check(work, prefix, embench, observer, spike=None, extension=None, *, stock_audit=None):
    receipt = json.loads((BASE / "native/stock.json").read_text())
    stock = receipt["stock"]["crc32"]
    required_hash = receipt["stock_flat_images"]["crc32"]
    tools = json.loads((BASE / "native/environment.json").read_text())["tools"]
    gcc = prefix + "gcc"
    require(ARCHIVE.digest(Path(gcc).read_bytes()) == tools["xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-gcc"]["sha256"],
            "Compiler differs from the pinned xPack distribution")
    files = []
    flags = [*FLAGS, "-I", str(embench / "support")]
    for source in (ROOT / "benchmarks/embench-hooks.c", embench / "support/main.c",
                   embench / "support/beebsc.c", embench / "src/crc32/crc_32.c"):
        asm = str(work / (source.stem + ".s"))
        run(gcc, *flags, "-S", source, "-o", asm)
        files.append(asm)
    scanned = {f: scan(f, str(work), prefix, flags) for f in files}

    def link(inputs, name, *, spike=False):
        elf = work / (name + ".elf")
        binary = work / (name + ".bin")
        run(gcc, *flags, "-nostartfiles", "-T", ROOT / "src/spike-setup/memory-layout.ld",
            ROOT / ("src/spike-setup/startup.S" if spike else "hw/sw/startup.S"), *inputs, "-lm", "-o", elf)
        run(prefix + "objcopy", "-O", "binary", elf, binary)
        if not spike:
            require(ARCHIVE.digest(binary.read_bytes()) == required_hash, f"{name} differs from measured stock")
        return symbols(elf, prefix)[0], binary

    original, binary = link(files, "stock")
    trace = work / "stock-pcs.u32"
    observed = json.loads(run(observer, binary, *(hex(original[k]) for k in ("tohost", "instret_start", "instret_stop")),
                              "400000000", trace))
    require(observed["error"] is None and observed["exit_word"] == 1
            and observed["window_cycles"] == int(stock["cycles"]) and observed["instret"] == int(stock["instret"]),
            "Stock observer failed benchmark or counter verification")
    data = trace.read_bytes()
    pcs = array("I")
    pcs.frombytes(data)
    require(sys.byteorder == "little" and pcs.itemsize == 4 and len(pcs) == observed["instret"] - 1,
            "Incomplete retirement trace")
    counts = Counter(pcs)
    if stock_audit is not None:
        return stock_audit(work, prefix, flags, files, scanned, counts, link)
    fold = json.loads((BASE / "folds.json").read_text())["crc32"]
    points = selection.model_points()
    placement = [r for r in ARCHIVE.rows(ARCHIVE.RESULTS / "placeability.csv") if r["program"] == "crc32"]
    stock_mhz = receipt["archive_crc32_clock_mhz"]
    reference, = (r for r in ARCHIVE.rows(ARCHIVE.RESULTS / "sweep-top10-placeable.csv")
                  if r["program"] == "crc32" and Path(r["build"]).name == "8157fa297620")
    require(reference["verified"] == reference["stock_unchanged"] == "True", "Reference core failed verification")
    execution = None
    rows = []
    for row in placement[:2]:
        formula, size = row["formula"], int(row["size"])
        build = selection.singleton_id(formula)
        archive = json.loads((ARCHIVE.RESULTS / "builds" / (build + ".json")).read_text())
        manifest = {"slots": archive["slots"]}
        prior, = archive["programs"]["crc32"]["sites"]
        require(prior["formula"] == formula and prior["function"] == "rand_beebs"
                and prior["status"] == "skipped" and int(row["finder_sites"]) == 1, "Unexpected archived site")
        modes = {}
        for retained in (False, True):
            sites, edits, _ = rewrite(files, manifest, str(work), prefix, flags, scanned,
                                      retained_input_root=retained)
            site, = sites
            for f in files:
                write(f, str(work), edits)
            labels, _ = link([work / (Path(f).stem + ".marked.s") for f in files], "marked")
            members = [labels[label] for label in site["labels"]]
            runs = prior["runs"]
            require([hex(pc) for pc in members] == prior["pcs"] and len(set(members)) == size
                    and all(counts[pc] == runs for pc in members) and site["function"] == prior["function"]
                    and site["original"] == prior["original"], "Source / marked PC / trace join mismatch")
            if retained:
                require(site["status"] == "fused" and site["placed_at"] == "root", "Expected retained-root placement")
                modes["retained"] = {"status": site["status"], "placement": site["placed_at"], "encoding": site["fused"]}
            else:
                require(site["status"] == prior["status"] and site["reasons"] == prior["reasons"],
                        "Default placement differs from archive")
                modes["default"] = {"status": site["status"], "reasons": site["reasons"]}
        if spike and build == "05553fcb3faf":
            execution = functional_check(work, link, prefix, files, formula, spike, extension, runs, observed["instret"])
        saved = (size - 1) * runs
        require(saved == int(row["finder_saved"]) == int(row["gap"]), "Unexpected archived finder savings")
        cycles = selection.estimated_cycles_saved(formula, size, saved)
        baseline = observed["window_cycles"]
        point = points.get(ARCHIVE.candidate_id("crc32", formula))
        median_mhz = archive["fmax_mhz"]["median"]
        prior_result = archive["programs"]["crc32"]
        require(prior_result["verified"] and prior_result["stock_unchanged"] and
                prior_result["cycles"] == prior_result["baseline_cycles"] == baseline, "Archive baseline mismatch")
        rows.append({"archive_rank": int(row["rank"]), "formula": formula, "archive_singleton": build,
                     "function": prior["function"], "stock_pcs": prior["pcs"], "observed_stock_runs_per_member": runs,
                     "placement": modes, "projected_retired_instructions_saved": saved,
                     "projected_cycles_saved": cycles, "projected_speedup_at_stock_clock": baseline / (baseline - cycles),
                     "break_even_clock_retention": (baseline - cycles) / baseline,
                     "projected_candidate_cycles": baseline - cycles,
                     "archive_default_crc_cycles": prior_result["cycles"],
                     "archive_core_median_mhz": median_mhz, "archive_measured_delta_lut4": archive["luts"]["delta"],
                     "projected_speedup_at_archived_clocks": (baseline / (baseline - cycles)) * min(1, median_mhz / stock_mhz),
                     "frozen_resource_isolated_lut4": point,
                     "frozen_integrated_point_lut4": None if point is None else point + fold["median_offset"]})
    if spike:
        require(execution is not None, "Rank-one functional check missing")
        return execution
    return {"schema": "isaforge.crc32_retained_root_transfer.v1", "stock_image_sha256": required_hash,
            "stock_window_pc_u32le_sha256": ARCHIVE.digest(data), "stock_cycles": observed["window_cycles"],
            "stock_instret": observed["instret"], "stock_exit_word": observed["exit_word"],
            "stock_observer_sha256": ARCHIVE.digest(observer.read_bytes()), "source_flags": FLAGS,
            "marked_images_equal_stock": 4, "resource_fold_median_offset_lut4": fold["median_offset"],
            "archive_stock_median_mhz": stock_mhz,
            "archive_verified_reference": {"build": Path(reference["build"]).name, "formula": reference["formula"],
                                           "cycles_saved": int(reference["cycle_delta"]),
                                           "delta_lut4": int(reference["lut_delta"]), "speedup": float(reference["speedup"])},
            "first_same_protocol_validation_among_tested": max(rows, key=lambda r: r["projected_speedup_at_archived_clocks"])["archive_singleton"],
            "rows": rows, "scope": "Two overlapping singleton alternatives from a previously measured workload. "
            "This receipt executes stock firmware. Savings are model projections. Fresh candidate cycles, routing, area, "
            "and cap feasibility require matched hardware measurements."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True, help="Absolute xPack riscv-none-elf- tool prefix")
    parser.add_argument("--embench", type=Path, required=True)
    parser.add_argument("--observer", type=Path, required=True)
    parser.add_argument("--spike", type=Path, help="Run rank-one software verification using this pinned Spike")
    parser.add_argument("--extension", type=Path, help="Matching crc32_lcg functional extension shared library")
    args = parser.parse_args()
    if bool(args.spike) != bool(args.extension):
        parser.error("--spike and --extension must be supplied together")
    with TemporaryDirectory() as directory:
        print(json.dumps(check(Path(directory), args.prefix, args.embench.resolve(), args.observer.resolve(),
                               args.spike and args.spike.resolve(), args.extension and args.extension.resolve()), indent=2))
