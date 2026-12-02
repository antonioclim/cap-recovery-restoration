#include <stdio.h>
#include <string.h>
static unsigned st;
static unsigned mask(unsigned x) {
x&=63u;
x^=0u;
return x; }
static unsigned mix(unsigned x) {
x=((x<<2u)|(x>>4u))&63u;
x=((x<<4u)|(x>>2u))&63u;
static const unsigned t2[64]={0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63}; x=t2[x];
static const unsigned t3[64]={5,4,7,6,1,0,3,2,13,12,15,14,9,8,11,10,21,20,23,22,17,16,19,18,29,28,31,30,25,24,27,26,37,36,39,38,33,32,35,34,45,44,47,46,41,40,43,42,53,52,55,54,49,48,51,50,61,60,63,62,57,56,59,58}; x=t3[x];
return x; }
static unsigned step(unsigned x) {
x=(x+st)&63u;
st=x;
x=mix(x);
x^=0u;
return x; }
static unsigned peek(unsigned x) {
x=((x<<2u)|(x>>4u))&63u;
x=((x<<4u)|(x>>2u))&63u;
x=st;
x=mix(x);
return x; }
static unsigned reset(unsigned x) {
x&=0u;
st=x;
x=mix(x);
return x; }
int main(void) { char f[16]; unsigned x,y; while(scanf("%15s %u",f,&x)==2) { if(x>=64u) return 2; if(!strcmp(f,"restore")){st=x;continue;}
if(!strcmp(f,"step")) y=step(x); else if(!strcmp(f,"peek")) y=peek(x); else if(!strcmp(f,"reset")) y=reset(x); else return 3; printf("%u %u\n",st,y); } return 0; }
