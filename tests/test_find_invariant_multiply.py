"""Exercise ordered-trace counts only after a whole-image static proof."""

from hashlib import sha256
from struct import pack

import pytest

from hw.engine.find_invariant_multiply import SCHEMA, analyze, patch_image
from hw.engine.stock_rv32 import RET


BASE = 0x80000000
LEAF = BASE + 16
MUL = LEAF + 8
BODY = (0x123458B7, 0xFF188893, 0x031787B3, 0x00B78793, 0xFE061CE3, 0x00078513, RET)


def elf_image(*, startup=None, body=BODY, entry=BASE, interior_symbol=False):
    """Build a portable static ELF fixture with an entry and a single named leaf."""
    text_offset = 0x100
    if startup is None:
        startup = (0x010000EF, 0x0000006F, 0x0000006F, 0x0000006F)
    text = pack(f"<{len(startup) + len(body)}I", *startup, *body)
    strings = b"\0leaf\0alternate\0"
    sections = b"\0.text\0.symtab\0.strtab\0.shstrtab\0"
    symbols = bytes(16) + pack("<IIIBBH", 1, LEAF, len(body) * 4, 0x12, 0, 1)
    if interior_symbol:
        symbols += pack("<IIIBBH", 6, MUL, 0, 0x10, 0, 1)
    sym_offset = text_offset + len(text)
    str_offset = sym_offset + len(symbols)
    names_offset = str_offset + len(strings)
    section_offset = names_offset + len(sections)
    ident = b"\x7fELF\x01\x01\x01" + bytes(9)
    header = ident + pack("<HHIIIIIHHHHHH", 2, 243, 1, entry, 52, section_offset, 0, 52, 32, 1, 40, 5, 4)
    load = pack("<8I", 1, text_offset, BASE, BASE, len(text), len(text), 5, 4)
    section_headers = (
        (1, 1, 6, BASE, text_offset, len(text), 0, 0, 4, 0),
        (7, 2, 0, 0, sym_offset, len(symbols), 3, 1, 4, 16),
        (15, 3, 0, 0, str_offset, len(strings), 0, 0, 1, 0),
        (23, 3, 0, 0, names_offset, len(sections), 0, 0, 1, 0),
    )
    return (header + load + bytes(text_offset - len(header) - len(load)) +
            text + symbols + strings + sections + bytes(40) +
            b"".join(pack("<10I", *section) for section in section_headers))


def roi(*pcs):
    return pack(f"<{len(pcs)}I", *pcs)


def test_proved_ordered_loop_and_byte_exact_patch():
    elf = elf_image()
    pcs = roi(BASE, LEAF, LEAF + 4, MUL, MUL + 4, MUL + 8, MUL, MUL + 4, MUL + 8, MUL + 12, MUL + 16, BASE + 4)
    stock, receipt = analyze(elf, pcs, "example")
    assert receipt["schema"] == SCHEMA and receipt["program"] == "example"
    assert receipt["stock_elf_sha256"] == sha256(elf).hexdigest()
    assert receipt["timed_pcs_sha256"] == sha256(pcs).hexdigest()
    site, = receipt["sites"]
    assert site["runs"] == 2 and site["pc"] == MUL and site["stock_word"] == BODY[2]
    assert site["custom_rd"] == site["variable_reg"] == 15
    assert site["formula"] == "mul(in0,addi(lui(305418240),-15))"
    patched = patch_image(elf, stock.text_offset - stock.text_base, [site], site["formula"])
    offset = stock.text_offset + MUL - BASE
    assert patched == elf[:offset] + pack("<I", 0x0407878B) + elf[offset + 4:]
    patched_flat = patch_image(stock.flat, -stock.flat_base, [site], site["formula"])
    assert receipt["patched_flat_sha256_by_formula"] == {site["formula"]: sha256(patched_flat).hexdigest()}
    with pytest.raises(ValueError, match="Stock instruction differs"):
        patch_image(patched, stock.text_offset - stock.text_base, [site], site["formula"])


@pytest.mark.parametrize("elf", (
    elf_image(entry=MUL),
    elf_image(interior_symbol=True),
    elf_image(startup=(0x018000EF, 0x0000006F, 0x0000006F, 0x0000006F)),
    # A valid mtvec initialization selects the loop interior.
    elf_image(startup=(0x00000297, 0x01828293, 0x30529073, 0x0040006F)),
    # Unsupported JALR and an explicit attempt to manufacture a return address.
    elf_image(startup=(0x00058067, 0x0000006F, 0x0000006F, 0x0000006F)),
    elf_image(startup=(0x01800093, RET, 0x0000006F, 0x0000006F)),
    # Modify the supposedly constant register in the loop.
    elf_image(body=BODY[:3] + (0x00188893,) + BODY[4:]),
    # A multiply-high instruction does not implement low-word modular multiplication.
    elf_image(body=BODY[:2] + (BODY[2] | 0x1000,) + BODY[3:]),
))
def test_plausible_timing_cannot_supply_missing_proof(elf):
    _, receipt = analyze(elf, roi(MUL), "example")
    assert receipt["sites"] == []
    assert receipt["patched_flat_sha256_by_formula"] == {}


def test_stock_binding_and_order_mismatch_decline():
    elf = elf_image()
    with pytest.raises(ValueError, match="Stock flat image differs"):
        analyze(elf, roi(MUL), "example", bytes(44))
    with pytest.raises(ValueError, match="Timed PC edge"):
        analyze(elf, roi(MUL, MUL), "example")
    with pytest.raises(ValueError, match="outside stock text"):
        analyze(elf, roi(MUL + 1), "example")


def test_rejects_a_load_alias_of_the_instruction_bytes():
    elf = bytearray(elf_image())
    # A second segment maps the same file bytes at an unrelated virtual address.
    elf[44:46] = pack("<H", 2)
    elf[84:116] = pack("<8I", 1, 0x100, BASE + 0x1000, BASE + 0x1000, 44, 44, 4, 4)
    with pytest.raises(ValueError, match="Overlapping ELF load file ranges"):
        analyze(bytes(elf), roi(MUL), "example")


def test_rejects_a_section_alias_of_the_instruction_bytes():
    elf = bytearray(elf_image())
    section_table = int.from_bytes(elf[32:36], "little")
    string_section_file_offset = section_table + 3 * 40 + 16
    elf[string_section_file_offset:string_section_file_offset + 4] = pack("<I", 0x100)
    with pytest.raises(ValueError, match="Overlapping ELF file sections"):
        analyze(bytes(elf), roi(MUL), "example")
