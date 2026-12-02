#include <stdio.h>
#include <string.h>
static unsigned st;
static unsigned mask(unsigned x) {
x&=31u;
x^=0u;
return x; }
static unsigned mix(unsigned x) {
x^=3u;
x^=3u;
static const unsigned t2[32]={5,4,7,6,1,0,3,2,13,12,15,14,9,8,11,10,21,20,23,22,17,16,19,18,29,28,31,30,25,24,27,26}; x=t2[x];
return x; }
static unsigned step(unsigned x) {
x=(x+st)&31u;
st=x;
x=mix(x);
x^=0u;
return x; }
static unsigned peek(unsigned x) {
x=st;
x=mix(x);
return x; }
static unsigned reset(unsigned x) {
x&=0u;
x=(x+21u)&31u;
x=(x+11u)&31u;
st=x;
x=(x+30u)&31u;
x=(x+2u)&31u;
x=mix(x);
return x; }
int main(void) { char f[16]; unsigned x,y; while(scanf("%15s %u",f,&x)==2) { if(x>=32u) return 2; if(!strcmp(f,"restore")){st=x;continue;}
if(!strcmp(f,"step")) y=step(x); else if(!strcmp(f,"peek")) y=peek(x); else if(!strcmp(f,"reset")) y=reset(x); else return 3; printf("%u %u\n",st,y); } return 0; }
