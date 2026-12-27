/* Original fixture for static DWARF and symbolic branch analysis. */
#include <stdint.h>
struct ForgeStats {
    uint8_t rank;
    uint32_t score;
    uint16_t flags;
};
volatile struct ForgeStats forge_stats;
__attribute__((noinline)) uint32_t cap_score(uint32_t x) {
    if (x > 100u) return 100u;
    return x;
}
int main(void) {
    forge_stats.score = cap_score(42u);
    return 0;
}
