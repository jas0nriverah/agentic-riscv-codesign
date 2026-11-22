// Functional models of the original two-slot and rebound singleton AHA firmware.
#include "extension.h"
#include "decode_macros.h"

namespace {
constexpr insn_bits_t base_match = 0x0400000b;
constexpr insn_bits_t mask = 0xfe00707f;

template<bool logged, bool use_or>
reg_t shift_pair(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  uint32_t low_bit = uint32_t(RS1) >> 31;
  uint32_t even = uint32_t(RS2) << 1;
  WRITE_RD(sext32(use_or ? (low_bit | even) : (low_bit + even)));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

template<bool both>
class aha_shift : public extension_t {
 public:
  const char* name() const override { return both ? "aha_pair" : "aha_single"; }
  std::vector<insn_desc_t> get_instructions(const processor_t&) override {
    auto add = insn_desc_t::illegal_instruction;
    add.match = base_match;
    add.mask = mask;
    add.fast_rv32i = shift_pair<false, false>;
    add.logged_rv32i = shift_pair<true, false>;
    if (!both) return {add};
    auto other = add;
    other.match |= 1u << 12;
    other.fast_rv32i = shift_pair<false, true>;
    other.logged_rv32i = shift_pair<true, true>;
    return {add, other};
  }
  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}  // namespace

REGISTER_EXTENSION(aha_single, []() { return new aha_shift<false>; })
REGISTER_EXTENSION(aha_pair, []() { return new aha_shift<true>; })
