"""Replay the fixed WikiSort multiply/divide low-halfword software edits on Cubic."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil

from wikisort_mask import (
    ARCH, CUBIC, DIV_ASSEMBLY, PAIRS, SOURCE_HASH, digest, link_firmware,
    pinned_library, rebuild_division, require, run, transform,
)


def observe(log, names, masked, member_sizes=None, local_sites=()):
    """Read the two-member value streams together from pinned Spike's RV32 commit log."""
    member_sizes = member_sizes or {"muldf3": len(PAIRS), "divdf3": len(PAIRS)}
    members = tuple(member_sizes)
    sites = {(member, i): names[f"{member}_low16_{i}"] for member in members for i in range(member_sizes[member])}
    values = {site: sha256() for site in sites}
    counts, entries = Counter(), Counter()
    watch = {format(pc, "08x").encode(): site for site, pc in sites.items()}
    entry_pc = {format(names[member + "_mask_entry"], "08x").encode(): member for member in members}
    registers = {0: 0}
    markers, retired = [], 0
    with log.open("rb") as stream:
        for line in stream:
            if not line.startswith(b"core   0: 3 0x"):
                require(not line.startswith(b"core"), "Unexpected Spike commit format")
                continue
            # Keep the previous register values until after validating the current
            # instruction. The pinned RV32 Spike logger prints one destination for
            # an integer write, followed by any memory effects.
            fields = line.split()
            pc, raw = fields[3][2:], fields[4][3:-1]
            writes_register = len(fields) > 6 and fields[5].startswith(b"x")
            if writes_register:
                rd, value = int(fields[5][1:]), int(fields[6], 16)
            if raw.startswith(b"c02") and int(raw, 16) & 0xfffff07f == 0xc0202073:
                require(writes_register, "Retirement marker lacks destination")
                markers.append(value)
            elif len(markers) == 1:
                retired += 1
                if pc in entry_pc:
                    entries[entry_pc[pc]] += 1
                if pc in watch:
                    site = watch[pc]
                    word = int(raw, 16)
                    require(writes_register and rd == (word >> 7) & 31, "Missing site destination")
                    if site[0] in masked:
                        mask_reg = rd if site in local_sites else 1
                        require(word & 0xfe00707f == 0x00007033 and (word >> 20) & 31 == mask_reg and
                                registers[mask_reg] == 65535 and
                                value == registers[(word >> 15) & 31] & 65535, "Incorrect masked value")
                    else:
                        require(word & 0xfff0707f == 0x01005013, "Unexpected stock root")
                    counts[site] += 1
                    values[site].update(value.to_bytes(4, "little"))
            if writes_register and rd:
                registers[rd] = value
    require(len(markers) == 2 and markers[1] - markers[0] == retired + 1, "Unreconciled Spike ROI")
    return dict(instret=retired + 1, entries=dict(entries), sites={
        name: [dict(pc=hex(sites[name, i]), executions=counts[name, i],
                    values_sha256=values[name, i].hexdigest()) for i in range(member_sizes[name])] for name in members})


