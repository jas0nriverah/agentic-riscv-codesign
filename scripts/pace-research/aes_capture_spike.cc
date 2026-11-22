// Functional RV32 model for the archived Nettle-AES singleton.
#include "extension.h"
#include "decode_macros.h"

namespace {
template<bool logged>
reg_t mask_shift_add(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  uint32_t offset = (uint32_t(RS2) & 255u) << 2;
  WRITE_RD(sext32(uint32_t(RS1) + offset));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class aes_capture : public extension_t {
 public:
  const char* name() const override { return "aes_capture"; }
  std::vector<insn_desc_t> get_instructions(const processor_t&) override {
    auto operation = insn_desc_t::illegal_instruction;
    operation.match = 0x0400000b;
    operation.mask = 0xfe00707f;
    operation.fast_rv32i = mask_shift_add<false>;
    operation.logged_rv32i = mask_shift_add<true>;
    return {operation};
  }
  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}  // namespace

REGISTER_EXTENSION(aes_capture, []() { return new aes_capture; })
