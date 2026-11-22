// Functional Spike model of QR pilot core 85c5c0cc1dbc's sole instruction.
#include "extension.h"
#include "decode_macros.h"

namespace {
template<bool logged>
reg_t qr_low_shift_bit(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  const uint32_t word = uint32_t(RS1);
  const uint32_t amount = uint32_t(RS2) & 31;
  // Arithmetic and logical right shifts produce the same low bit.
  WRITE_RD((word >> amount) & 1);
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class qr_pilot_bit_t : public extension_t {
 public:
  const char* name() const override { return "qr_pilot_bit"; }
  std::vector<insn_desc_t> get_instructions(const processor_t&) override
  {
    auto desc = insn_desc_t::illegal_instruction;
    desc.match = 0x0400000b;
    desc.mask = 0xfe00707f;
    desc.fast_rv32i = qr_low_shift_bit<false>;
    desc.logged_rv32i = qr_low_shift_bit<true>;
    return {desc};
  }
  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}  // namespace

REGISTER_EXTENSION(qr_pilot_bit, []() { return new qr_pilot_bit_t; })
