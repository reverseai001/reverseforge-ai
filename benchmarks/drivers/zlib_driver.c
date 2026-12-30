/* Original cases for the benchmark. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "zlib.h"
static unsigned char in[60000], mid[70000], out[60000];
static void fill(int kind) { unsigned x = 12345u + (unsigned)kind; size_t i; for (i = 0; i < sizeof in; i++) { x = x * 1103515245u + 12345u; in[i] = kind == 0 ? (unsigned char)(x >> 16) : kind == 1 ? (unsigned char)("abcab d\n"[(x >> 20) & 7]) : kind == 2 ? 0 : (unsigned char)(i * i >> 9); } }
static void broken(const char *name, const unsigned char *data, unsigned size, int bits) { z_stream z; int r; memset(&z, 0, sizeof z); z.next_in = (unsigned char *)data; z.avail_in = size; r = inflateInit2(&z, bits); z.next_out = out; z.avail_out = sizeof out; if (r == Z_OK) r = inflate(&z, Z_FINISH); printf("%s %d %s\n", name, r, z.msg ? z.msg : "-"); inflateEnd(&z); }
int main(void) {
  int kind, level, strategy; gzFile f; char name[] = "/tmp/rf-zlib-XXXXXX"; char line[64]; FILE *raw; int fd;
  printf("%s %lx %lx\n", zlibVersion(), crc32(0L, (const unsigned char *)"123456789", 9), adler32(1L, (const unsigned char *)"123456789", 9));
  for (kind = 0; kind < 4; kind++) { fill(kind); for (level = 0; level < 10; level += 3) { uLongf m = sizeof mid, n = sizeof out; int a = compress2(mid, &m, in, sizeof in, level), b = uncompress(out, &n, mid, m); printf("%d/%d %d %d %lu %lx %d\n", kind, level, a, b, m, crc32(0L, mid, (uInt)m), memcmp(in, out, sizeof in)); } }
  for (strategy = 1; strategy < 5; strategy++) { z_stream z; int k, r = 0; memset(&z, 0, sizeof z); fill(1); deflateInit2(&z, 6, Z_DEFLATED, 31, 8, strategy); deflateSetDictionary(&z, in, 100); z.next_out = mid; z.avail_out = sizeof mid; for (k = 0; k < 6; k++) { z.next_in = in + k * 10000; z.avail_in = 10000; r = deflate(&z, k == 5 ? Z_FINISH : k & 1 ? Z_SYNC_FLUSH : Z_NO_FLUSH); if (k == 2) deflateParams(&z, 9, strategy); } printf("s%d %d %lu %lx\n", strategy, r, z.total_out, crc32(0L, mid, (uInt)z.total_out)); r = (int)z.total_out; deflateEnd(&z); broken("back", mid, (unsigned)r, 47); mid[r / 2] ^= 0x55; broken("bent", mid, (unsigned)r, 47); }
  broken("header", (const unsigned char *)"\x79\x9c....", 6, 15); broken("method", (const unsigned char *)"\x77\x85....", 6, 15); broken("window", (const unsigned char *)"\x78\x9c\x4b", 3, 9); broken("codes", (const unsigned char *)"\x04\x00\xfe\xff", 4, -15); broken("far", (const unsigned char *)"\x63\x18\x05\x00", 4, -15); broken("stored", (const unsigned char *)"\x01\x01\x00\x00\x00", 5, -15);
  fd = mkstemp(name); if (fd < 0) return 1; f = gzdopen(fd, "wb7"); fill(3); printf("%d ", gzwrite(f, in, 50000)); printf("%d ", gzprintf(f, "%s-%d\n", "row", 42)); printf("%d ", gzputs(f, "last\n")); gzputc(f, '!'); printf("%d\n", gzclose(f));
  f = gzopen(name, "rb"); printf("%d ", gzread(f, out, 50000)); printf("%d ", memcmp(in, out, 50000)); printf("%s", gzgets(f, line, sizeof line)); gzungetc('Q', f); printf("%c ", gzgetc(f)); printf("%ld ", (long)gztell(f)); gzseek(f, 10L, SEEK_SET); printf("%d ", gzgetc(f)); printf("%d", gzeof(f)); printf(" %d\n", gzclose(f));
  raw = fopen(name, "r+b"); fseek(raw, 40, SEEK_SET); fputc('x', raw); fclose(raw); f = gzopen(name, "rb"); kind = gzread(f, out, 50000); gzerror(f, &level); printf("damaged %d %d\n", kind < 50000, level); gzclose(f); remove(name); printf("%lx\n", crc32_combine(1, 2, 77)); return 0;
}
