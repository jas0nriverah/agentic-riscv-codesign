#include <stddef.h>
extern void *isaforge_memcpy(void *, const void *, size_t);
extern void *isaforge_memmove(void *, const void *, size_t);
extern void *isaforge_memset(void *, int, size_t);
#define LZ4_FREESTANDING 1
#define LZ4_memcpy isaforge_memcpy
#define LZ4_memmove isaforge_memmove
#define LZ4_memset isaforge_memset
#include "lz4.c"
