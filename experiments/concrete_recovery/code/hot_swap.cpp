// Controlled, trusted library fixtures. Explicit state; no arbitrary process migration.
#include <dlfcn.h>
#include <memory>
#include <atomic>
#include <thread>
#include <vector>
#include <iostream>
#include <stdexcept>
#include <condition_variable>
#include <mutex>
using Trans=unsigned(*)(unsigned,unsigned,unsigned);
using U=unsigned(*)();
struct Module {
 void *h; Trans fn; unsigned version;
 Module(const char *p):h(dlopen(p,RTLD_NOW|RTLD_LOCAL)),fn(nullptr),version(0){
  if(!h)throw std::runtime_error("dlopen failed");
  auto abi=reinterpret_cast<U>(dlsym(h,"cap_abi"));auto ver=reinterpret_cast<U>(dlsym(h,"cap_version"));fn=reinterpret_cast<Trans>(dlsym(h,"cap_transition"));
  if(!abi||!ver||!fn||abi()!=1){dlclose(h);throw std::runtime_error("ABI");} version=ver();
 }
 Module(const Module&)=delete;Module& operator=(const Module&)=delete;
 ~Module(){dlclose(h);}
};
unsigned spec(unsigned s,unsigned x,unsigned op){if(op==0)s=(s+x)&31;else if(op==2)s=0;return(s<<5)|(s^5);}
bool correct(const std::shared_ptr<Module>&m){for(unsigned s=0;s<32;++s)for(unsigned x=0;x<32;++x)for(unsigned o=0;o<3;++o)if(m->fn(s,x,o)!=spec(s,x,o))return false;return true;}
void need(bool x,const char*m){if(!x)throw std::runtime_error(m);}
int main(int argc,char**argv){try{
 need(argc==5,"arguments"); auto active=std::make_shared<Module>(argv[1]);need(correct(active),"old contract");
 bool abi_rejected=false;try{auto p=std::make_shared<Module>(argv[4]);(void)p;}catch(const std::exception&){abi_rejected=true;}
 need(abi_rejected,"bad ABI accepted");auto bad=std::make_shared<Module>(argv[3]);need(!correct(bad),"wrong semantics accepted");bad.reset();
 auto candidate=std::make_shared<Module>(argv[2]);need(correct(candidate),"candidate contract");need(active->version==1&&candidate->version==2,"versions");
 // Readers acquire ownership before the swap; explicit barrier guarantees old references are held.
 std::mutex mu; std::condition_variable cv;unsigned ready=0;bool published=false;std::atomic<unsigned>calls{0},errors{0};std::vector<std::thread> pool;
 std::weak_ptr<Module> retired=active;
 for(unsigned j=0;j<4;++j)pool.emplace_back([&,j]{
  auto held=std::atomic_load(&active);{
   std::unique_lock<std::mutex> lk(mu);++ready;cv.notify_all();cv.wait(lk,[&]{return published;});}
  if(held->version!=1)++errors;
  for(unsigned n=0;n<2048;++n){unsigned s=n%32,x=(n+j)%32,o=n%3;if(held->fn(s,x,o)!=spec(s,x,o))++errors;++calls;}
  held.reset();
  for(unsigned n=0;n<2048;++n){auto m=std::atomic_load(&active);unsigned s=n%32,x=(n+j)%32,o=n%3;if(m->version!=2||m->fn(s,x,o)!=spec(s,x,o))++errors;++calls;}
 });
 {std::unique_lock<std::mutex> lk(mu);cv.wait(lk,[&]{return ready==4;});std::atomic_store(&active,candidate);need(!retired.expired(),"old module not retained");published=true;cv.notify_all();}
 for(auto&t:pool){t.join();}
 need(retired.expired(),"old ownership leaked");need(errors==0,"incorrect calls");
 std::cout<<"{\"abi_rejected\":true,\"functional_rejected\":true,\"exhaustive_transitions\":6144,\"concurrent_calls\":"<<calls<<",\"errors\":"<<errors<<",\"retired_after_readers\":true}\n";
 return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
