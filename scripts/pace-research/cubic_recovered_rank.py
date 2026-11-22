"""Replay Cubic selection using its verified application and recovered muldf3 assembly."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from cubic_library_opportunity import CUBIC, ROOT, archive, require, selection, stock_counts, timing
from cubic_libgcc_sites import FUNCTION, OBJECT, exact_link_map, run, words
from hw.engine.asmscan import scan
from hw.engine.rewrite import rewrite

FLAGS = ["-march=rv32im", "-mabi=ilp32"]
SECTION = ".text.__muldf3"


def read(path):
    return json.loads(path.read_text())


def authenticate(assembly, stock_elf, prefix, work, stock, object_audit):
    libgcc = run(prefix, "gcc", *FLAGS, "-print-libgcc-file-name").decode().strip()
    require(Path(libgcc).is_absolute() and Path(libgcc).is_file(),
            "Compiler could not resolve packaged libgcc. Use a clean environment with the cross bin directory on PATH.")
    packaged = work / OBJECT
    packaged.write_bytes(run(prefix, "ar", "p", libgcc, OBJECT))
    binary = work / "stock.bin"
    run(prefix, "objcopy", "-O", "binary", stock_elf, binary)
    require(archive.digest(packaged.read_bytes()) == object_audit["object_sha256"]
            and archive.digest(binary.read_bytes()) == stock["stock_image_sha256"],
            "Packaged member or stock executable differs from qualification")
    lines = scan(str(assembly), str(work), prefix, FLAGS)
    rebuilt = work / (assembly.name + ".o")
    mapping, original, _, proof = exact_link_map(prefix, packaged, stock_elf)
    rebuilt_words = words(run(prefix, "objdump", "-d", "-j", SECTION, rebuilt).decode())
    packaged_relocs = run(prefix, "objdump", "-r", "-j", SECTION, packaged)
    rebuilt_relocs = run(prefix, "objdump", "-r", "-j", SECTION, rebuilt)
    # The file-format header includes the path. Relocation rows include target symbols.
    require(rebuilt_words == original and rebuilt_relocs.splitlines()[3:] == packaged_relocs.splitlines()[3:],
            "Reassembled function words or relocations differ from packaged member")
    instructions = {line.number: line for line in lines if line.isInstruction and line.section == SECTION}
    listed_words = {}
    for line in instructions.values():
        for index, word in enumerate(line.words):
            offset = line.offset + 4 * index
            require(offset not in listed_words, "Two assembly instructions share an object offset")
            listed_words[offset] = word
    require(listed_words == original, "Assembler listing does not cover exactly the original function words")
    return lines, instructions, mapping, {
        "assembly_sha256": archive.digest(assembly.read_bytes()),
        "packaged_member_sha256": object_audit["object_sha256"],
        "function_text_sha256": archive.digest(
            b"".join(word.to_bytes(4, "little") for _, word in sorted(original.items()))
        ),
        "function_text_bytes": 4 * len(original),
        "object_link_proof": proof,
        "stock_image_sha256": stock["stock_image_sha256"],
    }


def source_sites(assembly, work, prefix, lines, instructions, mapping, records, counts, *, retained_input_root=False):
    results = {}
    for candidate in records:
        formula = candidate["formula"]
        expected = {
            tuple(int(pc, 16) for pc in site["pcs"]): site["blockRuns"]
            for site in candidate["occurrences"] if site["symbols"] == [FUNCTION]
        }
        slot = {"slot": 0, "funct3": 0, "formula": formula, "size": candidate["size"]}
        sites, _, _ = rewrite([str(assembly)], {"slots": [slot]}, str(work), prefix, FLAGS,
                              scanned={str(assembly): lines}, retained_input_root=retained_input_root)
        status = {}
        exclusions = Counter()
        verified = {}
        rejected = []
        for site in sites:
            require(site["function"] == FUNCTION, "Unexpected assembly function match")
            member_lines = [instructions[number] for number in site["lines"]]
            if not all(len(line.words) == 1 and line.offset in mapping for line in member_lines):
                require(site["status"] == "skipped", "Legal source site cannot be mapped one word per member")
                exclusions["skipped_unmapped_assembly_shape"] += 1
                continue
            pcs = tuple(mapping[line.offset] for line in member_lines)
            require(pcs not in status, "Repeated source match for one original PC tuple")
            status[pcs] = site["status"]
            if pcs in expected:
                require(all(counts[pc] == expected[pcs] for pc in pcs),
                        f"Finder and qualified PC run counts disagree for {formula}")
                if site["status"] == "fused":
                    verified[pcs] = {"stock_executions": expected[pcs], "encoding_assembly": site["fused"]}
                else:
                    exclusions["finder_site_rejected_by_rewriter"] += 1
                    rejected.append({
                        "member_pcs": [hex(pc) for pc in pcs],
                        "stock_executions": expected[pcs],
                        "reasons": [re.sub(r"line \d+", "line N", reason) for reason in site["reasons"]],
                    })
            elif site["status"] == "fused":
                label = ("legal_without_exact_finder_occurrence"
                         if all(counts[pc] > 0 for pc in pcs) else "legal_with_unexecuted_member")
                exclusions[label] += 1
            else:
                exclusions["skipped_without_exact_finder_occurrence"] += 1
        exclusions["finder_site_without_source_match"] = len(expected.keys() - status.keys())
        results[formula] = {
            "finder_sites": len(expected),
            "verified": verified,
            "static_legal_sites": sum(site["status"] == "fused" for site in sites),
            "exclusions": dict(exclusions),
            "rejected": rejected,
        }
    return results


def rank(work, stock, qualification, records, source, *, retained_input_root=False):
    placement = CUBIC / "cubic-placement.csv"
    require(archive.digest(placement.read_bytes()) == stock["placement_sha256"],
            "Application placement receipt differs")
    rows = archive.rows(placement)
    formulas = {row["formula"] for row in records}
    require(len(rows) == len(formulas) == len(records) == len(source) == 195
            and formulas == {row["formula"] for row in rows},
            "Expected all 195 distinct qualified formulas")
    details = []
    for row, candidate in zip(rows, records):
        if retained_input_root:
            row["retained_input_root"] = True
        formula = row["formula"]
        require((formula, int(row["finder_saved"]), int(row["size"]), int(row["finder_sites"]))
                == (candidate["formula"], candidate["saved"], candidate["size"], candidate["places"]),
                "Application placement and finder records disagree")
        recovered = source[formula]
        verified = recovered["verified"]
        library_runs = sum(site["stock_executions"] for site in verified.values())
        app_sites = int(row["placeable_sites_executed"])
        app_saved = int(row["placeable_saved"])
        app_pcs = {
            int(pc, 16) for site in stock["verified_placement_detail"].get(formula, [])
            if site["status"] == "fused" for pc in site["pcs"]
        }
        require(app_pcs.isdisjoint(pc for pcs in verified for pc in pcs), "Application and member site overlap")
        row["placeable_sites_executed"] = app_sites + len(verified)
        row["placeable_sites"] = int(row["placeable_sites"]) + recovered["static_legal_sites"]
        row["placeable_saved"] = app_saved + (candidate["size"] - 1) * library_runs
        row["unmatched_static_legal_sites_with_unknown_runs"] = (
            int(row["unmatched_static_legal_sites_with_unknown_runs"])
            + recovered["exclusions"].get("legal_without_exact_finder_occurrence", 0)
        )
        details.append({
            "formula": formula,
            "application_sites": app_sites,
            "application_saved_instructions": app_saved,
            "finder_sites_in_member": recovered["finder_sites"],
            "verified_member_sites": len(verified),
            "verified_member_stock_executions": library_runs,
            "combined_placeable_saved_instructions": row["placeable_saved"],
            "finder_sites_outside_recovered_scope": candidate["places"] - app_sites - recovered["finder_sites"],
            **recovered["exclusions"],
        })
    joint = work / "placement.csv"
    with joint.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    points = {}
    for name in ("v1", "resource"):
        ref = f"{stock['historical_git_revision']}:results/2026-10-13-prospective/final/inference/{name}.json"
        payload = subprocess.check_output(["git", "show", ref], cwd=ROOT)
        require(archive.digest(payload) == qualification["point_inputs_sha256"][name]["archived"],
                f"Frozen {name} points changed")
        path = work / f"{name}.json"
        selected = [point for point in json.loads(payload)
                    if point["benchmark"] == "cubic" and point["formula"] in formulas]
        path.write_text(json.dumps(selected))
        points[name] = path

    policies = {}
    for builds in (1, 3):
        request = work / "rank.json"
        subprocess.run([
            sys.executable, "-B", str(ROOT / "scripts/replay_cycle_selection.py"), "rank", "--program", "cubic",
            "--placement", str(joint), "--original-points", str(points["v1"]),
            "--resource-points", str(points["resource"]), "--cap", "250", "--builds", str(builds),
            "--stock-cycles", str(stock["stock"]["window_cycles"]), "--output", str(request),
        ], check=True, timeout=30)
        receipt = read(request)
        previous = read(CUBIC / f"requests-{builds}.json")
        require(receipt["median_offset"] == previous["median_offset"]
                and receipt["calibration_builds"] == previous["calibration_builds"],
                "Frozen correction changed")
        for choices in receipt["policies"].values():
            for entry in choices:
                entry.update(timing(stock["stock"]["window_cycles"], entry["estimated_cycles_saved"]))
        policies[str(builds)] = receipt
    return details, policies, archive.digest(joint.read_bytes())


def execution_check(receipt, source, identity, authentication):
    expected = {}
    for site in receipt["sites"]:
        count = site["expected_stock_executions"]
        require(site["observed_fused_executions"] == count, "Prior functional execution count differs")
        pcs = tuple(int(pc, 16) for pc in site["marked_member_pcs"])
        expected[pcs] = {"stock_executions": count, "encoding_assembly": site["encoding_assembly"]}
    execution = receipt["execution"]
    counts = sum(site["stock_executions"] for site in expected.values())
    require(receipt["packaged_member_sha256"] == authentication["packaged_member_sha256"]
            and receipt["matched_function_text_sha256"] == authentication["function_text_sha256"]
            and receipt["marked_hardware_flat_sha256"] == authentication["stock_image_sha256"]
            and expected == source[identity["formula"]]["verified"]
            and len(expected) == identity["matching_object_sites"] == 8
            and counts == execution["retired_reduction"] == execution["custom_writes_checked_in_roi"]
            and execution["fused_exit_status"] == 0,
            "Source replay did not reproduce all eight functionally exercised sites exactly")
    return {"formula": identity["formula"], "sites": len(expected), "stock_executions": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly", type=Path, required=True)
    parser.add_argument("--stock-elf", type=Path, required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--execution-receipt", type=Path, required=True)
    parser.add_argument("--retained-input-root", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    stock = read(CUBIC / "cubic-stock-and-sites.json")
    records = read(CUBIC / "cubic-local-candidates.json")
    identity = read(CUBIC / "library-object-identity.json")
    qualification = read(CUBIC / "qualification.json")
    counts = stock_counts(stock)
    with TemporaryDirectory(prefix="isaforge-cubic-source-rank-") as work:
        work = Path(work)
        lines, instructions, mapping, authentication = authenticate(
            args.assembly, args.stock_elf, args.prefix, work, stock, identity,
        )
        source = source_sites(args.assembly, work, args.prefix, lines, instructions, mapping, records, counts,
                              retained_input_root=args.retained_input_root)
        details, policies, placement_sha256 = rank(work, stock, qualification, records, source,
                                                  retained_input_root=args.retained_input_root)
        crosscheck = execution_check(read(args.execution_receipt), source, identity, authentication)
    totals = Counter({"legal_without_exact_finder_occurrence": 0, "skipped_unmapped_assembly_shape": 0})
    for row in details:
        totals.update({key: value for key, value in row.items() if key != "formula"})
    selection.write_json(args.output, {
        "schema": "isaforge.cubic_recovered_source_rank.v1",
        **({"retained_input_root": True} if args.retained_input_root else {}),
        "scope": [
            "Singleton rewriter decisions on recovered muldf3 assembly and previously verified Cubic application placements.",
            "Credit requires an exact finder member-PC tuple and its qualified stock execution count. Legal source matches without an exact finder occurrence receive zero credit.",
            ("One- and three-build prefixes order separate singleton opportunities. "
             "Separate execution receipts verify the low16 and add-low16 replacements."
             if args.retained_input_root else
             "One- and three-build prefixes order separate singleton opportunities. Only the low16 member replacement has functional execution evidence."),
            "The functional crosscheck reads the separate execution receipt after ranking and cannot influence the selected order.",
            "Cycle and LUT4 values are existing pre-build projections. Candidate FPGA timing and cap fit remain unmeasured.",
        ],
        "authentication": authentication,
        "stock_pc_trace_sha256": stock["stock_observer"]["roi_pcs_sha256"],
        "input_candidate_sha256": archive.digest((CUBIC / "cubic-local-candidates.json").read_bytes()),
        "combined_placement_sha256": placement_sha256,
        "functional_crosscheck": crosscheck,
        "formulas_replayed": len(records),
        "formulas_with_credited_placement": sum(row["combined_placeable_saved_instructions"] > 0 for row in details),
        "totals_are_formula_memberships": dict(totals),
        "requests": policies,
        "source_counts": details,
        "verified_member_sites": [
            {"formula": formula, "member_pcs": [hex(pc) for pc in pcs], **site}
            for formula, result in source.items() for pcs, site in result["verified"].items()
        ],
        "rejected_member_finder_sites": [
            {"formula": formula, **site} for formula, result in source.items() for site in result["rejected"]
        ],
        "new_hardware_opportunities_charged": 0,
        "new_model_fits": 0,
    })


if __name__ == "__main__":
    main()
