// An external display attached at boot: its pipe comes up while the boot screen hold keeps plane A on the base memory, and
// the watermark commit for pipe A checks its latch in that interval. The real Display13WM::latch runs over the modeled
// registers of tests/display13_wm.cpp; the production hold, the latch's register reader and the no-fault rule are composed in.
#include "kern_display13_fb_memory.hpp"
// FIXTURE_IO
#include <cstring>
typedef void *thread_call_t;typedef void *thread_call_param_t;
constexpr uint32_t kSecondScale=1000000000U;
static uint64_t now=1000;static int callObject;
static uint64_t mach_absolute_time() {return now;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns) {*ns=t;}
static void clock_interval_to_deadline(uint32_t n,uint32_t scale,uint64_t *d) {*d=now+uint64_t(n)*scale;}
static bool thread_call_enter_delayed(thread_call_t,uint64_t) {return true;}
static bool thread_call_enter(thread_call_t) {return true;}
using Display13RegisterRead=uint32_t (*)(void *,uint64_t);
using Display13RegisterWrite=void (*)(void *,uint64_t,uint32_t);
struct {void *access;} display13FBPower;
static bool display13BootLinear;static uint32_t display13BootFirmwareStride,display13BootAgain,display13BootTiledControl;
static thread_call_t display13BootPlaneCall=&callObject;
static bool display13BootScreenOnPanel() {return display13BootFirmwareStride && display13BootFirmwareStride!=UINT32_MAX;}
static uint32_t display13BootHold,display13BootHoldRecord[8];
static uint32_t display13BootHoldDecision[8],holdPending=3,holdLatch=1;
static void display13BootHoldPipeA(uint32_t &pending,uint32_t &latch) {pending=holdPending;latch=holdLatch;}
// PRODUCTION_HOLD
// PRODUCTION_LATCH
// The latch's reader before the hold was known to it: the boot plane's control only.
struct BootPlaneIO {
	LatchIO &hw;
	bool readable(uint32_t reg) {return hw.readable(reg);}
	uint32_t read(uint32_t reg) {const auto v=hw.read(reg);return reg==0x70180 ? display13BootPlaneLatchControl(v) : v;}
	void write(uint32_t reg,uint32_t value) {hw.write(reg,value);}
	uint64_t nativeClockHz() {return hw.nativeClockHz();}
	uint64_t nowUs() {return hw.nowUs();}
	void delayUs(unsigned us) {hw.delayUs(us);}
};
struct HeldIO {
	LatchIO &hw;
	bool readable(uint32_t reg) {return hw.readable(reg);}
	uint32_t read(uint32_t reg) {return display13LatchRegister(reg,hw.read(reg));}
	void write(uint32_t reg,uint32_t value) {hw.write(reg,value);}
	uint64_t nativeClockHz() {return hw.nativeClockHz();}
	uint64_t nowUs() {return hw.nowUs();}
	void delayUs(unsigned us) {hw.delayUs(us);}
};
static void writeRaw(void *,uint64_t,uint32_t) {}
int main() {
	const auto latency=decodeLatency(0x63503300,0x00909090,30);
	auto yp=plan(1920,2200,148500000,642,latency,true,true,1080);
	assert(yp.status==Display13WM::Status::Complete && yp.yTiled);
	int access;display13FBPower.access=&access;
	// The hold as display13BootHoldBegin leaves it: hardware linear on the base memory, WindowServer's Y surface kept aside.
	const auto start=[&](LatchIO &hw) {
		hw.regs[0x70180]=0x94000008;hw.regs[0x70188]=0x78;hw.regs[0x7019C]=0;hw.regs[0x701AC]=0;hw.oldSurface=true;
		display13BootLinear=true;display13BootFirmwareStride=0x78;display13BootTiledControl=0x94001008;
		display13BootHoldAccess=&access;display13BootHoldWriter=writeRaw;display13BootHoldHardware=0x94000008;
		display13BootHoldControl=0x94001008;display13BootHoldStride=0x3c;display13BootHoldSurface=hw.surface;display13BootHoldBase=0;
		display13BootHold=1;
	};
	// Read directly, the latch finds the base memory where the trigger queued WindowServer's surface: the readback fault that
	// stopped every later watermark program and left the external display dark.
	LatchIO direct(yp);start(direct);BootPlaneIO plain {direct};
	auto failed=latch(plain,direct.snapshot(yp));
	assert(failed.status==Display13WM::Status::Readback && failed.lastReg==0x7019C && failed.expected==direct.surface && !failed.observed);
	// Through the production reader the latch sees what the framebuffer wrote, and completes.
	LatchIO held(yp);start(held);HeldIO io {held};
	const auto proof=latch(io,held.snapshot(yp));
	assert(proof.status==Display13WM::Status::Complete && proof.frameAfter==proof.frameBefore+1);
	// Any other failure of pipe A during the hold waits for the next flush; the external display's pipe B, or pipe A after the
	// hold, faults as before.
	Display13WM::Latch r;r.status=Display13WM::Status::Readback;r.check=Display13WM::LatchCheck::Registers;
	assert(display13LatchHeldByBootHold(0,r) && r.status==Display13WM::Status::Unavailable && r.check==Display13WM::LatchCheck::AwaitingFlip);
	r.status=Display13WM::Status::CommitTimeout;assert(!display13LatchHeldByBootHold(1,r) && r.status==Display13WM::Status::CommitTimeout);
	r.status=Display13WM::Status::Complete;assert(!display13LatchHeldByBootHold(0,r) && r.status==Display13WM::Status::Complete);
	display13BootHold=2;r.status=Display13WM::Status::Readback;assert(!display13LatchHeldByBootHold(0,r) && r.status==Display13WM::Status::Readback);
	// After the hold the reader is the boot plane's again.
	assert(display13LatchRegister(0x7019C,0)==0 && display13LatchRegister(0x70180,0x94000008)==0x94001008);
	display13BootLinear=false;assert(display13LatchRegister(0x70180,0x94000008)==0x94000008);
	puts("PASS external display at boot during the boot screen hold: watermark latch completes through the framebuffer's values, no owner fault");
}
