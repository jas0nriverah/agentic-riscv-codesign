// Functional model for Cubic's RV32I add-with-low-16-bit singleton.
#include "extension.h"
#include "decode_macros.h"

namespace {
constexpr insn_bits_t match = (2u << 25) | 0x0b;
constexpr insn_bits_t mask = 0xfe00707f;  // funct7, funct3, opcode

template<bool logged>
reg_t add_low16(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  WRITE_RD(sext32(RS1 + (RS2 & 0xffff)));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class cubic_add_low16_t : public extension_t {
 public:
  const char* name() const override { return "cubic_add_low16"; }

  std::vector<insn_desc_t> get_instructions(const processor_t&) override
  {
    auto desc = insn_desc_t::illegal_instruction;
    desc.match = match;
    desc.mask = mask;
    desc.fast_rv32i = add_low16<false>;
    desc.logged_rv32i = add_low16<true>;
    return {desc};
  }

  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}

REGISTER_EXTENSION(cubic_add_low16, []() { return new cubic_add_low16_t; })
