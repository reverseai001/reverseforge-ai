/* Original fixture. Functions that nothing calls: a stripped program shows their start only in the unwind table. */
#include <stdio.h>
#include <stdlib.h>
struct item { int key; const char *text; };
int lonely_sum(const int *v, int n) { int s = 0; for (int i = 0; i < n; i++) s += v[i] * (i + 1); return s; }
unsigned lonely_mix(unsigned x) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x * 2654435761u; }
int lonely_find(const struct item *t, int n, int key) { for (int i = 0; i < n; i++) if (t[i].key == key) { puts(t[i].text); return i; } return -1; }
char *lonely_copy(const char *s) { size_t n = 0; while (s[n]) n++; char *p = malloc(n + 1); if (!p) return 0; for (size_t i = 0; i <= n; i++) p[i] = s[i] >= 'a' && s[i] <= 'z' ? (char)(s[i] - 32) : s[i]; return p; }
static int add(int a) { return a + 2; }
static int twice(int a) { return a * 2; }
static int (*const table[])(int) = { add, twice };
int main(int argc, char **argv) { (void)argv; int r = 5; for (int i = 0; i < argc + 1; i++) r = table[i & 1](r); printf("result %d\n", r); return 0; }
