/* A program with its own code that carries two libraries, cJSON and zlib. bench-library.py looks for them in it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "zlib.h"
struct item { struct item *next; char name[24]; int count; double weight; };
static struct item *first; static unsigned seen;
__attribute__((noinline)) static struct item *find(const char *name) { for (struct item *i = first; i; i = i->next) if (!strcmp(i->name, name)) return i; return NULL; }
__attribute__((noinline)) static struct item *put(const char *name, int count, double weight) {
  struct item *i = find(name); if (!i) { i = calloc(1, sizeof *i); if (!i) exit(3); snprintf(i->name, sizeof i->name, "%s", name); i->next = first; first = i; } i->count += count; i->weight = weight; seen++; return i;
}
__attribute__((noinline)) static unsigned mix(const unsigned char *p, size_t n) { unsigned h = 2166136261u; while (n--) { h ^= *p++; h *= 16777619u; h ^= h >> 13; } return h; }
__attribute__((noinline)) static cJSON *as_json(void) {
  cJSON *a = cJSON_CreateArray(); for (struct item *i = first; i; i = i->next) { cJSON *o = cJSON_CreateObject(); cJSON_AddStringToObject(o, "name", i->name); cJSON_AddNumberToObject(o, "count", i->count); cJSON_AddNumberToObject(o, "weight", i->weight); cJSON_AddItemToArray(a, o); } return a;
}
__attribute__((noinline)) static int squeeze(const char *text, unsigned char *out, uLongf *size) { return compress2(out, size, (const Bytef *)text, strlen(text) + 1, 6); }
__attribute__((noinline)) static double total(const cJSON *a) { double t = 0; const cJSON *o; cJSON_ArrayForEach(o, a) { const cJSON *c = cJSON_GetObjectItem(o, "count"), *w = cJSON_GetObjectItem(o, "weight"); if (cJSON_IsNumber(c) && cJSON_IsNumber(w)) t += c->valuedouble * w->valuedouble; } return t; }
int main(int argc, char **argv) {
  put("iron", 3, 7.5); put("wood", 12, 1.25); put("iron", 2, 7.5); for (int i = 1; i < argc; i++) put(argv[i], i, i * 0.5);
  char *text = cJSON_Print(as_json()); unsigned char small[4096], back[4096]; uLongf n = sizeof small, m = sizeof back;
  if (squeeze(text, small, &n) != Z_OK || uncompress(back, &m, small, n) != Z_OK || strcmp((char *)back, text)) return 1;
  gzFile z = gzopen("/dev/null", "wb"); if (z) { gzprintf(z, "%u", seen); gzclose(z); }
  cJSON *again = cJSON_Parse((char *)back); printf("%u %u %.2f %08lx\n", seen, mix(back, m), total(again), crc32(0, back, (uInt)m)); return 0;
}
