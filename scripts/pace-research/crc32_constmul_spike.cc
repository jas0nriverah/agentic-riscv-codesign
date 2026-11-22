// Functional model for the archived CRC32 constant-multiply singleton.
#include "extension.h"
#include "decode_macros.h"

namespace {
constexpr insn_bits_t match = (2u << 25) | 0x0b;
constexpr insn_bits_t mask = 0xfff0707f;  // funct7, funct3, opcode

template<bool logged>
reg_t constmul(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  WRITE_RD(sext32(uint32_t(RS1) * 1103515245u));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class crc32_constmul_t : public extension_t {
 public:
  const char* name() const override { return "crc32_constmul"; }

  std::vector<insn_desc_t> get_instructions(const processor_t&) override
  {
    auto desc = insn_desc_t::illegal_instruction;
    desc.match = match;
    desc.mask = mask;
    desc.fast_rv32i = constmul<false>;
    desc.logged_rv32i = constmul<true>;
    return {desc};
  }

  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}

REGISTER_EXTENSION(crc32_constmul, []() { return new crc32_constmul_t; })
