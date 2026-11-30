#include "kern_display13_fb_memory.hpp"
#include "kern_display13_wm.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <map>
#include <initializer_list>
// The production rule that keeps the firmware's boot screen on the panel over WindowServer's first frames. The register file is
// modeled; the hook order is production's (boot plane, then hold) for both reads and writes. No thread call runs: the time limit is
// called directly.
typedef void *thread_call_t;typedef void *thread_call_param_t;
constexpr uint32_t kSecondScale=1000000000U;
static uint64_t now=1000,deadlines;static int callObject;static unsigned published;
static uint64_t mach_absolute_time() {return now;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns) {*ns=t;}
static void clock_interval_to_deadline(uint32_t n,uint32_t scale,uint64_t *d) {*d=now+uint64_t(n)*scale;++deadlines;}
static bool thread_call_enter_delayed(thread_call_t,uint64_t) {return true;}
static bool thread_call_enter(thread_call_t) {++published;return true;}
using Display13RegisterRead=uint32_t (*)(void *,uint64_t);
using Display13RegisterWrite=void (*)(void *,uint64_t,uint32_t);
static bool display13BootLinear;static uint32_t display13BootFirmwareStride,display13BootAgain;
static thread_call_t display13BootPlaneCall=&callObject;
static bool display13BootScreenOnPanel() {return display13BootFirmwareStride && display13BootFirmwareStride!=UINT32_MAX;}
static uint32_t display13BootHold,display13BootHoldRecord[8];
static uint32_t display13BootHoldDecision[8],holdPending=3,holdLatch=1,others;
static void display13BootHoldPipeA(uint32_t &pending,uint32_t &latch) {pending=holdPending;latch=holdLatch;}
// PRODUCTION_HOLD
static std::map<uint64_t,uint32_t> regs;static int access;
static uint32_t raw(void *,uint64_t r) {return regs[r];}
static void rawWrite(void *,uint64_t r,uint32_t v) {regs[r]=v;if(r==0x7019C)regs[0x701AC]=v;} // the latch at the next frame
static void write(uint64_t r,uint32_t v) {rawWrite(&access,r,display13BootHoldWrite(&access,r,v));}
static uint32_t read(uint64_t r) {return display13BootHoldRead(&access,r,regs[r]);}
template<class T> static void put(void *o,unsigned at,T v) {memcpy(static_cast<uint8_t *>(o)+at,&v,sizeof(v));}
alignas(8) static uint8_t plane[0x200],fb[0x5000];
static void flip(uint32_t surface) {put(plane,0x120,surface);write(0x70180,0x94001000U);write(0x70188,0x3cU);write(0x7019C,surface);}
static void reset() {
	regs.clear();regs[0x70180]=0x94000008U;regs[0x70188]=0x78;regs[0x7019C]=regs[0x701AC]=0;
	display13BootLinear=true;display13BootFirmwareStride=0x78;display13BootAgain=0;display13BootHold=0;
	memset(display13BootHoldRecord,0,sizeof(display13BootHoldRecord));memset(display13BootHoldDecision,0,sizeof(display13BootHoldDecision));
	display13BootHoldCall=&callObject;others=0;
	put(plane,0x100,0x94001000U);put(plane,0x118,0x3cU);put(plane,0x120,0x40c00000U);put(fb,0x4330,0U);
}
static bool begin() {return display13BootHoldBegin(&access,plane,fb,raw,rawWrite,others);}
int main() {
	// WindowServer's first frame and a second surface within the minimum: the panel keeps the firmware's screen, the framebuffer
	// reads back what it wrote, SURFLIVE included, so its flips complete.
	reset();assert(begin() && display13BootHoldRecord[0]==1 && display13BootHoldRecord[5]==0x40c00000U && deadlines);
	flip(0x40c00000U);
	assert(regs[0x70180]==0x94000008U && regs[0x70188]==0x78 && regs[0x7019C]==0 && regs[0x701AC]==0);
	assert(read(0x70180)==0x94001000U && read(0x70188)==0x3c && read(0x7019C)==0x40c00000U && read(0x701AC)==0x40c00000U);
	now+=100000000;flip(0x41400000U);
	assert(regs[0x7019C]==0 && read(0x701AC)==0x41400000U && display13BootHoldRecord[1]==2 && display13BootLinear);
	// Once per boot.
	assert(!begin());
	// The first surface write past the minimum goes to the hardware with the framebuffer's control and stride.
	now+=1500000000;flip(0x40c00000U);
	assert(display13BootHoldRecord[3]==1 && !display13BootLinear && published);
	assert(regs[0x70180]==0x94001000U && regs[0x70188]==0x3c && regs[0x7019C]==0x40c00000U && read(0x701AC)==0x40c00000U);
	display13BootHoldLimit(nullptr,nullptr);assert(display13BootHoldRecord[3]==1);
	write(0x7019C,0x41400000U);assert(regs[0x7019C]==0x41400000U);
	// No later surface: the time limit puts the framebuffer's last registers in place, surface included.
	reset();assert(begin());flip(0x40c00000U);display13BootHoldLimit(nullptr,nullptr);
	assert(display13BootHoldRecord[3]==2 && regs[0x70180]==0x94001000U && regs[0x70188]==0x3c && regs[0x7019C]==0x40c00000U);
	// Another control, a plane turned off or the base memory end it at once and pass through.
	reset();assert(begin());flip(0x40c00000U);write(0x70180,0x94000000U);
	assert(display13BootHoldRecord[3]==3 && regs[0x70180]==0x94000000U && regs[0x7019C]==0x40c00000U);
	reset();assert(begin());flip(0x40c00000U);write(0x70180,0x14001000U);
	assert(display13BootHoldRecord[3]==4 && regs[0x70180]==0x14001000U);
	reset();assert(begin());flip(0x40c00000U);write(0x7019C,0U);
	assert(display13BootHoldRecord[3]==4 && regs[0x7019C]==0 && regs[0x70180]==0x94001000U && read(0x7019C)==0);
	// The decision is recorded once, with pipe A's watermark state at the end.
	reset();assert(begin() && display13BootHoldDecision[0]==1 && display13BootHoldDecision[1]==1 && !display13BootHoldDecision[2]);
	display13BootHoldLimit(nullptr,nullptr);assert(display13BootHoldDecision[5]==3 && display13BootHoldDecision[6]==1);
	// An external display at boot: no hold, and the reason.
	reset();others=1U<<3;assert(!begin() && display13BootHoldDecision[2]==2 && display13BootHoldDecision[3]==(1U<<3));
	// Another output turned on during the hold ends it at once, plane A first.
	for(uint32_t reg:{0x71008U,0x72008U,0x64100U,0x64300U,0x64600U,0x71180U}) {
		reset();assert(begin());flip(0x40c00000U);write(reg,0x80000000U);
		assert(display13BootHoldRecord[3]==5 && regs[0x70180]==0x94001000U && regs[0x70188]==0x3c && regs[0x7019C]==0x40c00000U);
		assert(regs[reg]==0x80000000U && !display13BootLinear);
	}
	reset();assert(begin());flip(0x40c00000U);write(0x71008,0);assert(display13BootHold==1); // a disable passes
	// Not started: plane already tiled in hardware, another pitch, boot plane not linear, boot screen shown again, no thread call.
	reset();regs[0x70180]=0x94001008U;assert(!begin());
	reset();put(plane,0x118,0x40U);assert(!begin());
	reset();display13BootLinear=false;assert(!begin());
	reset();display13BootAgain=1;assert(!begin());
	reset();display13BootHoldCall=nullptr;assert(!begin());
	reset();regs[0x7019C]=0x1000;assert(!begin());
	// Not holding: nothing changes.
	reset();write(0x7019C,0x40c00000U);assert(regs[0x7019C]==0x40c00000U && read(0x70180)==0x94000008U);
	puts("PASS boot screen held over WindowServer's first frames: reads answered, minimum, time limit, other control, plane off, base memory, once");
}
