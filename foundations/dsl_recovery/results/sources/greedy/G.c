#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned f(unsigned x) {
  static const unsigned t0[16] = {1u,2u,3u,4u,5u,6u,7u,8u,0u,0u,0u,0u,0u,0u,0u,0u};
  x = t0[x];
  x ^= 0u;
  return x;
}
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  if (!strcmp(argv[1], "all")) { for (unsigned i=0;i<16;i++) printf("%u\n",f(i)); return 0; }
  char *end; long x = strtol(argv[1],&end,10);
  if (!*argv[1] || *end || x<0 || x>15) return 2;
  printf("%u\n", f((unsigned)x)); return 0;
}
