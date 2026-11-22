// Host RAM and HTIF interface for the existing stock PicoRV32 simulation model.
#include "Vcore_top.h"
#include "Vcore_top___024root.h"
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <vector>

constexpr uint32_t base = 0x80000000, size = 16u << 20, text_end = 0x80000bb0;
constexpr uint32_t call_pc = 0x80000308, entry_pc = 0x80000a88;
constexpr uint32_t return_pc = 0x80000a84, continuation_pc = 0x8000030c;
constexpr uint32_t tohost = 0x80000c00, fromhost = 0x80000c40, exit_pc = 0x80000050;
constexpr uint64_t max_cycles = 2000000;

static void check(bool valid, const char *error) {
    if (!valid) throw std::runtime_error(error);
}

int main(int argc, char **argv) try {
    check(argc == 4, "expected flat firmware, word trace and HTIF output paths");
    std::ifstream file(argv[1], std::ios::binary);
    std::vector<uint8_t> image((std::istreambuf_iterator<char>(file)), {});
    check(file.good() && image.size() <= size, "cannot load flat firmware");
    std::vector<uint8_t> ram(size, 0);
    std::copy(image.begin(), image.end(), ram.begin());
    std::ofstream trace(argv[2], std::ios::binary), output(argv[3], std::ios::binary);
    check(trace.good() && output.good(), "cannot open output files");
    auto read_word = [&](uint32_t addr) {
        check(addr >= base && addr - base <= size - 4 && !(addr & 3), "invalid word read");
        uint32_t value = 0;
        for (unsigned byte = 0; byte < 4; ++byte)
            value |= uint32_t(ram[addr - base + byte]) << (8 * byte);
        return value;
    };
    auto write_word = [&](uint32_t addr, uint32_t value) {
        for (unsigned byte = 0; byte < 4; ++byte)
            ram[addr - base + byte] = value >> (8 * byte);
    };
    auto emit = [&](uint32_t value) {
        for (unsigned byte = 0; byte < 4; ++byte)
            trace.put(char(value >> (8 * byte)));
    };

    Vcore_top dut;
    uint64_t call_cycle = 0, entry_cycle = 0, return_cycle = 0, continuation_cycle = 0;
    uint32_t previous_pc = 0, count = 0;
    unsigned messages = 0;
    for (uint64_t cycle = 0; cycle < max_cycles; ++cycle) {
        dut.clk = 0;
        dut.resetn = cycle >= 8;
        dut.mem_ready = 1;
        dut.mem_rdata = 0;
        dut.eval();
        const uint32_t addr = dut.mem_addr & ~3u;
        const bool in_ram = addr >= base && addr - base <= size - 4;
        if (in_ram) dut.mem_rdata = read_word(addr);
        dut.eval();
        bool exit = false;
        if (dut.resetn && dut.mem_valid && dut.mem_ready) {
            check(in_ram, "processor transfer outside RAM");
            if (dut.mem_wstrb) {
                check(addr >= text_end, "processor store in protected text");
                for (unsigned byte = 0; byte < 4; ++byte)
                    if (dut.mem_wstrb & (1 << byte))
                        ram[addr - base + byte] = dut.mem_wdata >> (8 * byte);
                if (addr == tohost && (read_word(tohost) & 1)) {
                    check(read_word(tohost) == 1 && messages == 1 && previous_pc == exit_pc,
                          "unexpected HTIF exit");
                    exit = true;
                }
                if (addr == tohost + 4) {
                    const uint32_t request = read_word(tohost);
                    check(read_word(tohost + 4) == 0 && !(request & 63) && !messages
                          && continuation_cycle && request >= text_end && request - base <= size - 64,
                          "invalid HTIF request pointer");
                    check(read_word(request) == 64 && read_word(request + 4) == 0
                          && read_word(request + 8) == 1 && read_word(request + 12) == 0
                          && read_word(request + 20) == 0 && read_word(request + 28) == 0,
                          "unexpected HTIF request");
                    const uint32_t address = read_word(request + 16);
                    const uint32_t length = read_word(request + 24);
                    check(length <= 1024 && address >= text_end && address - base <= size - length,
                          "invalid HTIF output span");
                    output.write(reinterpret_cast<const char *>(ram.data() + address - base), length);
                    check(output.good(), "cannot write HTIF output");
                    write_word(request, length);
                    write_word(tohost, 0);
                    write_word(fromhost, 1);
                    ++messages;
                }
            }
        }

        const auto before = dut.rootp->core_top__DOT__cpu__DOT__count_instr;
        dut.clk = 1;
        dut.eval();
        check(!dut.resetn || !dut.trap, "processor trap");
        const auto after = dut.rootp->core_top__DOT__cpu__DOT__count_instr;
        if (dut.resetn && after != before) {
            check(after == before + 1, "non-unit stock instruction counter increment");
            const uint32_t pc = dut.rootp->core_top__DOT__cpu__DOT__reg_pc;
            if (pc == call_pc) {
                check(!call_cycle, "duplicate wrapper call");
                call_cycle = cycle;
            }
            if (pc == entry_pc) {
                check(!entry_cycle && previous_pc == call_pc, "unexpected invocation entry");
                entry_cycle = cycle;
            }
            if (pc == continuation_pc) {
                check(!continuation_cycle && entry_cycle && previous_pc == return_pc,
                      "unexpected invocation return");
                continuation_cycle = cycle;
            }
            if (entry_cycle && !continuation_cycle) {
                check(pc >= base && pc < text_end, "invocation left executable text");
                emit(pc);
                emit(read_word(pc));
                ++count;
                if (pc == return_pc) return_cycle = cycle;
            }
            previous_pc = pc;
        }
        if (exit) {
            check(continuation_cycle && return_cycle && trace.good(), "incomplete observation");
            std::cout << "{\"reset_cycles\":8,\"wrapper_call_launch_cycle\":" << call_cycle
                      << ",\"entry_launch_cycle\":" << entry_cycle
                      << ",\"return_launch_cycle\":" << return_cycle
                      << ",\"continuation_launch_cycle\":" << continuation_cycle
                      << ",\"exit_store_cycle\":" << cycle
                      << ",\"window_cycles\":" << continuation_cycle - entry_cycle
                      << ",\"retired_instructions\":" << count
                      << ",\"htif_messages\":" << messages << ",\"exit_word\":1}\n";
            return 0;
        }
    }
    throw std::runtime_error("cycle limit exceeded");
} catch (const std::exception &error) {
    std::cerr << error.what() << '\n';
    return 1;
}
