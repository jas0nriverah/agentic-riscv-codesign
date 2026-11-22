"""Check the trace's pre-write operands and distinction between fit and result."""

from pathlib import Path
from struct import pack
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from edn_narrow_execution import BASE, CUSTOM, MUL, patch_muls, scan


def trace(tmp_path, form, a, b, product, *, rd=1):
    tohost = BASE + 0x100
    effects = [
        (0x00000093, f" x1 0x{a:08x}"),
        (0x00000113, f" x2 0x{b:08x}"),
        (0xc0202573, " x10 0x00000064"),
        (form | 2 << 20 | 1 << 15 | rd << 7, f" x{rd} 0x{product:08x}" if rd else ""),
        (0xc0202573, " x10 0x00000066"),
        (0x00a2a023, f" mem 0x{tohost:08x} 0x00000001"),
    ]
    path = tmp_path / f"{form:08x}.log"
    path.write_text("".join(f"core   0: 3 0x{BASE + 4 * i:08x} (0x{word:08x}){effect}\n"
                            for i, (word, effect) in enumerate(effects)))
    return path, pack("<6I", *(word for word, _ in effects)), tohost


def test_trace_checks_aliased_destination_before_its_write(tmp_path):
    stock = scan(*trace(tmp_path, MUL, 0xffff8000, 2, 0xffff0000))
    narrow = scan(*trace(tmp_path, CUSTOM, 0xffff8000, 2, 0xffff0000), {BASE + 12})
    for key in ("ordered_pc_privilege_and_effects_sha256", "ordered_mul_operands_and_results_sha256"):
        assert stock[key] == narrow[key]
    assert stock["mul_totals_by_phase"]["roi"] == {
        "executions": 1, "signed16_pairs": 1, "unsigned16_pairs": 0,
        "signed16_products_equal": 1, "unsigned16_products_equal": 0,
    }


def test_trace_keeps_operand_fit_separate_from_matching_product(tmp_path):
    result = scan(*trace(tmp_path, MUL, 0xfffffffd, 0, 0, rd=0))
    counts = result["mul_totals_by_phase"]["roi"]
    assert counts["unsigned16_pairs"] == 0 and counts["unsigned16_products_equal"] == 1
    assert result["tohost_exit_word"] == 1


def test_trace_rejects_incorrect_custom_write(tmp_path):
    with pytest.raises(ValueError, match="MUL commit write differs"):
        scan(*trace(tmp_path, CUSTOM, 0x00008000, 2, 0x00010000), {BASE + 12})


def test_patch_keeps_other_mul_and_non_text_bytes():
    word = MUL | 2 << 20 | 1 << 15 | 1 << 7
    image = b"ELF head" + pack("<2I", word, word) + b"rodata"
    assert patch_muls(image, 8, 8, {BASE + 4: word}) == (
        b"ELF head" + pack("<2I", word, word ^ MUL ^ CUSTOM) + b"rodata"
    )


@pytest.mark.parametrize("pc", [BASE - 4, BASE + 2, BASE + 4])
def test_patch_rejects_certified_pc_outside_aligned_text(pc):
    image = b"ELF head" + pack("<2I", MUL, MUL)
    with pytest.raises(ValueError, match="outside aligned text"):
        patch_muls(image, 8, 4, {pc: MUL})


def test_patch_rejects_certified_encoding_at_wrong_file_offset():
    image = b"ELF head" + pack("<2I", 0x00000013, MUL)
    with pytest.raises(ValueError, match="MUL encoding differs"):
        patch_muls(image, 8, 4, {BASE: MUL})
