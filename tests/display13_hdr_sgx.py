#!/usr/bin/env python3
""""SGX" in machdep.cpu.leaf7_features turns EDR on for every display at once. Run the production observations of the frontend (the
connection check, the framebuffers' EDID blocks, the ports' extension reads), the production answer with its WindowServer latch and
records, and the production sysctl wrapper over modeled displays; check from the source where the boot-args are read, where the
observations are fed and that only the wrapper asks."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()

# From the source: the boot-args, inside the route's own switch, and the symbols the latch needs.
tc=fn('bool XE::processDisplay13FramebufferTC(')
sgx=tc[tc.index('if(!checkKernelArgument("-wex-no-hdr-sgx")) {'):]
sgx=sgx[:sgx.index('hdrReady|=2;')]
assert sgx.index('checkKernelArgument("-wex-hdr-sgx"))hdrSGXMode=HDRSGXAlways;')<sgx.index(
    'else if(PE_parse_boot_argn("wexhdrfb",&hdrSGXFramebuffer,sizeof(hdrSGXFramebuffer)))hdrSGXMode=HDRSGXFramebuffer;')<sgx.index(
    'KernelPatcher::RouteRequest names("_cpuid_get_leaf7_feature_names",wrapHDRLeaf7Names,orgHDRLeaf7Names);')
assert 'hdrSGXSelfPid=patcher.solveSymbol(KernelPatcher::KernelID,"_proc_selfpid");' in sgx
assert 'hdrSGXSelfName=patcher.solveSymbol(KernelPatcher::KernelID,"_proc_selfname");' in sgx
# The observations: only with the frontend's routes in place, after each original call, the connection check alone.
out=fn('bool XE::processDisplay13FramebufferOutput(')
assert re.search(r'const bool ready=patcher\.routeMultipleShort\(index,routes,arrsize\(routes\),address,size\);patcher\.clearError\(\);\n'
                 r'\s+__atomic_store_n\(&hdrObserved,ready,__ATOMIC_RELAXED\);',out)
assert s.count('__atomic_store_n(&hdrObserved,')==1
attr=fn('uint32_t XE::wrapAlderLakeNConnectionAttr(')
assert attr.index('FunctionCast(wrapAlderLakeNConnectionAttr')<attr.index(
    "if(attribute=='cena' && !result && value)hdrObserveOnline(adlnFrontendIndex(fb),*value!=0);")
ddc=fn('uint32_t XE::wrapDisplay13FBDDC(')
assert ddc.index('FunctionCast(wrapDisplay13FBDDC')<ddc.index(
    'if(!result && data && length && *length>=128)hdrObserveEDID(adlnFrontendIndex(fb),block,data);')
port=fn('uint32_t XE::wrapAlderLakeNPortDDC(')
assert port.index('FunctionCast(wrapAlderLakeNPortDDC')<port.index('if(!result)hdrObservePortEDID(block,data);')
for name in ['hdrObserveOnline(','hdrObserveEDID(','hdrObservePortEDID(']:
    assert s.count(name)==2,name
# Only the sysctl's wrapper asks, and the flag is no longer added unconditionally.
assert s.count('hdrSGXRead()')==2 and 'features|(1ULL<<2)' not in s
# The Type-C read: only in the default mode, observed, with no HDR EDID yet; never waits for the display lock; DisplayPort outputs only.
read=fn('static bool hdrSGXRead() {')
assert 'const uint32_t typeC=hdrSGXMode==HDRSGXDisplays && observed && !any ? hdrTypeCLive(sde,north) : 0;' in read
assert 'bool answer=hdrSGXMode==HDRSGXAlways || !observed || any || typeC;' in read and 'r[22]=typeC;r[23]=sde;r[24]=north;' in read
live=fn('static uint32_t hdrTypeCLive(uint32_t &sde,uint32_t &north) {')
for need in ['if(!wired || !c.lock || !c.map || !IOLockTryLock(c.lock))return 0;','c.map->getLength()==0x1000000',
             'sde=*reinterpret_cast<volatile uint32_t *>(base+0xC4000);north=*reinterpret_cast<volatile uint32_t *>(base+0x44470);',
             '(wired&(1U<<ddi)) && Display13TC::Port::resolve(ddi,p) && p.altHPD(sde,north)','IOLockUnlock(c.lock);']:
    assert need in live,need
assert s.count('hdrTypeCLive(')==3
# The wiring comes from the bootstrap, for the display path only, Type-C DDIs only.
boot=fn('void XE::adlnBootstrap(')
assert re.search(r'const auto board=display13BoardWiring\(pci\);adlnOutputWiring=board;\s*'
                 r'if\(displayRequested\)__atomic_store_n\(&hdrTypeCWired,board\.dp&0x78U,__ATOMIC_RELEASE\);',boot)
assert s.count('hdrTypeCWired')==3  # declared, set at bootstrap, read for the answer
print('PASS source: boot-args under -wex-no-hdr-sgx, observations after the frontend calls, one reader of the answer')

state=s[s.index("// \"SGX\" in the sysctl's text (wrapHDRLeaf7Names)"):s.index('static bool hdrSGXRead() {')]
code=r'''
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>
#include "kern_tgl_hdr_edid.hpp"
template <typename T,size_t N> constexpr size_t arrsize(const T (&)[N]) {return N;}
namespace Display13FBMemory {
template<class T> T field(const void *p,size_t off) {T v;memcpy(&v,static_cast<const uint8_t *>(p)+off,sizeof(v));return v;}
}
struct MetaClass {size_t size;size_t getClassSize() const {return size;}};
struct IOService {const MetaClass *meta;uint8_t bytes[0x4B90];const MetaClass *getMetaClass() const {return meta;}};
static uint64_t now;
static uint64_t mach_absolute_time() {return now;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns) {*ns=t;}
static std::map<std::string,std::vector<uint32_t>> published;
struct Root {void setProperty(const char *key,const void *p,size_t n) {
 assert(n==100);published[key].assign(static_cast<const uint32_t *>(p),static_cast<const uint32_t *>(p)+n/4);}} root;
struct IORegistryEntry {static Root *getRegistryRoot() {return &root;}};
'''+state+fn('static bool hdrSGXRead() {')+r'''
struct XE {
 uintptr_t orgHDRLeaf7Names;
 static char *wrapHDRLeaf7Names(uint64_t features,char *buffer,uint32_t length);
} xe,*callbackXE=&xe;
#define FunctionCast(f,p) reinterpret_cast<decltype(&f)>(p)
'''+fn('char *XE::wrapHDRLeaf7Names(')+r'''
// The hardware read of the Type-C hotplug state, modeled: what the sink's status says, and whether it was asked at all.
static uint32_t modelTypeC,typeCCalls;
static uint32_t hdrTypeCLive(uint32_t &sde,uint32_t &north) {++typeCCalls;sde=0x5DE;north=0x10000;return modelTypeC;}
static uint64_t seenFeatures;
static char *names(uint64_t features,char *buffer,uint32_t) {seenFeatures=features;return buffer;}
static int currentPid;static const char *currentName="";
static int selfPid() {return currentPid;}
static void selfName(char *buffer,int size) {strncpy(buffer,currentName,size-1);buffer[size-1]=0;}
static const MetaClass frontendClass {0x4B90},otherClass {0x100};
static IOService fbs[4];
static void reset(bool observed,uint32_t mode=HDRSGXDisplays,uint32_t framebuffer=~0U) {
 memset(hdrOnline,0,sizeof(hdrOnline));memset(hdrEDID,0,sizeof(hdrEDID));memset(hdrEDIDIdentity,0,sizeof(hdrEDIDIdentity));
 memset(hdrOnlineTime,0,sizeof(hdrOnlineTime));memset(hdrEDIDTime,0,sizeof(hdrEDIDTime));
 hdrPortReads=hdrPortTransfers=hdrPortTime=0;hdrObserved=observed;hdrSGXMode=mode;hdrSGXFramebuffer=framebuffer;
 hdrSGXServer=~0ULL;hdrSGXReads=0;hdrSGXFirst=false;published.clear();modelTypeC=typeCCalls=0;
}
static void checksum(uint8_t *b) {b[127]=0;unsigned s=0;for(unsigned i=0;i<127;++i)s+=b[i];b[127]=static_cast<uint8_t>(-s);}
static void base(uint8_t *b,uint8_t product,uint8_t extensions) {
 static const uint8_t header[]={0,255,255,255,255,255,255,0};
 memset(b,0,128);memcpy(b,header,8);b[10]=product;b[18]=1;b[19]=4;b[20]=0xA5;b[126]=extensions;checksum(b);
}
static void cta(uint8_t *b,uint8_t eotf) {
 const uint8_t hdr[]={0xE3,0x06,eotf,0x01};
 memset(b,0,128);b[0]=2;b[1]=3;memcpy(b+4,hdr,sizeof(hdr));b[2]=8;checksum(b);
}
static void connect(unsigned fb,bool online) {hdrObserveOnline(adlnFrontendIndex(&fbs[fb]),online);}
static void edid(unsigned fb,uint32_t block,const uint8_t *data) {hdrObserveEDID(adlnFrontendIndex(&fbs[fb]),block,data);}
static void display(unsigned fb,uint8_t product,int eotf) {
 uint8_t b[128],c[128];base(b,product,eotf>=0);edid(fb,1,b);
 if(eotf>=0) {cta(c,static_cast<uint8_t>(eotf));edid(fb,2,c);}
}
static void panel() {connect(0,true);display(0,0x13,-1);}
static bool sgx(int pid,const char *name) {
 currentPid=pid;currentName=name;char buffer[4] {};seenFeatures=0;
 assert(XE::wrapHDRLeaf7Names(0x10,buffer,sizeof(buffer))==buffer && (seenFeatures&~4ULL)==0x10);
 return seenFeatures&4;
}
static const std::vector<uint32_t> &record(const char *key) {auto i=published.find(key);assert(i!=published.end());return i->second;}
static std::string process(const std::vector<uint32_t> &r) {char name[17] {};memcpy(name,&r[18],16);return name;}
int main() {
 for(unsigned i=0;i<4;++i) {fbs[i].meta=i<3 ? &frontendClass : &otherClass;const uint32_t index=i<3 ? i : 0;memcpy(reinterpret_cast<uint8_t *>(&fbs[i])+0x1DC,&index,4);}
 xe.orgHDRLeaf7Names=reinterpret_cast<uintptr_t>(names);
 hdrSGXSelfPid=reinterpret_cast<uintptr_t>(selfPid);hdrSGXSelfName=reinterpret_cast<uintptr_t>(selfName);
 uint8_t b[128],c[128];

 // Without the frontend's observation: as before, and the record says why.
 reset(false);panel();assert(sgx(90,"sysctl"));
 assert(record("WEXHDRSGXFirst")[1]==0x100 && record("WEXHDRSGXFirst")[3]==1 && !published.count("WEXHDRSGXWindowServer"));
 reset(false,HDRSGXFramebuffer,1);assert(sgx(91,"sysctl") && record("WEXHDRSGXFirst")[1]==0x102);

 // The built-in panel alone declares no HDR: no flag, for WindowServer and for every later reader.
 reset(true);now=1000000000;panel();now=3000000000;
 assert(!sgx(100,"WindowServer") && !sgx(101,"Safari"));
 {const auto &w=record("WEXHDRSGXWindowServer");
  assert(w==record("WEXHDRSGXFirst") && w[0]==2 && w[1]==HDRSGXDisplays && w[2]==~0U && w[3]==0 && w[4]==100 && w[5]==3000 && w[6]==1);
  assert(w[7]==3 && w[8]==0 && w[9]==0 && w[10]==1000 && w[13]==1000 && process(w)=="WindowServer");}

 // An HDR display connected when WindowServer starts: the flag, kept for every later reader.
 reset(true);now=1000000000;panel();connect(1,true);now=2000000000;display(1,0x71,0x05);now=4000000000;
 assert(sgx(200,"WindowServer") && sgx(201,"VTDecoderXPCService"));
 {const auto &w=record("WEXHDRSGXWindowServer");
  assert(w[3]==1 && w[8]==(3U|1U<<8|1U<<16|uint32_t(TGLHDREDID::PQ)<<24) && w[11]==1000 && w[14]==2000 && w[5]==4000);}
 // HLG counts too; the traditional HDR gamma alone does not.
 reset(true);connect(2,true);display(2,0x72,0x08);assert(sgx(210,"WindowServer"));
 reset(true);connect(2,true);display(2,0x72,0x03);assert(!sgx(211,"WindowServer"));

 // Connected after WindowServer's start: WindowServer's answer stands, for itself and for later readers, until another WindowServer reads.
 reset(true);panel();assert(!sgx(300,"WindowServer"));
 connect(1,true);display(1,0x71,0x05);
 assert(!sgx(301,"Safari") && !sgx(300,"WindowServer"));
 assert(record("WEXHDRSGXWindowServer")[4]==300 && record("WEXHDRSGXWindowServer")[6]==1 && record("WEXHDRSGXFirst")[4]==300);
 assert(sgx(302,"WindowServer") && sgx(303,"Safari"));
 {const auto &w=record("WEXHDRSGXWindowServer");assert(w[4]==302 && w[3]==1 && w[6]==4 && record("WEXHDRSGXFirst")[4]==300);}
 // A longer name the kernel cuts to 16 characters is not WindowServer.
 reset(true);panel();assert(!sgx(310,"WindowServerHelp"));connect(1,true);display(1,0x71,0x05);
 assert(sgx(311,"Safari") && !published.count("WEXHDRSGXWindowServer") && process(record("WEXHDRSGXFirst"))=="WindowServerHelp");

 // Before WindowServer reads, each answer is live: disconnection, another display, a new walk of the extensions.
 reset(true);panel();connect(1,true);display(1,0x71,0x05);assert(sgx(400,"a"));
 connect(1,false);assert(!sgx(401,"b"));connect(1,true);assert(sgx(402,"c"));
 base(b,0x71,1);edid(1,1,b);assert(sgx(403,"d")); // the same base block again keeps its extensions
 display(1,0x99,-1);assert(!sgx(404,"e"));           // another display's base block starts again
 base(b,0x71,1);edid(1,1,b);assert(!sgx(405,"f"));  // back to the first: its extension not read yet
 cta(c,0x05);edid(1,2,c);assert(sgx(406,"g"));
 cta(c,0x01);edid(1,2,c);assert(!sgx(407,"h"));     // the extensions read again without HDR
 assert(record("WEXHDRSGXFirst")[4]==400 && record("WEXHDRSGXFirst")[6]==1);
 // Blocks past the ninth, block 0, other classes and indexes are ignored.
 reset(true);connect(1,true);display(1,0x71,0x01);cta(c,0x05);edid(1,10,c);edid(1,0,c);assert(!sgx(410,"a"));
 hdrObserveOnline(adlnFrontendIndex(&fbs[3]),true);hdrObserveEDID(adlnFrontendIndex(&fbs[3]),2,c);
 hdrObserveOnline(3,true);hdrObserveEDID(3,2,c);hdrObserveEDID(0,2,nullptr);
 assert(adlnFrontendIndex(&fbs[3])==~0U && !sgx(411,"b") && hdrOnline[0]==0 && hdrEDID[0]==0);

 // A DisplayPort sink live on a Type-C port before its framebuffer is checked: the flag, by default, with what was read in the record.
 reset(true);panel();modelTypeC=1;assert(sgx(450,"WindowServer") && typeCCalls==1);
 {const auto &w=record("WEXHDRSGXWindowServer");assert(w[3]==1 && w[22]==1 && w[23]==0x5DE && w[24]==0x10000);}
 assert(sgx(451,"Safari"));modelTypeC=0;assert(sgx(452,"Safari")); // WindowServer's answer stands
 // No live sink: no flag, the status read recorded all the same.
 reset(true);panel();assert(!sgx(453,"WindowServer") && typeCCalls==1 && record("WEXHDRSGXWindowServer")[22]==0);
 // An HDR EDID already decides: the ports are not read, and the record says so.
 reset(true);panel();connect(1,true);display(1,0x71,0x05);modelTypeC=1;assert(sgx(454,"WindowServer") && typeCCalls==0);
 {const auto &w=record("WEXHDRSGXWindowServer");assert(w[22]==0 && w[23]==~0U && w[24]==~0U);}
 // Not in the other modes, nor without the frontend's observation.
 reset(true,HDRSGXFramebuffer,1);panel();modelTypeC=1;assert(!sgx(455,"WindowServer") && typeCCalls==0);
 reset(true,HDRSGXAlways);modelTypeC=1;assert(sgx(456,"WindowServer") && typeCCalls==0);
 reset(false);panel();modelTypeC=1;assert(sgx(457,"WindowServer") && typeCCalls==0);

 // -wex-hdr-sgx: always. wexhdrfb=N: whenever framebuffer N is connected, whatever its EDID.
 reset(true,HDRSGXAlways);assert(sgx(500,"WindowServer") && record("WEXHDRSGXWindowServer")[1]==HDRSGXAlways);
 reset(true,HDRSGXFramebuffer,1);panel();connect(2,true);display(2,0x71,0x05);assert(!sgx(510,"a"));
 connect(1,true);assert(sgx(511,"b"));connect(1,false);assert(!sgx(512,"c"));
 assert(record("WEXHDRSGXFirst")[1]==HDRSGXFramebuffer && record("WEXHDRSGXFirst")[2]==1);
 reset(true,HDRSGXFramebuffer,7);panel();connect(1,true);connect(2,true);assert(!sgx(520,"a"));

 // The ports' own extension reads are recorded, not counted.
 reset(true);now=6000000000;cta(c,0x05);hdrObservePortEDID(2,c);hdrObservePortEDID(3,c);base(b,0x71,1);hdrObservePortEDID(1,b);
 hdrObservePortEDID(2,nullptr);assert(!sgx(600,"WindowServer"));
 assert(record("WEXHDRSGXWindowServer")[16]==(2U|uint32_t(TGLHDREDID::PQ)<<24) && record("WEXHDRSGXWindowServer")[17]==6000);

 // Without the process symbols nothing is latched.
 reset(true);hdrSGXSelfPid=hdrSGXSelfName=0;panel();assert(!sgx(700,"WindowServer"));
 connect(1,true);display(1,0x71,0x05);assert(sgx(701,"WindowServer"));
 assert(hdrSGXServer==~0ULL && record("WEXHDRSGXFirst")[4]==~0U && process(record("WEXHDRSGXFirst")).empty());
 puts("PASS model: CTA declarations of connected framebuffers, a live Type-C DisplayPort sink by default, latch on WindowServer, -wex-hdr-sgx, wexhdrfb, records");
}
'''
with tempfile.TemporaryDirectory() as d:
    t=Path(d);(t/'test.cpp').write_text(code)
    subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    '-I'+str(r/'WhateverXe'),str(t/'test.cpp'),'-o',str(t/'test')],check=True)
    subprocess.run([str(t/'test')],check=True)
