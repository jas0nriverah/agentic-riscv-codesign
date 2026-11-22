// Functional model for CRC32's RV32I five-instruction rand_beebs singleton.
#include "extension.h"
#include "decode_macros.h"

namespace {
constexpr insn_bits_t match = (2u << 25) | 0x0b;
constexpr insn_bits_t mask = 0xfe00707f;  // funct7, funct3, opcode

template<bool logged>
reg_t lcg(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  WRITE_RD(sext32((uint32_t(RS1) * 1103515245u + uint32_t(RS2)) << 1));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class crc32_lcg_t : public extension_t {
 public:
  const char* name() const override { return "crc32_lcg"; }

  std::vector<insn_desc_t> get_instructions(const processor_t&) override
  {
    auto desc = insn_desc_t::illegal_instruction;
    desc.match = match;
    desc.mask = mask;
    desc.fast_rv32i = lcg<false>;
    desc.logged_rv32i = lcg<true>;
    return {desc};
  }

  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}

REGISTER_EXTENSION(crc32_lcg, []() { return new crc32_lcg_t; })
