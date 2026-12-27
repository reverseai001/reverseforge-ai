/* Original hand-written behavioral equivalent for the demo fixture only. */
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    if(argc != 2) return 2;
    int n=atoi(argv[1]);
    if(n < -10000 || n > 10000) return 3;
    printf("%d\n", 7+(n<0 ? -n : 3*n));
    return 0;
}
