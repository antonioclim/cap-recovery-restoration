// Generated only from validated finite expressions.
#include <cstdint>
extern "C" unsigned cap_abi() {return 1u;}
extern "C" unsigned cap_version() {return 1u;}
extern "C" unsigned cap_transition(unsigned s,unsigned x,unsigned op) {
 if(s>31u || x>31u || op>2u) return 0xffffffffu;
 if(op==0u) s=(s+x)&31u; else if(op==2u) s=0u;
 x=s; return (s<<5u)|((((((((x&31u)&31u)^5u)&31u)+0u)&31u)^0u)&31u);
}
