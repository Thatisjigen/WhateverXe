// CoreDisplay's deep matching mode on a built-in display. get_display_device_info decides for each display device
// whether CoreDisplay may build a deep matching mode for it, 10 bits per component: its force8BPC flag, bit 21 of the
// device's flags, makes _CGXCreateDeepMatchingMode return at once. The flag starts set only while no display
// configuration has been stored; on an Intel mobile system of Broadwell or later the CPU then clears it ("AVX512IFMA"
// in machdep.cpu.leaf7_features for a built-in display, "SGX" or "AVX512IFMA" for an external one), and it is forced on
// for GPU type 8, on a Skylake MacBook (by model) and for a display without an accelerator. Once WindowServer has stored
// a configuration, every display may go deep, the built-in panel included. With EDR on, CoreDisplay takes the panel
// into that mode at login and at every lock, and on a panel that declares no HDR the framebuffers made again at the new
// depth flash.
// Here a built-in display (bit 11 of IODisplayConnectFlags, which the function has already read) sets force8BPC as a
// Skylake MacBook does: the model check, which concerns no machine this kext drives, becomes the check of that bit.
// External displays keep their deep modes; the GPU type and accelerator checks are unchanged.
// The page is matched by its offset in the main file of the dyld shared cache, the replaced instructions and its
// complete SHA-256: CoreDisplay of macOS 26.7.3 (25G342). After an update the page is another and nothing changes.
#pragma once
#include "kern_uhd770_page.hpp"
namespace CoreDisplayPanelDepth {
constexpr size_t PageSize=4096;
constexpr uint64_t FileOffset=0x53eb000;
// get_display_device_info: after "callq *0x200(%rax); cmpl $0x8,%eax; je" to force8BPC, the Skylake MacBook check.
constexpr unsigned Site=0x567;
static const uint8_t ReferenceSHA256[][32]{{0x81,0x4a,0xb3,0xa2,0x90,0x64,0x6a,0x35,0xf2,0xbb,0xf0,0xcb,0xae,0x42,0xda,0x75,0x68,0x8f,0xcc,0x95,0xc8,0xee,0xc1,0xe4,0x62,0x22,0x04,0x63,0x27,0x08,0x3e,0xa0}};
static const uint8_t Native[]{
 0x48,0x83,0x3d,0x11,0xd4,0x6e,0x3e,0xff,           // cmpq  $-0x1,isSkylakeMacBook's once(%rip)
 0x0f,0x85,0x76,0x09,0x00,0x00,                     // jne   its dispatch_once, which comes back to the next line
 0x80,0x3d,0xfc,0xd3,0x6e,0x3e,0x00,                // cmpb  $0x0,isSkylakeMacBook's result(%rip)
 0x75,0x14};                                        // jne   0x592: movb $0x1,%r14b, force8BPC
static const uint8_t Corrected[]{
 0x0f,0xba,0xa5,0x54,0xff,0xff,0xff,0x0b,           // btl   $0xb,-0xac(%rbp): IODisplayConnectFlags, built-in
 0x72,0x21,                                         // jb    0x592: force8BPC
 0xeb,0x0b,                                         // jmp   0x57e: the accelerator check, as before
 0x0f,0x1f,0x44,0x00,0x00,0x66,0x0f,0x1f,0x44,0x00,0x00}; // nopl, nopw: the rest of the old check
static_assert(sizeof(Native)==sizeof(Corrected),"the same instructions are replaced");
inline bool matches(const void *data,size_t size,uint64_t offset,bool validated,bool tainted) {
 if(!data || size!=PageSize || offset!=FileOffset || !validated || tainted)return false;
 if(memcmp(static_cast<const uint8_t *>(data)+Site,Native,sizeof(Native)))return false;
 for(const auto &digest:ReferenceSHA256)if(UHD770Page::matches(data,size,digest))return true;
 return false;
}
inline void apply(void *data) {memcpy(static_cast<uint8_t *>(data)+Site,Corrected,sizeof(Corrected));}
}
