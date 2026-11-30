#include "kern_display13_fb_irq.hpp"
#include "kern_display13_fb_memory.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <initializer_list>
// The production rule that keeps a USB-C display's plane off until WindowServer draws there, before and after the plane is
// learned from its first update. Only the decision is exercised: no register write, thread call or registry here.
struct IOService {alignas(8) uint8_t bytes[0x5000] {};};
typedef void *thread_call_t;
static int watchObject;static thread_call_t display13OtherWatchCall=&watchObject;
static unsigned delayedCalls;
constexpr uint32_t kSecondScale=1000000000U;
static void clock_interval_to_deadline(uint32_t,uint32_t,uint64_t *deadline) {*deadline=1;}
static bool thread_call_enter_delayed(thread_call_t,uint64_t) {++delayedCalls;return true;}
struct Pipe {IOService *memoryFramebuffer {};};
struct Power {void *access {};Pipe pipe[3];} display13FBPower;
static uint32_t display13BootFirmwareStride;
static bool display13BootScreenOnPanel() {return display13BootFirmwareStride && display13BootFirmwareStride!=UINT32_MAX;}
static void *display13OtherPlane[3];
static bool display13OtherOff[3];
static uint32_t display13OtherRecord[3][3];
static bool display13LGBootBlackOff;
static unsigned notes[5];
static void display13LGBlackNote(unsigned,unsigned what) {++notes[what];}
// PRODUCTION_ON_BASE
// PRODUCTION_HARDWARE_ON_BASE
// PRODUCTION_PLANE_CONTROL
static uint32_t registers[0x80000/4];
static uint32_t readRegister(void *,uint64_t reg) {return registers[reg/4];}
template<class T> static void put(void *object,unsigned at,T value) {memcpy(static_cast<uint8_t *>(object)+at,&value,sizeof(value));}
int main() {
 IOService panel,external;int access;display13FBPower.access=&access;
 display13FBPower.pipe[0].memoryFramebuffer=&panel;display13FBPower.pipe[1].memoryFramebuffer=&external;
 put(&external,0x4330,0x04195000U);
 const uint32_t enable=0x94001008U,wellsB=0x1007U; // PW1, PW2 and pipe B's well
 // Before the first update: the hardware surface decides.
 for(bool panelBoot:{false,true}) {
  display13BootFirmwareStride=panelBoot ? 0x78 : 0;
  registers[0x45404/4]=wellsB;
  registers[0x7119C/4]=0; // the panel's boot screen
  memset(display13OtherRecord,0,sizeof(display13OtherRecord));memset(display13OtherOff,0,sizeof(display13OtherOff));
  assert(display13OtherPlaneControl(&access,0,enable,readRegister)==(panelBoot ? enable&~0x80000000U : enable));
  assert(display13OtherRecord[0][0]==unsigned(panelBoot) && display13OtherOff[0]==panelBoot);
  // The modeset has pointed the plane at its framebuffer's own memory: off, whoever booted the firmware screen.
  registers[0x7119C/4]=0x04195000U;display13OtherOff[0]=false;
  assert(display13OtherPlaneControl(&access,0,enable,readRegister)==(enable&~0x80000000U) && display13OtherOff[0]);
  // WindowServer's surface: on.
  registers[0x7119C/4]=0x43500000U;display13OtherOff[0]=false;
  assert(display13OtherPlaneControl(&access,0,enable,readRegister)==enable && !display13OtherOff[0]);
  // Pipe B's well off: the registers are not read as a surface.
  registers[0x45404/4]=0x3U;registers[0x7119C/4]=0x04195000U;
  assert(display13OtherPlaneControl(&access,0,enable,readRegister)==enable);
  // A disable passes and ends the wait.
  registers[0x45404/4]=wellsB;display13OtherOff[0]=true;
  assert(display13OtherPlaneControl(&access,0,enable&~0x80000000U,readRegister)==(enable&~0x80000000U) && !display13OtherOff[0]);
 }
 // Another register access, an unknown framebuffer or pipe D: no decision from the hardware.
 int other;registers[0x7119C/4]=0x04195000U;
 assert(display13OtherPlaneControl(&other,0,enable,readRegister)==enable);
 display13FBPower.pipe[1].memoryFramebuffer=nullptr;
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==enable);
 display13FBPower.pipe[1].memoryFramebuffer=&external;
 assert(display13OtherPlaneControl(&access,2,enable,readRegister)==enable);
 // After the first update the learned plane decides: its own memory off, WindowServer's surface on.
 alignas(8) uint8_t plane[0x200] {};put(plane,0x68,static_cast<void *>(&external));
 display13OtherPlane[0]=plane;put(plane,0x120,0x04195000U);registers[0x7119C/4]=0x43500000U;
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==(enable&~0x80000000U));
 put(plane,0x120,0x43500000U);
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==enable);
 assert(delayedCalls);
 // The watch is armed when the plane goes off, not again while it stays off.
 display13OtherPlane[0]=nullptr;registers[0x45404/4]=wellsB;registers[0x7119C/4]=0x04195000U;display13OtherOff[0]=false;
 const auto calls=delayedCalls;
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==(enable&~0x80000000U) && delayedCalls==calls+1);
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==(enable&~0x80000000U) && delayedCalls==calls+1);
 assert(notes[4]>=2);
 // A disable ends the wait and is noted.
 const auto disables=notes[3];
 assert(display13OtherPlaneControl(&access,0,enable&~0x80000000U,readRegister)==(enable&~0x80000000U) && notes[3]==disables+1);
 // -wex-no-lg-boot-black: a plane not yet learned stays on, a learned plane on its own memory still goes off.
 display13LGBootBlackOff=true;display13OtherOff[0]=false;
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==enable && !display13OtherOff[0]);
 display13OtherPlane[0]=plane;put(plane,0x120,0x04195000U);
 assert(display13OtherPlaneControl(&access,0,enable,readRegister)==(enable&~0x80000000U));
 display13LGBootBlackOff=false;
 puts("PASS USB-C plane black until WindowServer draws: boot screen 0, its framebuffer's own memory before and after the first update, real surfaces, unpowered and foreign access");
}
