"""Read the bounded static RV32 firmware ELF and its objcopy-style flat image."""

from __future__ import annotations

from dataclasses import dataclass
import struct

from hw.engine.stock_rv32 import require


@dataclass(frozen=True)
class StockELF:
    entry: int
    text_base: int
    text_offset: int
    flat_base: int
    text: bytes
    flat: bytes
    entries: frozenset[int]
    function_and_trap_entries: frozenset[int]
    functions: tuple[tuple[int, int], ...]
    memset: tuple[int, int] | None


def read_elf(elf):
    """Read a fully linked ELF32 with one read-only, aligned executable section."""
    def contents(offset, size):
        require(offset + size <= len(elf), "ELF range exceeds file size")
        return elf[offset:offset + size]

    def string(table, offset):
        return table[offset:table.index(0, offset)]

    def disjoint(ranges, diagnostic):
        ordered = sorted((start, start + size) for start, size in ranges if size)
        require(all(end <= start for (_, end), (start, _) in zip(ordered, ordered[1:])), diagnostic)

    require(elf[:7] == b"\x7fELF\x01\x01\x01" and len(elf) >= 52, "Expected a little-endian ELF32 executable")
    kind, machine, version, entry, phoff, shoff, flags, ehsize, phsize, phnum, shsize, shnum, names = (
        struct.unpack_from("<HHIIIIIHHHHHH", elf, 16)
    )
    require((kind, machine, version, ehsize, phsize, shsize) == (2, 243, 1, 52, 32, 40)
            and flags == 0, "Expected a linked RV32 executable using the uncompressed soft-float ABI")
    sections = list(struct.iter_unpack("<10I", contents(shoff, shsize * shnum)))
    segments = list(struct.iter_unpack("<8I", contents(phoff, phsize * phnum)))
    require(all(segment[0] not in (2, 3) for segment in segments),
            "Dynamic and interpreted executables are unsupported")
    loads = [segment for segment in segments if segment[0] == 1]
    require(all(virtual == physical and offset + file_size <= len(elf)
                and file_size <= mem_size and virtual + mem_size <= 2**32
                for _, offset, virtual, physical, file_size, mem_size, _, _ in loads),
            "Invalid or relocated ELF load segment")
    disjoint(((segment[2], segment[5]) for segment in loads), "Overlapping ELF load addresses")
    disjoint(((segment[1], segment[4]) for segment in loads), "Overlapping ELF load file ranges")
    file_sections = [(section[4], section[5]) for section in sections if section[1] not in (0, 8)]
    disjoint([(0, ehsize), (phoff, phsize * phnum), (shoff, shsize * shnum), *file_sections],
             "Overlapping ELF file sections or headers")

    def section_data(section):
        return contents(section[4], section[5])

    executable, = (i for i, section in enumerate(sections) if section[2] & 4)
    text = sections[executable]
    require(string(section_data(sections[names]), text[0]) == b".text"
            and text[1:3] == (1, 6), "Expected one read-only executable .text section")
    base, text_offset, size = text[3:6]
    require(base % 4 == size % 4 == entry % 4 == 0 and base <= entry < base + size,
            "Unaligned text or ELF entry outside executable text")

    initialized = []
    for section in sections:
        _, section_type, attributes, address, offset, size, *_ = section
        if not attributes & 2 or not size:
            continue
        if section_type == 8:  # SHT_NOBITS (e.g. .bss), omitted by objcopy -O binary.
            require(any(load[2] <= address and address + size <= load[2] + load[5]
                        and load[2] + load[4] <= address for load in loads),
                    "Invalid uninitialized ELF section mapping")
            continue
        # Initialized code/data and linker initialization arrays occupy bytes in the flat image.
        require(section_type in (1, 14, 15, 16) and any(
            load[2] <= address and address + size <= load[2] + load[4]
            and offset - load[1] == address - load[2] and (not attributes & 4 or load[6] & 1)
            for load in loads), "Unsupported initialized ELF section mapping")
        initialized.append((address, section_data(section)))
    initialized.sort()
    require(all(a + len(data) <= b for (a, data), (b, _) in zip(initialized, initialized[1:])),
            "Overlapping initialized ELF sections")
    flat_base = initialized[0][0]
    last_address, last_data = initialized[-1]
    flat_size = last_address + len(last_data) - flat_base
    require(flat_size <= 64 * 1024 * 1024, "Initialized ELF image exceeds the supported flat span")
    flat = bytearray(flat_size)
    for address, data in initialized:
        offset = address - flat_base
        flat[offset:offset + len(data)] = data

    entries = {entry}
    function_and_trap_entries = {entry}
    functions = set()
    memset = None
    symtab, = (section for section in sections if section[1] == 2)
    require(symtab[9] == 16, "Unexpected ELF symbol table entry size")
    strings = section_data(sections[symtab[6]])
    for index, address, length, info, _, section in struct.iter_unpack("<IIIBBH", section_data(symtab)):
        if section != executable:
            continue
        name = string(strings, index)
        # GNU mapping symbols describe ISA mode changes and are not code entries.
        if info & 15 == 3 or (info == 0 and name.startswith((b"$x", b"$d"))):
            require(not name.startswith(b"$d"), "Embedded data in executable text is unsupported")
            continue
        require(address % 4 == 0 and base <= address <= base + text[5], "Invalid executable symbol")
        if address < base + text[5]:
            entries.add(address)
            if info & 15 == 2 or name == b"crashed":
                function_and_trap_entries.add(address)
        if info & 15 == 2 and length:
            require(length % 4 == 0 and address + length <= base + text[5], "Invalid function bounds")
            functions.add((address, address + length))
            if name == b"memset":
                require(memset is None, "Ambiguous runtime-library dispatch")
                memset = (address, length)
    return StockELF(entry, base, text_offset, flat_base, section_data(text), bytes(flat),
                    frozenset(entries), frozenset(function_and_trap_entries), tuple(sorted(functions)), memset)
