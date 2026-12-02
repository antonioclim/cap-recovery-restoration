#include <stdio.h>
#include <string.h>
static unsigned st;
static unsigned mask(unsigned x) {
x=((x<<2u)|(x>>2u))&15u;
x=((x<<2u)|(x>>2u))&15u;
x&=15u;
x^=0u;
x^=12u;
x^=12u;
return x; }
static unsigned mix(unsigned x) {
static const unsigned t0[16]={5,4,7,6,1,0,3,2,13,12,15,14,9,8,11,10}; x=t0[x];
return x; }
static unsigned step(unsigned x) {
x=(x+st)&15u;
st=x;
x=(x+5u)&15u;
x=(x+11u)&15u;
x=mix(x);
x^=0u;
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
