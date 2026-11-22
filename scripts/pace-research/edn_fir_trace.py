"""Compare timed RV32 MUL operand and result streams for two EDN builds."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import Struct

from edn_narrow_execution import COMMIT, CUSTOM, DECODE_MASK, MASK, MUL, PHASES, REG, signed16
from stock_double import check


MUL_RECORD = Struct("<III")
PC_RECORD = Struct("<I")
OUTPUT_RECORD = Struct("<II")
FIR_TAPS = 50
FIR_OUTPUTS = 50
STORE = re.compile(rb"\bmem (0x[0-9a-f]{8}) (0x[0-9a-f]{8})\b")
RDINSTRET = 0xc0202073
RDINSTRET_MASK = 0xfffff07f


def scan(log, fir, tohost, output=None, *, custom_pcs=()):
    """Check a run and collect the ordered timed MULs by FIR membership."""
    start, stop = fir
    check(start < stop and start % 4 == stop % 4 == 0, "Invalid FIR symbol range")
    regs = [0] * 32
    raw_hash = sha256()
    roi_pc_hash = sha256()
    markers, marker_indices, exits = [], [], []
    store_tohost = re.compile(rb"\bmem 0x%08x (0x[0-9a-f]+)\b" % tohost)
    mul_counts = Counter()
    timed_sites = {"fir": Counter(), "other": Counter()}
    timed_streams = {"all": bytearray(), "fir": bytearray(), "other": bytearray()}
    signed16_fir_pairs = 0
    fir_roi_commits = 0
    output_stores = bytearray()
    accumulated = pending_products = output_count = 0
    if output is not None:
        output_start, output_stop = output
        check(output_start % 4 == output_stop % 4 == 0 and output_stop - output_start >= 4 * FIR_OUTPUTS,
              "Invalid FIR output symbol range")

    with Path(log).open("rb") as stream:
        for index, line in enumerate(stream, 1):
            raw_hash.update(line)
            rec = COMMIT.fullmatch(line)
            check(rec is not None, f"Malformed Spike commit at record {index}")
            _, address, encoding, effects = rec.groups()
            pc, word = int(address, 16), int(encoding, 16)
            writes = {int(reg): int(value, 16) for reg, value in REG.findall(effects)}
            if word & RDINSTRET_MASK == RDINSTRET:
                rd = (word >> 7) & 31
                check(len(markers) < 2, "Unexpected additional rdinstret marker")
                check(rd != 0 and set(writes) == {rd}, f"Missing rdinstret result at record {index}")
                markers.append(writes[rd])
                marker_indices.append(index)

            if word & 0x7f == 0x23 and (exit_write := store_tohost.search(effects)):
                exits.append((index, int(exit_write[1], 16)))

            in_fir = start <= pc < stop
            timed = len(markers) == 1 and index != marker_indices[0]
            if timed:
                roi_pc_hash.update(PC_RECORD.pack(pc))
                fir_roi_commits += in_fir
            form = word & DECODE_MASK
            if form in (MUL, CUSTOM):
                check((form == CUSTOM) == (pc in custom_pcs), f"Unexpected multiply form at {pc:#x}")
                rd = (word >> 7) & 31
                a, b = regs[(word >> 15) & 31], regs[(word >> 20) & 31]
                product = a * b & MASK
                expected_write = {rd: product} if rd else {}
                check(writes == expected_write, f"MUL commit write differs at record {index}")
                mul_counts[PHASES[len(markers)]] += 1
                if timed:
                    # Compiler register allocation can swap commutative operand roles.
                    record = MUL_RECORD.pack(min(a, b), max(a, b), product)
                    section = "fir" if in_fir else "other"
                    timed_streams["all"].extend(record)
                    timed_streams[section].extend(record)
                    timed_sites[section][pc] += 1
                    if in_fir and signed16(a) & MASK == a and signed16(b) & MASK == b:
                        signed16_fir_pairs += 1
                    if in_fir and output is not None:
                        accumulated = (accumulated + product) & MASK
                        pending_products += 1
                        check(pending_products <= FIR_TAPS, f"Missing FIR output store before record {index}")
            if timed and in_fir and output is not None and word & 0x7f == 0x23:
                store = STORE.search(effects)
                check(store is not None, f"Missing store effect at record {index}")
                store_address, value = (int(field, 16) for field in store.groups())
                if output_start <= store_address < output_stop:
                    offset = store_address - output_start
                    check((word >> 12) & 7 == 2, f"Expected word-sized FIR output store at record {index}")
                    check(pending_products == FIR_TAPS, f"Unexpected FIR output store at record {index}")
                    check(offset == 4 * (output_count % FIR_OUTPUTS),
                          f"Out-of-order FIR output store at record {index}")
                    signed_sum = accumulated if accumulated < 0x80000000 else accumulated - 0x100000000
                    expected = (signed_sum >> 15) & MASK
                    check(value == expected,
                          f"FIR output differs at record {index}: got {value:#010x}, expected {expected:#010x}")
                    output_stores.extend(OUTPUT_RECORD.pack(offset, value))
                    output_count += 1
                    accumulated = pending_products = 0
            for reg, value in writes.items():
                if reg:
                    regs[reg] = value

    check(len(markers) == 2 and markers[1] - markers[0] == marker_indices[1] - marker_indices[0],
          "Spike commit stream does not contain a complete ROI")
    check(len(exits) == 1 and exits[0][0] > marker_indices[1] and exits[0][1] == 1,
          "Expected one successful benchmark exit write after the ROI")
    check(timed_streams["fir"], "No timed MULs in the FIR symbol range")
    result = {
        "commits_sha256": raw_hash.hexdigest(),
        "logged_commits": index,
        "instret_markers": markers,
        "roi_commits": marker_indices[1] - marker_indices[0] - 1,
        "ordered_roi_pcs_sha256": roi_pc_hash.hexdigest(),
        "fir_roi_commits": fir_roi_commits,
        "tohost_exit_word": exits[0][1],
        "mul_executions_by_phase": {phase: mul_counts[phase] for phase in PHASES},
        "timed_mul_streams": {
            name: {"executions": len(records) // MUL_RECORD.size, "sha256": sha256(records).hexdigest()}
            for name, records in timed_streams.items()
        },
        "timed_mul_sites": {
            name: {hex(pc): count for pc, count in sorted(sites.items())}
            for name, sites in timed_sites.items()
        },
        "timed_fir_signed16_pairs": signed16_fir_pairs,
    }
    if output is not None:
        check(pending_products == 0 and output_count > 0 and output_count % FIR_OUTPUTS == 0,
              "Incomplete timed FIR output")
        result["timed_fir_output_stores"] = {
            "count": output_count,
            "invocations": output_count // FIR_OUTPUTS,
            "sha256": sha256(output_stores).hexdigest(),
        }
        timed_streams["fir_output"] = output_stores
    return result, timed_streams


def compare_streams(stock, unrolled, section):
    stock_count = len(stock) // MUL_RECORD.size
    unrolled_count = len(unrolled) // MUL_RECORD.size
    check(stock_count == unrolled_count,
          f"Timed {section} MUL count differs ({stock_count} stock, {unrolled_count} unrolled)")
    if stock != unrolled:
        for index, (expected, actual) in enumerate(
            zip(MUL_RECORD.iter_unpack(stock), MUL_RECORD.iter_unpack(unrolled)), 1
        ):
            check(expected == actual,
                  f"Timed {section} MUL operands or product differ at execution {index} "
                  f"(stock {expected}, unrolled {actual})")


def audit(stock_log, unrolled_log, *, stock_fir, unrolled_fir, stock_tohost, unrolled_tohost,
          stock_output=None, unrolled_output=None):
    """Require identical timed MUL streams and report changes in retired instructions."""
    check((stock_output is None) == (unrolled_output is None), "Both FIR output ranges are required")
    stock, stock_streams = scan(stock_log, stock_fir, stock_tohost, stock_output)
    unrolled, unrolled_streams = scan(unrolled_log, unrolled_fir, unrolled_tohost, unrolled_output)
    for section in ("fir", "other", "all"):
        compare_streams(stock_streams[section], unrolled_streams[section], section)
    result = {
        "stock": stock,
        "unrolled": unrolled,
        "all_ordered_timed_mul_operands_and_results_equal": True,
        "all_ordered_timed_fir_mul_operands_and_results_equal": True,
        "mul_stream_digest_format": (
            "Per MUL, three little-endian uint32 values: unsigned-sorted source register values "
            "and their low-32-bit product"
        ),
        "roi_commits_saved": stock["roi_commits"] - unrolled["roi_commits"],
        "fir_roi_commits_saved": stock["fir_roi_commits"] - unrolled["fir_roi_commits"],
    }
    if stock_output is not None:
        check(stock_streams["fir_output"] == unrolled_streams["fir_output"],
              "Ordered timed FIR output stores differ")
        result["all_ordered_timed_fir_output_stores_equal"] = True
        result["fir_output_digest_format"] = "Per result, little-endian uint32 output offset and stored value"
    return result
