/* A second program with its own code, which carries LZ4. bench-library.py uses it only to check the rule, which was chosen without it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lz4.h"
#include "lz4hc.h"
#include "lz4frame.h"
struct block { char text[64]; int kind; struct block *left, *right; };
__attribute__((noinline)) static struct block *grow(int kind) { struct block *b = calloc(1, sizeof *b); if (!b) exit(3); b->kind = kind; snprintf(b->text, sizeof b->text, "block %d of a kind that comes again and again", kind); if (kind > 1) { b->left = grow(kind / 2); b->right = grow(kind / 3); } return b; }
__attribute__((noinline)) static size_t lay(const struct block *b, char *out, size_t room) { size_t n; if (!b) return 0; n = strlen(b->text); if (n >= room) return 0; memcpy(out, b->text, n); n += lay(b->left, out + n, room - n); return n + lay(b->right, out + n, room - n); }
__attribute__((noinline)) static int same(const char *a, const char *b, size_t n) { for (size_t i = 0; i < n; i++) if (a[i] != b[i]) return 0; return 1; }
int main(void) {
  static char plain[8192], small[16384], back[8192]; size_t n = lay(grow(12), plain, sizeof plain), f; int a, b;
  a = LZ4_compress_default(plain, small, (int)n, sizeof small); if (LZ4_decompress_safe(small, back, a, sizeof back) != (int)n || !same(plain, back, n)) return 1;
  b = LZ4_compress_HC(plain, small, (int)n, sizeof small, 9); if (LZ4_decompress_safe(small, back, b, sizeof back) != (int)n || !same(plain, back, n)) return 2;
  f = LZ4F_compressFrame(small, sizeof small, plain, n, NULL); printf("%lu %d %d %d\n", (unsigned long)n, a > 0, b > 0, !LZ4F_isError(f)); return 0;
}
