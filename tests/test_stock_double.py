"""Check the exact instruction mask, encoding, and EDN ROI comparison."""

from pathlib import Path
from struct import pack
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from stock_double import BASE, archived_roi, digest, export_verified, linked_layout, replace_shifts, summarize
from tracing import decode


@pytest.mark.parametrize("rd,rs", [(0, 0), (0, 31), (31, 0), (18, 12), (10, 10)])
def test_only_exact_executable_slli_by_one_is_replaced(rd, rs):
    shift = 0x00101013 | rd << 7 | rs << 15
    other_words = (shift ^ (1 << 20), shift ^ (1 << 21), shift ^ (1 << 25), shift ^ (1 << 14))
    executable_words = (shift, *other_words)
    stock = pack("<6I", *executable_words, shift)
    rewritten, sites = replace_shifts(stock, BASE, 4 * len(executable_words))
    assert rewritten[4:] == stock[4:]
    assert sites == [{"pc": hex(BASE), "stock_word": f"0x{shift:08x}",
                      "control_word": f"0x{int.from_bytes(rewritten[:4], 'little'):08x}", "rd": rd, "rs": rs}]
    assert decode(shift) == ("slli", rd, rs, None, 1)
    assert decode(int.from_bytes(rewritten[:4], "little")) == ("add", rd, rs, rs, None)


def roi():
    source = {"program": "edn", "trace_window": {"instret_start": 100, "instret_stop": 104, "trace_instructions": 3}}
    stock = {"error": None, "exit_word": 1, "instret": 4, "window_cycles": 19}
    control = {**stock, "window_cycles": 15}
    pcs = pack("<3I", BASE, BASE + 4, BASE)
    sites = [{"pc": hex(BASE)}]
    return source, stock, pcs, control, pcs, sites, {}


def test_roi_check_counts_observed_rewrites():
    result = summarize(*roi())
    assert result["sites"][0]["roi_hits"] == 2
    assert result["expected_roi_cycles_saved"] == result["measured_roi_cycles_saved"] == 4


def test_roi_check_requires_ordered_pcs_and_modeled_cycles():
    source, stock, stock_pcs, control, control_pcs, sites, provenance = roi()
    with pytest.raises(ValueError, match="Ordered"):
        summarize(source, stock, stock_pcs, control, pack("<3I", BASE, BASE, BASE + 4), sites, provenance)
    with pytest.raises(ValueError, match="Cycle savings"):
        summarize(source, stock, stock_pcs, {**control, "window_cycles": 16}, control_pcs, sites, provenance)


def test_archived_roi_pins_the_commit_log_and_checks_linked_words(tmp_path):
    log = tmp_path / "commits.log"
    payload = (b"core   0: 3 0x80000000 (0xc0202573) x10 0x00000064\n"
               b"core   0: 3 0x80000004 (0x00151513) x10 0x000000c8\n"
               b"core   0: 3 0x80000008 (0xc0202573) x10 0x00000066\n")
    log.write_bytes(payload)
    source = {"stock_trace_sha256": digest(payload), "trace_window": {"instret_start": 100, "instret_stop": 102}}
    assert archived_roi(log, source, {BASE + 4: 0x00151513}) == pack("<I", BASE + 4)
    with pytest.raises(ValueError, match="linked text"):
        archived_roi(log, source, {BASE + 4: 0x00A50533})
    with pytest.raises(ValueError, match="Untrusted"):
        archived_roi(log, {**source, "stock_trace_sha256": "invalid"}, {BASE + 4: 0x00151513})


def test_linked_layout_requires_one_executable_section(monkeypatch):
    output = """
  Class:                             ELF32
  Data:                              2's complement, little endian
  Type:                              EXEC (Executable file)
  Machine:                           RISC-V
  Entry point address:               0x80000000
  Flags:                             0x0
  [ 1] .text             PROGBITS        80000000 001000 000b80 00  AX  0   0  4
  [ 2] .rodata           PROGBITS        80000b80 001b80 0003ec 00   A  0   0  8
    45: 80000fcc     4 OBJECT  GLOBAL DEFAULT    4 instret_start
    50: 80000fc8     4 OBJECT  GLOBAL DEFAULT    4 instret_stop
    65: 80000f80     0 NOTYPE  GLOBAL DEFAULT    3 tohost
"""
    monkeypatch.setattr("subprocess.check_output", lambda *args, **kwargs: output)
    text, symbols = linked_layout(Path("pinned.elf"), "readelf")
    assert text == {"base": "0x80000000", "size": 0xB80, "elf_file_offset": 0x1000}
    assert symbols == {"tohost": 0x80000F80, "instret_start": 0x80000FCC, "instret_stop": 0x80000FC8}
    output = output.replace("00   A ", "00  AX ")
    with pytest.raises(ValueError, match="one executable section"):
        linked_layout(Path("pinned.elf"), "readelf")


def test_failed_second_export_preserves_existing_files_and_allows_retry(tmp_path):
    first, second = tmp_path / "control.elf", tmp_path / "control.bin"
    second.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        export_verified([(first, b"new elf"), (second, b"new flat")])
    assert not first.exists() and second.read_bytes() == b"original"
    export_verified([(first, b"new elf"), (None, b"")])
    assert first.read_bytes() == b"new elf"