def measure(args):
    prior, library = pinned_library(args)
    div_asm, div_provenance = rebuild_division(args, prior, library)
    pin = json.loads((CUBIC.parent / "cubic-stock-and-sites.json").read_text())
    archive = json.loads((CUBIC.parent / "cubic-local-candidates.json").read_text())
    candidate, = (row for row in archive if row["formula"] == "srli(slli(in0,16),16)")
    expected = {int(site["pcs"][-1], 16): site["blockRuns"] for site in candidate["occurrences"]
                if site["symbols"] in (["__muldf3"], ["__divdf3"])}
    app = [args.application / (stem + ".s") for stem in
           ("embench-hooks", "main", "beebsc", "basicmath_small", "libcubic")]
    results = {}
    for mode, masked in (("stock", set()), ("multiply", {"muldf3"}), ("both", {"muldf3", "divdf3"})):
        folder = args.work / mode
        folder.mkdir()
        local = folder / "libgcc.a"
        shutil.copyfile(library, local)
        objects = []
        for member, source in (("muldf3", args.member), ("divdf3", div_asm)):
            assembly = transform(source, "masked" if member in masked else "marked", division=member == "divdf3")
            asm = folder / (member + ".s")
            asm.write_text(assembly.replace("ws_", member + "_"))
            obj = folder / (member + ".o")
            run(args.prefix + "gcc", *ARCH, "-c", asm, "-o", obj)
            objects.append(obj)
        run(args.prefix + "ar", "r", local, *objects)
        _, binary, names = link_firmware(args.prefix, folder, local, objects, app, "cpu", "hw/sw/startup.S")
        if mode == "stock":
            require(digest(binary) == pin["stock_image_sha256"], "Cubic marked control differs from stock")
        elapsed = json.loads(run(args.simulator, binary, *(hex(names[n]) for n in
                                 ("tohost", "instret_start", "instret_stop")), "100000000", capture_output=True).stdout)
        require(elapsed["error"] is None and elapsed["exit_word"] == 1, "Cubic stock CPU verification failed")
        elf, spike_bin, names = link_firmware(args.prefix, folder, local, objects, app, "spike", "src/spike-setup/startup.S")
        cpu, spike = binary.read_bytes(), spike_bin.read_bytes()
        require(cpu[:8] == spike[:8] and cpu[12:] == spike[12:] and cpu[8:12].hex() == "13000000" and
                spike[8:12].hex() == "73905230", "Spike startup mismatch")
        log = folder / "commits.log"
        run(args.spike, "--isa=rv32im_zicntr", "-m16", "--log-commits", "--log=" + str(log), elf, capture_output=True)
        trace = observe(log, names, masked)
        require(trace["instret"] == elapsed["instret"], "Stock CPU and Spike retirements differ")
        if mode == "stock":
            require(expected == {int(s["pc"], 16): s["executions"] for sites in trace["sites"].values() for s in sites}
                    and elapsed == pin["stock"], "Archived finder or Cubic counters did not reproduce")
        else:
            retired_delta = 0
            for member, sites in trace["sites"].items():
                old = results["stock"]
                require(trace["entries"][member] == old["entries"][member], "Changed initialization counts")
                for previous, current in zip(old["sites"][member], sites, strict=True):
                    require(previous["executions"] == current["executions"] and
                            previous["values_sha256"] == current["values_sha256"], "Ordered site values changed")
                if member in masked:
                    retired_delta += sum(s["executions"] for s in sites) - 2 * trace["entries"][member]
            require(results["stock"]["instret"] - trace["instret"] == retired_delta, "Retirement accounting differs")
        results[mode] = dict(cpu=elapsed, cpu_binary_sha256=digest(binary), spike_binary_sha256=digest(spike_bin), **trace)
    stock_cycles = results["stock"]["cpu"]["window_cycles"]
    return dict(program="cubic", bounded_transfer="exact WikiSort mask source edits in two GCC 15.2.0 members",
                muldf3_assembly_sha256=SOURCE_HASH, divdf3_assembly_sha256=DIV_ASSEMBLY, **div_provenance,
                stock_simulator_sha256=digest(args.simulator), spike_sha256=digest(args.spike), gcc_sha256=prior["gcc_binary_sha256"],
                measurements=results, cycles_saved={name: stock_cycles - row["cpu"]["window_cycles"] for name, row in results.items()},
                combined_stock_speedup=stock_cycles / results["both"]["cpu"]["window_cycles"], added_lut4=0, new_hardware_builds=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    for arg in ("division-source", "headers", "application", "member", "simulator", "spike", "work"):
        parser.add_argument("--" + arg, type=Path, required=True)
    print(json.dumps(measure(parser.parse_args()), indent=2))
