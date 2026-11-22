// Spike functional model for low-word signed-16 by signed-16 multiplication.
#include "extension.h"
#include "decode_macros.h"

namespace {
constexpr insn_bits_t match = (2u << 25) | 0x0b;
constexpr insn_bits_t mask = 0xfe00707f;  // funct7, funct3, opcode

int32_t signed_low16(reg_t value)
{
  const auto low = static_cast<int32_t>(value & 0xffff);
  return low >= 0x8000 ? low - 0x10000 : low;
}

template<bool logged>
reg_t multiply_signed_low16(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  WRITE_RD(sext32(signed_low16(RS1) * signed_low16(RS2)));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class edn_narrow_mul_t : public extension_t {
 public:
  const char* name() const override { return "edn_narrow_mul"; }

  std::vector<insn_desc_t> get_instructions(const processor_t&) override
  {
    auto desc = insn_desc_t::illegal_instruction;
    desc.match = match;
    desc.mask = mask;
    desc.fast_rv32i = multiply_signed_low16<false>;
    desc.logged_rv32i = multiply_signed_low16<true>;
    return {desc};
  }

  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}  // namespace

REGISTER_EXTENSION(edn_narrow_mul, []() { return new edn_narrow_mul_t; })
