/* Original fixture: calls through a table of known functions, a table of bytes that starts with zero, a structure behind a pointer type,
   and one function that differs when NEXT is defined. Used by scripts/verify-ghidra.sh. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct item { struct item *next; char *text; int kind; } item, *itemp;
typedef struct { void *(*make)(size_t); void (*drop)(void *); void *(*grow)(void *, size_t); } hooks;
static hooks table = {malloc, free, realloc};
static const unsigned char steps[16] = {0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 121, 98};
__attribute__((noinline)) void hooks_set(void *(*make)(size_t)) { table.make = make ? make : malloc; }
__attribute__((noinline)) itemp item_new(const char *text, int kind) {
  itemp p = table.make(sizeof *p);
  if (!p) return 0;
  memset(p, 0, sizeof *p); p->text = table.make(strlen(text) + 1);
  if (!p->text) { table.drop(p); return 0; }
  strcpy(p->text, text); p->kind = kind; return p;
}
__attribute__((noinline)) void item_free(itemp p) {
  while (p) { itemp next = p->next; if (p->text) { table.drop(p->text); p->text = 0; } table.drop(p); p = next; }
}
__attribute__((noinline)) int item_grow(itemp p, size_t n) { char *t = p->text ? table.grow(p->text, n) : 0; if (!t) return 0; p->text = t; return 1; }
__attribute__((noinline)) unsigned step_of(unsigned i) { return steps[i & 15]; }
__attribute__((noinline)) unsigned weigh(const itemp p, unsigned start) {
  unsigned sum = start;
  for (itemp q = p; q; q = q->next) for (const char *c = q->text; *c; c++) sum = sum * 31 + steps[(unsigned char)*c & 15] + (unsigned)q->kind;
#ifdef NEXT
  sum ^= sum >> 7;
#endif
  return sum;
}
int main(int argc, char **argv) {
  itemp a = item_new(argc > 1 ? argv[1] : "one", argc), b = item_new("two", 7);
  hooks_set(0); if (!a || !b || !item_grow(a, 64)) return 1;
  a->next = b; printf("%u %u\n", weigh(a, 5), step_of((unsigned)argc)); item_free(a); return 0;
}
