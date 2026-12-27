/* Original test fixture: deterministic calculator with no filesystem or network I/O. */
#include <stdio.h>
#include <stdlib.h>
int transform(int x) { return x < 0 ? -x + 7 : x * 3 + 7; }
int main(int argc, char **argv) {
    if(argc != 2) return 2;
    int x = atoi(argv[1]);
    if(x < -10000 || x > 10000) return 3;
    printf("%d\n", transform(x));
    return 0;
}
