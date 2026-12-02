#include <stdio.h>
#include <string.h>
static unsigned st;
static unsigned mask(unsigned x) {
x^=0u;
x=((x<<1u)|(x>>3u))&15u;
x=((x<<3u)|(x>>1u))&15u;
return x; }
static unsigned mix(unsigned x) {
x=mask(x);
x^=5u;
x^=8u;
x^=8u;
return x; }
static unsigned step(unsigned x) {
x^=7u;
x^=7u;
x=(x+st)&15u;
st=x;
x=mix(x);
return x; }
static unsigned peek(unsigned x) {
x=st;
x=mix(x);
return x; }
static unsigned reset(unsigned x) {
x&=0u;
st=x;
x=mix(x);
return x; }
int main(void) { char f[16]; unsigned x,y; while(scanf("%15s %u",f,&x)==2) { if(x>=16u) return 2; if(!strcmp(f,"restore")){st=x;continue;}
if(!strcmp(f,"step")) y=step(x); else if(!strcmp(f,"peek")) y=peek(x); else if(!strcmp(f,"reset")) y=reset(x); else return 3; printf("%u %u\n",st,y); } return 0; }
