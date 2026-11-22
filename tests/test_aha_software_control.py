"""Check the optimized AHA source transformation and Spike commit comparison."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))

from aha_software_control import compare_logs, double_assembly
from stock_double import BASE, digest


def test_double_rewrites_only_one_bit_shift_with_the_same_registers():
    source = "\tslli\ta6,a1,1\n    slli    a0, a0, 1 # startup\n\tslli\ta4,a3,31\n# slli a0,a0,1\n"
    expected = "\tadd\ta6,a1,a1\n    add\ta0,a0,a0 # startup\n\tslli\ta4,a3,31\n# slli a0,a0,1\n"
    assert double_assembly(source) == expected


def test_compare_logs_requires_identical_effects_and_verified_retirement(tmp_path):
    before, after = (tmp_path / name for name in ("before.log", "after.log"))
    original = (b"core   0: 3 0x80000000 (0xc0202573) x10 0x00000064\n"
                b"core   0: 3 0x80000004 (0x00151513) x10 0x000000c8\n"
                b"core   0: 3 0x80000008 (0x0400000b)\n"
                b"core   0: 3 0x8000000c (0xc0202573) x10 0x00000067\n"
                b"core   0: 3 0x80000010 (0x00a2a023) mem 0x80000100 0x00000001\n")
    before.write_bytes(original)
    improved = original.replace(b"0x00151513", b"0x00a50533")
    after.write_bytes(improved)
    receipt = {"log_sha256": {"singleton": digest(original)}, "roi_markers": [100, 103],
               "roi_instret": 3, "logged_commits": 5, "roi_custom": {"0x400000b": 1},
               "total_custom_results_checked": 1}
    patches = {BASE + 4: (0x00151513, 0x00a50533)}
    labels = {"tohost": BASE + 0x100}
    result = compare_logs(before, after, patches, labels, receipt)
    assert result["roi_instret"] == 3
    assert result["roi_custom_executions"] == result["roi_replaced_shift_executions"] == 1
    assert result["verified_tohost"] == 1
    after.write_bytes(improved.replace(b"0x000000c8", b"0x000000c9"))
    with pytest.raises(ValueError, match="Incorrect optimized commit"):
        compare_logs(before, after, patches, labels, receipt)
