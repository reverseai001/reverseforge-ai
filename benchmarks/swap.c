/* Puts one function that was compiled from its pseudo-C in the place of the original, inside the running program. x86-64 Linux, one thread.
   Used only by scripts/bench-engine.py, on open-source programs that it built itself. LD_PRELOAD loads it; RF_TRAP=1 puts a trap there, which tells whether the cases reach the function. */
#define _GNU_SOURCE
#include <link.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
unsigned long rf_base;
extern const unsigned long rf_at, rf_linked; /* where the function stands in the analysis, and what the analysis added to the addresses of the file */
extern void *const rf_new;                   /* the compiled pseudo-C */
extern const int rf_gives;                   /* what it gives back: 1 rax, 2 rdx, 4 xmm0, 8 xmm1 */
/* A caller in the same program may know which registers the original leaves alone, and rely on it. So all others are given back as they were. */
__attribute__((used)) static struct { unsigned long r[12]; /* 352 bytes with the next */ unsigned char x[256]; } rf_stack[40000];
__attribute__((used)) static void *rf_top = rf_stack;
void rf_enter(void);
__asm__(".text\n.globl rf_enter\n.hidden rf_enter\nrf_enter:\n push %r11\n mov rf_top(%rip),%r11\n add $352,%r11\n mov %r11,rf_top(%rip)\n"
        " mov %rcx,(%r11)\n mov %rsi,8(%r11)\n mov %rdi,16(%r11)\n mov %r8,24(%r11)\n mov %r9,32(%r11)\n mov %r10,40(%r11)\n mov %rdx,48(%r11)\n mov %rax,56(%r11)\n pop %rax\n mov %rax,80(%r11)\n mov %rsp,64(%r11)\n"
        ".irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15\n movups %xmm\\n,96+16*\\n(%r11)\n.endr\n"
        " mov (%rsp),%rax\n mov %rax,72(%r11)\n mov 56(%r11),%rax\n add $8,%rsp\n mov rf_new@GOTPCREL(%rip),%r11\n mov (%r11),%r11\n call *%r11\n"
        /* A jump over several calls, such as longjmp, leaves entries behind. The place on the stack finds the right one. */
        " mov rf_top(%rip),%r11\n lea -8(%rsp),%r10\n1: cmp %r10,64(%r11)\n je 2f\n sub $352,%r11\n jmp 1b\n2:\n lea -352(%r11),%r10\n mov %r10,rf_top(%rip)\n"
        " mov rf_gives@GOTPCREL(%rip),%r10\n mov (%r10),%r10d\n"
        ".irp n,2,3,4,5,6,7,8,9,10,11,12,13,14,15\n movups 96+16*\\n(%r11),%xmm\\n\n.endr\n"
        " test $4,%r10d\n jnz 3f\n movups 96(%r11),%xmm0\n3: test $8,%r10d\n jnz 4f\n movups 112(%r11),%xmm1\n4: test $1,%r10d\n jnz 5f\n mov 56(%r11),%rax\n5: test $2,%r10d\n jnz 6f\n mov 48(%r11),%rdx\n6:\n"
        " mov (%r11),%rcx\n mov 8(%r11),%rsi\n mov 16(%r11),%rdi\n mov 24(%r11),%r8\n mov 32(%r11),%r9\n push 72(%r11)\n mov 40(%r11),%r10\n mov 80(%r11),%r11\n ret\n");
static int first(struct dl_phdr_info *i, size_t n, void *p) { (void)n; *(unsigned long *)p = i->dlpi_addr; return 1; }
__attribute__((constructor)) static void put(void) {
  unsigned long at, page = 4096, load = 0; unsigned char *hop = MAP_FAILED; int32_t far; const char *trap = getenv("RF_TRAP");
  dl_iterate_phdr(first, &load); rf_base = load - rf_linked; at = rf_base + rf_at; unsetenv("LD_PRELOAD");
  for (unsigned long d = 1 << 24; d < 0x70000000ul && hop == MAP_FAILED; d += 1 << 24) if (at > d) hop = mmap((void *)((at - d) & -page), page, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
  if (hop == MAP_FAILED || mprotect((void *)(at & -page), 2 * page, PROT_READ | PROT_WRITE | PROT_EXEC) && mprotect((void *)(at & -page), page, PROT_READ | PROT_WRITE | PROT_EXEC)) _exit(99);
  if (trap && *trap == '1') { hop[0] = 0x0f; hop[1] = 0x0b; }
  else { void *to = (void *)rf_enter; hop[0] = 0xff; hop[1] = 0x25; memset(hop + 2, 0, 4); memcpy(hop + 6, &to, 8); } /* jmp *0(%rip): no register changes */
  far = (int32_t)((long)hop - (long)(at + 5)); *(unsigned char *)at = 0xe9; memcpy((void *)(at + 1), &far, 4);
}
