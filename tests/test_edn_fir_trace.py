"""Check the layout-independent comparison of timed FIR MULs."""

from hashlib import sha256
from pathlib import Path
from struct import pack
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from edn_fir_trace import MUL, audit


def write_trace(path, base, *, pairs=((-3, 2), (4, -5)), swap=False, padding=0,
                corrupt_product=False, corrupt_marker=False, exit_word=1, other_pair=(6, 7)):
    tohost = base + 0x200
    fir = (base + 0x100, base + 0x140)
    records = []

    def emit(pc, word, effects=""):
        records.append(f"core   0: 3 0x{pc:08x} (0x{word:08x}){effects}\n")

    def multiply(pc, pair):
        a, b = pair
        rs1, rs2 = (12, 13) if swap else (1, 2)
        emit(pc, 0x13 | rs1 << 7, f" x{rs1} 0x{a & 0xffffffff:08x}")
        emit(pc + 4, 0x13 | rs2 << 7, f" x{rs2} 0x{b & 0xffffffff:08x}")
        source1, source2 = (rs2, rs1) if swap else (rs1, rs2)
        product = (a * b + corrupt_product) & 0xffffffff
        emit(pc + 8, MUL | source2 << 20 | source1 << 15 | rs1 << 7,
             f" x{rs1} 0x{product:08x}")

    emit(base, 0xc0202573, " x10 0x00000064")
    multiply(base + 4, other_pair)
    for index, pair in enumerate(pairs):
        multiply(fir[0] + 12 * index, pair)
    for index in range(padding):
        emit(fir[0] + 32 + 4 * index, 0x13)
    marker = 100 + len(records) + corrupt_marker
    emit(base + 16, 0xc0202573, f" x10 0x{marker:08x}")
    emit(base + 20, 0x00a2a023, f" mem 0x{tohost:08x} 0x{exit_word:08x}")
    path.write_text("".join(records))
    return fir, tohost


def compare(tmp_path, **options):
    stock = tmp_path / "stock.log"
    unrolled = tmp_path / "unrolled.log"
    stock_fir, stock_tohost = write_trace(stock, 0x80000000, padding=2)
    unrolled_fir, unrolled_tohost = write_trace(unrolled, 0x80001000, swap=True, **options)
    return audit(stock, unrolled, stock_fir=stock_fir, stock_tohost=stock_tohost,
                 unrolled_fir=unrolled_fir, unrolled_tohost=unrolled_tohost)


def test_matches_signed_operands_with_relocated_pcs_and_swapped_registers(tmp_path):
    result = compare(tmp_path)
    assert result["all_ordered_timed_mul_operands_and_results_equal"]
    assert result["roi_commits_saved"] == result["fir_roi_commits_saved"] == 2
    assert result["unrolled"]["roi_commits"] == 9
    assert result["unrolled"]["timed_fir_signed16_pairs"] == 2
    assert result["unrolled"]["timed_mul_streams"]["all"]["executions"] == 3
    pcs = (4, 8, 12, 0x100, 0x104, 0x108, 0x10c, 0x110, 0x114)
    assert result["unrolled"]["ordered_roi_pcs_sha256"] == sha256(
        pack("<9I", *(0x80001000 + offset for offset in pcs))
    ).hexdigest()


@pytest.mark.parametrize("options, error", [
    ({"pairs": ((4, -5), (-3, 2))}, "Timed fir MUL operands or product differ"),
    ({"pairs": ((-2, 3), (4, -5))}, "Timed fir MUL operands or product differ"),
    ({"pairs": ((-3, 2),)}, "Timed fir MUL count differs"),
    ({"other_pair": (2, 21)}, "Timed other MUL operands or product differ"),
    ({"corrupt_product": True}, "MUL commit write differs"),
    ({"corrupt_marker": True}, "complete ROI"),
    ({"exit_word": 3}, "successful benchmark exit"),
])
def test_rejects_divergent_audits(tmp_path, options, error):
    with pytest.raises(ValueError, match=error):
        compare(tmp_path, **options)


def write_output_trace(path, base, *, fault=None):
    fir = (base + 0x100, base + 0x140)
    tohost = base + 0x200
    output = (base + 0x300, base + 0x620)
    records = []

    def emit(pc, word, effects=""):
        records.append(f"core   0: 3 0x{pc:08x} (0x{word:08x}){effects}\n")

    emit(base, 0xc0202573, " x10 0x00000064")
    emit(base + 4, 0x93, " x1 0x00008000")
    emit(base + 8, 0x113, " x2 0xfffffffd")
    for row in range(49 if fault == "incomplete" else 50):
        for _ in range(50):
            word = MUL | 2 << 20 | 1 << 15 | 3 << 7
            emit(fir[0], word, " x3 0xfffe8000")
        # A stack spill is intentionally kept within the FIR PC range.
        emit(fir[0] + 4, 0x00312023, f" mem 0x{base + 0x700:08x} 0xfffe8000")
        if row == 0 and fault == "missing":
            continue
        address = output[0] + 4 * (row + (row == 0 and fault == "reordered"))
        value = (-150 + (row == 0 and fault == "wrong_value")) & 0xffffffff
        emit(fir[0] + 8, 0x0032a023, f" mem 0x{address:08x} 0x{value:08x}")
        if row == 0 and fault == "duplicate":
            emit(fir[0] + 8, 0x0032a023, f" mem 0x{address:08x} 0x{value:08x}")
    emit(base + 12, 0xc0202573, f" x10 0x{100 + len(records):08x}")
    emit(base + 16, 0x00a2a023, f" mem 0x{tohost:08x} 0x00000001")
    path.write_text("".join(records))
    return fir, tohost, output


def compare_output(tmp_path, fault=None):
    stock = tmp_path / "stock.log"
    unrolled = tmp_path / "unrolled.log"
    stock_fir, stock_tohost, stock_output = write_output_trace(stock, 0x80000000)
    unrolled_fir, unrolled_tohost, unrolled_output = write_output_trace(unrolled, 0x80001000, fault=fault)
    return audit(stock, unrolled, stock_fir=stock_fir, stock_tohost=stock_tohost, stock_output=stock_output,
                 unrolled_fir=unrolled_fir, unrolled_tohost=unrolled_tohost, unrolled_output=unrolled_output)


def test_matches_exact_output_stores_and_independently_checks_signed_shift(tmp_path):
    result = compare_output(tmp_path)
    assert result["all_ordered_timed_fir_output_stores_equal"]
    digest = sha256(b"".join(pack("<II", offset, 0xffffff6a) for offset in range(0, 200, 4))).hexdigest()
    assert result["unrolled"]["timed_fir_output_stores"] == {"count": 50, "invocations": 1, "sha256": digest}


@pytest.mark.parametrize("fault, error", [
    ("wrong_value", "FIR output differs"),
    ("missing", "Missing FIR output store"),
    ("duplicate", "Unexpected FIR output store"),
    ("reordered", "Out-of-order FIR output store"),
    ("incomplete", "Incomplete timed FIR output"),
])
def test_rejects_bad_fir_output_stores(tmp_path, fault, error):
    with pytest.raises(ValueError, match=error):
        compare_output(tmp_path, fault)
