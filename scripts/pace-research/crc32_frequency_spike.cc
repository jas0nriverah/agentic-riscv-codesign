// Functional model for the CRC32 scaled byte offset singleton.
#include "extension.h"
#include "decode_macros.h"

namespace {
constexpr insn_bits_t match = (2u << 25) | 0x0b;
constexpr insn_bits_t mask = 0xfe00707f;

template<bool logged>
reg_t byteoffset(processor_t* p, insn_t insn, reg_t pc)
{
#define DECODE_MACRO_USAGE_LOGGED logged
  WRITE_RD(sext32(uint32_t(RS1) + ((uint32_t(RS2) & 255u) << 2)));
#undef DECODE_MACRO_USAGE_LOGGED
  return sext32(pc + 4);
}

class crc32_frequency_t : public extension_t {
 public:
  const char* name() const override { return "crc32_frequency"; }

  std::vector<insn_desc_t> get_instructions(const processor_t&) override
  {
    auto desc = insn_desc_t::illegal_instruction;
    desc.match = match;
    desc.mask = mask;
    desc.fast_rv32i = byteoffset<false>;
    desc.logged_rv32i = byteoffset<true>;
    return {desc};
  }

  std::vector<disasm_insn_t*> get_disasms(const processor_t*) override { return {}; }
};
}

REGISTER_EXTENSION(crc32_frequency, []() { return new crc32_frequency_t; })
