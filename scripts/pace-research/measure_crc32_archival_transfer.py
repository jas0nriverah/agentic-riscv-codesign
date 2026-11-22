"""Measure frozen optimized CRC32 images with the original archived core designs."""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import statistics
import subprocess
import time

from measure_crc32_joint import MARKERS, RESULTS, ROOT, SOURCE, SPEC, SYMBOLS, check, read, verified_run, write

FREEZE = "7a7c475c289b13371a698403d9446af3efc1224e"
PROTOCOL = RESULTS / "optimized-transfer/protocol.json"
STOCK_CSV = ROOT / "hw/results/baseline.csv"
STOCK_ROUTES = ROOT / "hw/dryrun/critical_paths.csv"
ARCHIVE = ROOT / "hw/engine/results/builds"
CORES = {
    "stock": ("stock", "c6b4c1a65bccbdc8eaf5275521f2b639f96d3379"),
    "frequency": ("235506ca168e", "07d32f3e5d3eb78efdff020b9bf20faaee94bcd0"),
    "cycle_first": ("8157fa297620", "ca721229e7f584d0d6704a07c9288e8be343fb41"),
}
SOURCE_FILES = (
    "hw/rtl/picorv32.v", "hw/rtl/core_top.v", "hw/sim/core_sim.cpp", "hw/synth/core_top.pcf",
    "hw/synth/ice40.ys", "hw/hw.mk", "Makefile",
)
ENGINE_FILES = (
    "hw/engine/units.py", "hw/isaforge/__init__.py", "hw/isaforge/rtl.py",
    "hw/isaforge/features.py", "hw/engine/engine.mk", "hw/engine/rewrite.py",
    "hw/engine/asmscan.py", "src/tracing.py",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def show(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT, timeout=10)


class Transfer:
    def __init__(self, args):
        self.args = args
        self.work = args.work.resolve()
        self.cross = args.tools / "xpack-riscv-none-elf-gcc-15.2.0-1"
        self.cad = args.tools / "oss-cad-suite"
        self.embench = args.tools / "embench-iot-0466a18e4f6b47e19598d7c6ba72916d54b68f65"
        self.deadline = time.monotonic() + 900
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "CC", "CXX")}
        self.env.update(VERILATOR_ROOT=str(self.cad / "share/verilator"), OMP_NUM_THREADS="1")
        self.cross_env = {"PATH": f"{self.cross / 'bin'}:/usr/bin:/bin"}
        self.data = {"status": "preflight", "physical_builds": 0, "maps": 0, "routes": 0,
                     "new_jobs": 0, "cores": {}, "fresh_crc32_pilot_status": "unmeasured"}

    def save(self):
        write(self.args.output, self.data)

    def command(self, command, log=None, **kwargs):
        remaining = min(180, self.deadline - time.monotonic())
        check(remaining > 0, "Transfer deadline elapsed")
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=remaining, **kwargs)
        if log is not None:
            log.write_bytes(result.stdout)
        return result

    def run(self, command, log=None, **kwargs):
        result = self.command(command, log, **kwargs)
        result.check_returncode()
        return result.stdout

    def preflight(self):
        protocol = read(PROTOCOL)
        check(PROTOCOL.read_bytes() == show(FREEZE, PROTOCOL.relative_to(ROOT)), "Transfer freeze changed")
        for name, expected in protocol["inputs_sha256"].items():
            if "crc32" in name or name.startswith("hw/") and "ec5462b8cfca" not in name:
                check(digest(ROOT / name) == expected, f"Frozen input changed: {name}")
        self.spec = read(SPEC)
        for name, expected in self.spec["complete_workload_and_placement_pins"].items():
            data = show(SOURCE, "hw/engine/rewrite.py") if name == "rewrite.py" else (SPEC.parent / name).read_bytes()
            check(hashlib.sha256(data).hexdigest() == expected, f"Original pilot input changed: {name}")
        cards = read(SYMBOLS)
        cpu = sorted(os.sched_getaffinity(0))
        job = os.environ["SLURM_JOB_ID"]
        allocation = dict(item.split("=", 1) for item in self.run(
            ["scontrol", "show", "job", "-o", job]).decode().split() if "=" in item)
        check(cpu == [4] and allocation["JobId"] == job and allocation["JobState"] == "RUNNING"
              and allocation["Account"] == "ece" and allocation["Partition"] == "pace-cpu"
              and allocation["QOS"] == "coe-ice" and "gpu" not in allocation["AllocTRES"],
              "Expected the existing PACE allocation on CPU 4")
        pins = read(RESULTS / "setup/tools.json")
        paths = {
            "gcc": Path(shutil.which("gcc")),
            "g++": Path(shutil.which("g++")),
            "oss-cad-suite/libexec/verilator_bin": self.cad / "libexec/verilator_bin",
            "riscv-none-elf-objcopy": self.cross / "bin/riscv-none-elf-objcopy",
            "riscv-none-elf-nm": self.cross / "bin/riscv-none-elf-nm",
            f"{self.cross.name}/bin/riscv-none-elf-gcc": self.cross / "bin/riscv-none-elf-gcc",
            f"{self.cross.name}/libexec/gcc/riscv-none-elf/15.2.0/cc1":
                self.cross / "libexec/gcc/riscv-none-elf/15.2.0/cc1",
        }
        tools = {name: digest(path) for name, path in paths.items()}
        for name, sha in tools.items():
            check(sha == pins["executables"][name]["sha256"], f"Unpinned tool: {name}")
        embench_sha = digest(self.args.tools / "embench.tar.gz")
        check(embench_sha == pins["distributions"]["embench.tar.gz"]["sha256"],
              "Unpinned Embench reference")
        self.data.update(protocol_commit=FREEZE, protocol_sha256=digest(PROTOCOL),
                         fresh_pilot_spec_sha256=digest(SPEC), allocation=job,
                         allocation_start=allocation["StartTime"], cpu_affinity=cpu,
                         hostname=os.uname().nodename, max_workers=1, tools_sha256=tools,
                         runner_sha256=digest(Path(__file__)), embench_archive_sha256=embench_sha,
                         started_at=datetime.now().isoformat(timespec="seconds"))
        self.data["optimized_firmware"] = {}
        for role, entry in self.spec["firmware"].items():
            sha = entry["firmware_sha256"]
            flat = self.args.firmware / f"{sha}.bin"
            elf = flat.with_suffix(".elf")
            check(digest(flat) == sha == cards[role]["firmware_sha256"]
                  and flat.stat().st_size == entry["bytes"] and digest(elf) == cards[role]["elf_sha256"],
                  f"Optimized firmware mismatch: {role}")
            repro = self.work / f"{role}-optimized.bin"
            self.run([self.cross / "bin/riscv-none-elf-objcopy", "-O", "binary", elf, repro])
            check(digest(repro) == sha and self.symbols(elf) == cards[role]["symbols"],
                  f"Optimized firmware ELF mismatch: {role}")
            self.data["optimized_firmware"][role] = cards[role]

    def symbols(self, elf):
        symbols = {}
        for line in self.run([self.cross / "bin/riscv-none-elf-nm", elf]).decode().splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[2] in MARKERS:
                check(fields[2] not in symbols, f"Ambiguous marker in {elf}")
                symbols[fields[2]] = int(fields[0], 16)
        check(set(symbols) == set(MARKERS) and len(set(symbols.values())) == 3, f"Missing markers in {elf}")
        return symbols

    def prepare(self, role):
        uid, revision = CORES[role]
        path = self.work / uid
        stock = role == "stock"
        folder = Path("generated/hw/engine") / uid
        archived = None if stock else json.loads(show(revision, (ARCHIVE / f"{uid}.json").relative_to(ROOT)))
        if not self.args.prepared:
            path.mkdir()
            tar = path / "source.tar"
            tar.write_bytes(self.run(
                ["git", "archive", revision, "Makefile", "hw", "benchmarks/embench-hooks.c", "src"], cwd=ROOT))
            self.run(["tar", "-xf", tar], cwd=path)
            tar.unlink()
            if not stock:
                candidates = [{"formula": slot["formula"], "size": slot["size"], "benchmark": slot["source"]}
                              for slot in archived["slots"]]
                write(path / "candidate.json", candidates)
                self.run(["python3", "hw/engine/units.py", "--candidates", "candidate.json", "--allow-mul"],
                         path / "generator.log", cwd=path)
            rtl = list(SOURCE_FILES[:2]) if stock else (path / folder / "rtl/files.txt").read_text().split()
            params = [] if stock else ["-GFUSED=2"]
            self.run([self.cad / "bin/verilator", "--cc", "--exe", "--build", "-j", "1", "-O3", "-Wno-fatal",
                      "--top-module", "core_top", *params, "-CFLAGS", "-std=c++17", "--Mdir", "sim",
                      *rtl, "hw/sim/core_sim.cpp", "-o", "Vcore_top"], path / "build.log", cwd=path, env=self.env)
            if not stock:
                (path / "benchmarks/embench").symlink_to(self.embench, target_is_directory=True)
                (path / folder / "sw/crc32").mkdir(parents=True)
                self.run(["make", "-j1", "PROGRAMS=crc32", "RISCV_PREFIX=riscv-none-elf-", f"EN_B={folder}",
                          "CANDIDATES=candidate.json", "ALLOW_MUL=1", "-o", "benchmarks/embench/.git",
                          folder / "programs/crc32-marked.bin", folder / "programs/crc32-fused.bin"],
                         path / "firmware.log", cwd=path, env=self.env)

        sources = SOURCE_FILES if stock else (*SOURCE_FILES, *ENGINE_FILES)
        receipt = self.data["cores"][role] = {
            "id": uid, "source_revision": revision, "FUSED": 0 if stock else 2, "FAST_MUL": 0,
            "source_sha256": {name: digest(path / name) for name in sources},
            "simulator_sha256": digest(path / "sim/Vcore_top"), "build_log_sha256": digest(path / "build.log"),
        }
        for name, sha in receipt["source_sha256"].items():
            check(sha == hashlib.sha256(show(revision, name)).hexdigest(), f"Source revision mismatch: {name}")
        check(receipt["source_sha256"]["hw/synth/core_top.pcf"] == self.spec["pcf_sha256"], "PCF changed")
        if archived is not None:
            self.verify_core(role, path, folder, receipt, archived)
        self.save()

    def verify_core(self, role, path, folder, receipt, archived):
        uid, revision = CORES[role]
        archive_path = (ARCHIVE / f"{uid}.json").relative_to(ROOT)
        current = read(ROOT / archive_path)
        manifest = read(path / folder / "manifest.json")
        check(manifest["id"] == archived["id"] == self.spec["firmware"][role]["core"]
              and manifest["priority"] == archived["priority"] == [self.spec["firmware"][role]["singleton"]],
              f"Singleton identity mismatch: {role}")
        # The later sweep changed only the source-program label on the frequency manifest.
        restored = json.loads(json.dumps(current))
        for dest, source in zip(restored["slots"], archived["slots"]):
            dest["source"] = source["source"]
        check(restored == archived, f"Physical archive changed: {role}")
        slots = []
        for slot, original in zip(manifest["slots"], archived["slots"]):
            restored = {**slot, "source": original["source"]}
            slots.append(restored)
        check(slots == archived["slots"] and len(manifest["slots"]) == len(slots)
              and manifest["micro_checks"] == archived["microtest"]["checks"],
              f"Hardware manifest changed: {role}")
        rtl = [path / name for name in (path / folder / "rtl/files.txt").read_text().split()]
        receipt.update(archived_receipt=str(archive_path), archived_receipt_sha256=digest(ROOT / archive_path),
                       original_receipt_sha256=hashlib.sha256(show(revision, archive_path)).hexdigest(),
                       manifest_sha256=digest(path / folder / "manifest.json"),
                       manifest_requested_source=manifest["slots"][0]["source"], archived_slots=archived["slots"],
                       generated_rtl_sha256={str(file.relative_to(path)): digest(file) for file in rtl[2:]},
                       synthesis_recipe_sha256=digest(path / folder / "engine.ys"),
                       firmware_build_log_sha256=digest(path / "firmware.log"), luts=archived["luts"]["engine"],
                       lut_delta=archived["luts"]["delta"], seed_mhz=archived["fmax_mhz"]["per_seed"])
        check(archived["luts"]["baseline"] == self.data["cores"]["stock"]["luts"]
              and receipt["luts"] - self.data["cores"]["stock"]["luts"] == receipt["lut_delta"],
              f"Stock area baseline mismatch: {role}")
        if role == "cycle_first":
            binding = read(RESULTS / "open-inventory/crc32-binding.json")["proof"]["cores"][uid]
            rtl_sha = hashlib.sha256(b"".join(rtl[3].read_bytes().splitlines(keepends=True)[2:])
                                     + rtl[2].read_bytes()).hexdigest()
            receipt["open_inventory_two_rtl_sha256"] = rtl_sha
            # The binding uses sorted filenames cx_s0.v, pcpi_engine.v.
            check(rtl_sha == binding["regenerated_rtl_sha256"], "Cycle-first generated RTL changed")

    def run_image(self, simulator, flat, symbols, expect="pass"):
        result = self.command([simulator, flat, *(hex(symbols[k]) for k in MARKERS), "400000000"])
        data = json.loads(result.stdout)
        check(result.returncode == (0 if expect == "pass" else 1), f"Unexpected simulator exit: {data}")
        if expect == "pass":
            check(data["error"] is None and data["exit_word"] == 1, f"Benchmark verification failed: {data}")
        else:
            check(data["error"] == "processor trap" and data["exit_word"] == 0, f"Expected trap: {data}")
        return data

    def archive_stock(self):
        stock = self.data["cores"]["stock"]
        with STOCK_CSV.open() as rows:
            baseline, = (row for row in csv.DictReader(rows) if row["benchmark"] == "crc32")
        with STOCK_ROUTES.open() as rows:
            seeds = {row["seed"]: float(row["fmax_mhz"]) for row in csv.DictReader(rows) if row["core"] == "stock"}
        stock.update(baseline_archive=str(STOCK_CSV.relative_to(ROOT)), baseline_archive_sha256=digest(STOCK_CSV),
                     seed_archive=str(STOCK_ROUTES.relative_to(ROOT)), seed_archive_sha256=digest(STOCK_ROUTES),
                     luts=int(baseline["luts"]), stock_mhz_convention=float(baseline["fmax_mhz"]), seed_mhz=seeds)
        self.baseline = baseline
        self.original_evidence = read(RESULTS / "early-capture/transfer/crc32.json")

    def controls(self):
        stock = self.data["cores"]["stock"]
        stock_sim = self.work / "stock/sim/Vcore_top"
        for role in ("frequency", "cycle_first"):
            uid, revision = CORES[role]
            core = self.data["cores"][role]
            path = self.work / uid
            simulator = path / "sim/Vcore_top"
            folder = path / "generated/hw/engine" / uid
            archived = json.loads(show(revision, core["archived_receipt"]))
            benchmark = archived["programs"]["crc32"]
            check(benchmark["verified"] and benchmark["stock_unchanged"], f"Invalid archive control: {role}")
            core["original_firmware"] = {}
            for variant in ("marked", "fused"):
                flat = folder / "programs" / f"crc32-{variant}.bin"
                elf = flat.with_suffix(".elf")
                symbols = self.symbols(elf)
                sha = digest(flat)
                if variant == "marked":
                    check(sha == self.original_evidence["stock_flat_sha256"], "Original stock bytes changed")
                    stock["original_control"] = self.run_image(stock_sim, flat, symbols)
                    check(stock["original_control"] == self.original_evidence["stock_cpu"],
                          "Rebuilt stock differs from the original stock control")
                    expected_cycles = int(self.baseline["cycles"])
                    expected_instret = int(self.baseline["instret"])
                    check(expected_cycles == benchmark["baseline_cycles"]
                          and expected_instret == benchmark["baseline_instret"], "Historical baseline differs")
                else:
                    expected_cycles = benchmark["cycles"]
                    expected_instret = benchmark["instret"]
                    if role == "cycle_first":
                        binding = read(RESULTS / "open-inventory/crc32-binding.json")["cores"][uid]
                        check(sha == binding["fused_flat_sha256"], "Original multiply bytes changed")
                control = self.run_image(simulator, flat, symbols)
                core["original_firmware"][variant] = {"sha256": sha, "symbols": symbols, "run": control}
                self.save()
                verified_run(control, expected_instret)
                check(control["window_cycles"] == expected_cycles, f"Original {role} {variant} cycles differ")
                if variant == "marked":
                    check(control == stock["original_control"], f"{role} changed stock execution")

            sites = read(folder / "sw/crc32/sites.json")["sites"]
            archive_sites = [{key: value for key, value in site.items() if key not in ("pcs", "runs")}
                             for site in benchmark["sites"]]
            check(sites == archive_sites, f"Rebuilt original rewrite differs for {role}")
            nm = self.run([self.cross / "bin/riscv-none-elf-nm", folder / "programs/crc32-marked.elf"])
            marked_labels = {fields[2]: int(fields[0], 16) for line in nm.decode().splitlines()
                             if len(fields := line.split()) == 3 and fields[2].startswith("hws_")}
            check(marked_labels == {label: int(pc, 16) for site in benchmark["sites"]
                                    for label, pc in zip(site["labels"], site["pcs"])},
                  f"Rebuilt original placement addresses differ for {role}")
            core["original_sites"] = benchmark["sites"]
            self.microtests(simulator, stock_sim, folder, core, archived["microtest"])
            self.save()

    def microtests(self, simulator, stock_sim, folder, core, archived):
        manifest = read(folder / "manifest.json")
        checks = core["microtests"] = {}
        for name, info in manifest["microtests"].items():
            historical = archived["runs"][name]
            check(info["expect"] == historical["expect"] and info["core"] == historical["core"]
                  and historical["ok"], f"Unexpected archive microtest identity: {name}")
            source = folder / "micro" / f"{name}.S"
            elf = source.with_suffix(".elf")
            flat = source.with_suffix(".bin")
            source_root = simulator.parent.parent
            self.run([self.cross / "bin/riscv-none-elf-gcc", "-march=rv32im_zicsr", "-mabi=ilp32",
                      "-nostartfiles", "-T", source_root / "src/spike-setup/memory-layout.ld", source, "-o", elf],
                     env=self.cross_env)
            self.run([self.cross / "bin/riscv-none-elf-objcopy", "-O", "binary", elf, flat])
            selected = stock_sim if info["core"] == "stock" else simulator
            run = self.run_image(selected, flat, self.symbols(elf), info["expect"])
            check(run["error"] == historical["error"] and run["exit_word"] == historical["exit_word"],
                  f"Microtest outcome mismatch: {name}")
            checks[name] = {"run": run, "expect": info["expect"], "binary_sha256": digest(flat)}
        xor_charge = checks["micro-xor-2x"]["run"]["window_cycles"] - checks["micro-xor-1x"]["run"]["window_cycles"]
        custom_charge = checks["micro-s0-2x"]["run"]["window_cycles"] - checks["micro-s0-1x"]["run"]["window_cycles"]
        # The original microtest generator uses 64 operations per additional block.
        formula, = archived["cycles_per_insn"]
        source = simulator.parent.parent / "hw/engine/units.py"
        check(custom_charge == 64 * archived["cycles_per_insn"][formula]
              and xor_charge == 64 * archived["cycles_per_xor"],
              f"Microtest cycle charge disagrees with archive: {source}")
        core["micro_cycle_differences"] = {"xor": xor_charge, "custom": custom_charge,
                                           "archive_custom_cycles": archived["cycles_per_insn"][formula]}

    def optimized(self):
        self.data["status"] = "verified_original_controls"
        self.save()
        stock = self.data["cores"]["stock"]
        run_stock = self.run_image(self.work / "stock/sim/Vcore_top", self.work / "stock-optimized.bin",
                                   self.data["optimized_firmware"]["stock"]["symbols"])
        stock["optimized_run"] = run_stock
        verified_run(run_stock, self.spec["expected_stock_instret"])
        check(run_stock["window_cycles"] == self.spec["expected_stock_program_cycles"], "Optimized stock cycles differ")
        placement = read(SPEC.parent / "crc32-joint-placement.json")
        expected_retires = {
            "frequency": self.spec["expected_stock_instret"] - next(
                entry["placed_saved"] for entry in placement["candidates"]
                if entry["formula"] == self.spec["firmware"]["frequency"]["singleton"]),
            "cycle_first": read(SPEC.parent / "crc32-invariant-multiply.json")["window_retired_instructions"],
        }
        allowed = set(map(str, self.spec["routing_seeds"]))
        check(self.spec["integrated_lut4_cap"] == 750, "Unexpected frozen cap")
        for role, core in self.data["cores"].items():
            check(set(core["seed_mhz"]) == allowed and min(core["seed_mhz"].values()) > 0,
                  f"Incomplete archive route evidence: {role}")
            core["archive_median_mhz"] = statistics.median(core["seed_mhz"].values())
            if role == "stock":
                continue
            check(core["lut_delta"] <= self.spec["integrated_lut4_cap"], f"{role} exceeds the original allowance")
            simulator = self.work / core["id"] / "sim/Vcore_top"
            core["optimized_stock_control"] = self.run_image(simulator, self.work / "stock-optimized.bin",
                                                              self.data["optimized_firmware"]["stock"]["symbols"])
            check(core["optimized_stock_control"] == run_stock, f"{role} perturbs the optimized stock control")
            run = self.run_image(simulator, self.work / f"{role}-optimized.bin",
                                 self.data["optimized_firmware"][role]["symbols"])
            core["optimized_run"] = run
            verified_run(run, expected_retires[role])
            ratio = run_stock["window_cycles"] / run["window_cycles"]
            clock_ratio = min(1.0, core["archive_median_mhz"] / stock["archive_median_mhz"])
            convention = min(1.0, core["archive_median_mhz"] / stock["stock_mhz_convention"])
            core["score"] = {
                "cycle_only_vs_optimized_stock": ratio,
                "archive_clock_vs_optimized_stock": ratio * clock_ratio,
                "archive_rounded_stock_convention_vs_optimized_stock": round(ratio * convention, 4),
                "cycle_only_vs_original_stock": int(self.baseline["cycles"]) / run["window_cycles"],
                "archive_clock_vs_original_stock": int(self.baseline["cycles"]) / run["window_cycles"] * clock_ratio,
                "cycles_saved_vs_optimized_stock": run_stock["window_cycles"] - run["window_cycles"],
                "cycles_saved_vs_original_fused": core["original_firmware"]["fused"]["run"]["window_cycles"]
                - run["window_cycles"],
            }
            self.save()
        stock["score"] = {"cycle_only_vs_optimized_stock": 1.0, "archive_clock_vs_optimized_stock": 1.0,
                          "cycle_only_vs_original_stock": int(self.baseline["cycles"]) / run_stock["window_cycles"]}
        self.data["preferred"] = max(self.data["cores"], key=lambda role:
                                     self.data["cores"][role]["score"]["archive_clock_vs_optimized_stock"])
        self.data["status"] = "measured_archive_clock_transfer"
        self.data["clock_provenance"] = (
            "Integrated LUTs and all ten seed clocks come from the original hardware campaign. "
            "Seed values are available only to 0.01 MHz. Raw nextpnr reports, mapped netlist digests "
            "and original tool binary hashes are absent. The newly reconstructed PACE Verilator "
            "executables measure firmware cycles only. The stock simulation uses the revision "
            "that published the stock seed table and matches the earlier baseline CRC32 counters."
        )

    def execute(self):
        self.work.mkdir(parents=True, exist_ok=True)
        self.save()
        try:
            self.preflight()
            if not self.args.prepared:
                wrapper = self.work / "riscv-none-elf-gcc"
                wrapper.write_text("#!/bin/bash\nexec env -i PATH=" + shlex.quote(self.cross_env["PATH"])
                                   + " " + shlex.quote(str(self.cross / "bin/riscv-none-elf-gcc")) + ' "$@"\n')
                wrapper.chmod(0o700)
                self.env.update(PATH=f"{self.work}:{self.cross / 'bin'}:{os.environ['PATH']}")
            self.prepare("stock")
            self.archive_stock()
            for role in ("frequency", "cycle_first"):
                self.prepare(role)
            self.controls()
            self.optimized()
        except (ValueError, OSError, subprocess.SubprocessError, KeyError) as failure:
            self.data["status"] = "failed"
            self.data["failure"] = str(failure)
            raise
        finally:
            self.data["finished_at"] = datetime.now().isoformat(timespec="seconds")
            self.data["runner_wall_seconds"] = 900 - (self.deadline - time.monotonic())
            self.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--firmware", type=lambda value: Path(value).resolve(),
                        default=ROOT / "generated/pace-tools/crc32-joint-firmware")
    parser.add_argument("--prepared", action="store_true", help="Continue from the existing simulator-only build")
    Transfer(parser.parse_args()).execute()


if __name__ == "__main__":
    main()
