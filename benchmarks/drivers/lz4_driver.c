/* Deterministic use of lz4: blocks, high compression and frames. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "lz4.h"
#include "lz4hc.h"
#include "lz4frame.h"
int main(void){
    static char in[20000],out[40000],back[20000];
    for(int i=0;i<(int)sizeof in;i++)in[i]=(char)("reverse forge "[i%14]+(i/700)%3);
    int n=LZ4_compress_default(in,out,sizeof in,sizeof out),m=LZ4_decompress_safe(out,back,n,sizeof back);
    printf("fast %d %d %d\n",n,m,memcmp(in,back,sizeof in));
    for(int level=3;level<=12;level+=3){n=LZ4_compress_HC(in,out,sizeof in,sizeof out,level);m=LZ4_decompress_safe(out,back,n,sizeof back);printf("hc %d %d %d %d\n",level,n,m,memcmp(in,back,sizeof in));}
    LZ4F_preferences_t p;memset(&p,0,sizeof p);p.frameInfo.contentChecksumFlag=LZ4F_contentChecksumEnabled;
    size_t f=LZ4F_compressFrame(out,sizeof out,in,sizeof in,&p);printf("frame %d %d\n",(int)f,LZ4F_isError(f));
    LZ4F_dctx*d;LZ4F_createDecompressionContext(&d,LZ4F_VERSION);size_t to=sizeof back,from=f;size_t r=LZ4F_decompress(d,back,&to,out,&from,0);
    printf("frame back %d %d %d\n",(int)to,(int)r,memcmp(in,back,sizeof in));LZ4F_freeDecompressionContext(d);return 0;}
