#define XXH_INLINE_ALL
#define XXH_NO_LONG_LONG
#define XXH_NO_STREAM
#include "xxhash.h"
unsigned int isaforge_hash(const void *input, unsigned int length, unsigned int seed) {
    return XXH32(input, length, seed);
}
