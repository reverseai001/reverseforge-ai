#include <stdio.h>
#include <stdlib.h>
int main(int argc,char **argv) {
    if(argc != 2) return 2;
    int coins=atoi(argv[1]);
    /* Original intentional bug: negative input reduces score below zero. */
    if(coins>100) coins=100;
    printf("%d\n", coins*10);
    return 0;
}
