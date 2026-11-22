#ifdef SERIAL_MODEL
        // PicoRV32 samples the accepted PCPI write at this rising edge.
        const auto &core = *dut.rootp;
        const uint32_t insn = core.core_top__DOT__cpu__DOT__pcpi_insn;
        if (dut.resetn && core.core_top__DOT__cpu__DOT__pcpi_valid &&
            core.core_top__DOT__cpu__DOT__pcpi_int_ready && (insn & 0x7f) == 0x0b) {
            check(entry_cycle && !continuation_cycle && read_word(previous_pc) == insn,
                  "custom completion does not match the invocation instruction");
            check((insn & 0xfe00707f) == 0x0400000b && core.core_top__DOT__cpu__DOT__pcpi_int_wr,
                  "unexpected custom completion encoding");
            const auto low16 = [](uint32_t value) {
                return int32_t((value & 0xffffu) ^ 0x8000u) - 32768;
            };
            const uint32_t lhs = core.core_top__DOT__cpu__DOT__reg_op1;
            const uint32_t rhs = core.core_top__DOT__cpu__DOT__reg_op2;
            check(uint32_t(low16(lhs)) == lhs && uint32_t(low16(rhs)) == rhs,
                  "custom operands fail certified signed bounds");
            const uint32_t expected = uint32_t(low16(lhs) * low16(rhs));
            check(core.core_top__DOT__cpu__DOT__pcpi_int_rd == expected,
                  "custom destination differs from signed low16 product");
            std::cerr << previous_pc << ' ' << lhs << ' ' << rhs << ' ' << expected << '\n';
        }
#endif
