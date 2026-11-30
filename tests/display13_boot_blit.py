#!/usr/bin/env python3
"""Compose the production rule that reads WindowServer's first 2D copy from the panel's framebuffer as linear."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()
code=r'''
#include "kern_display13_fb_memory.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
template<class T,size_t N> constexpr size_t arrsize(const T (&)[N]) {return N;}
static uint64_t mach_absolute_time() {return 5000000000ULL;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns) {*ns=t;}
struct Pipe {void *memoryFramebuffer {};};
struct {Pipe pipe[3];} display13FBPower;
static bool display13TraceEnabled,display13BootBlitLinearOn=true;
static uint64_t display13BootFirstFrameTime;
static uint32_t display13BootFirmwareStride=0x78,display13BootBlitRecord[6];
static bool display13BootScreenOnPanel() {return display13BootFirmwareStride && display13BootFirmwareStride!=UINT32_MAX;}
static void *display13BootFBResources[4];
static unsigned display13BootFBResourceNext;
'''+fn('static void display13BootFBResourceNote(void *pipe,uint32_t index,void *resource) {')+'\n'+ \
 fn('static bool display13BootBlitPrepare(void *source,uint32_t (&saved)[6]) {')+'\n'+ \
 fn('static void display13BootBlitRestore(void *source,const uint32_t (&saved)[6]) {')+r'''
template<class T> static void put(void *o,unsigned at,T v) {memcpy(static_cast<uint8_t *>(o)+at,&v,sizeof(v));}
template<class T> static T get(const void *o,unsigned at) {T v;memcpy(&v,static_cast<const uint8_t *>(o)+at,sizeof(v));return v;}
alignas(8) static uint8_t fb[0x5000],pipe[0x1300],source[0x200],other[0x200];
static void describeY(uint8_t *r) {
	put(r,0x108,0x88000000U);put(r,0x188,60U);put(r,0x194,3U);put(r,0x1bc,7U);put(r,0x1c0,9U);r[0x1ca]=0x10;
	put(r,0xd8,uint8_t(4));put(r,0xb8,uint64_t(7680));
}
int main() {
	display13FBPower.pipe[0].memoryFramebuffer=fb;put(fb,0x4330,0U);put(pipe,0x98,static_cast<void *>(fb));put(pipe,0x12d0,uint64_t(0));
	describeY(source);describeY(other);
	// A framebuffer resource of the panel's base memory, whatever its index, is known; a foreign pipe's is not.
	display13BootFBResourceNote(pipe,1,source);
	alignas(8) uint8_t foreign[0x1300] {};put(foreign,0x98,static_cast<void *>(other));display13BootFBResourceNote(foreign,0,other);
	uint32_t saved[6] {};
	assert(display13BootBlitPrepare(source,saved));
	assert(get<uint32_t>(source,0x194)==0 && get<uint32_t>(source,0x188)==15 && get<uint32_t>(source,0x108)==0x80000000U);
	assert(!get<uint32_t>(source,0x1bc) && !get<uint32_t>(source,0x1c0) && (source[0x1ca]&8));
	display13BootBlitRestore(source,saved);
	assert(get<uint32_t>(source,0x194)==3 && get<uint32_t>(source,0x188)==60 && get<uint32_t>(source,0x108)==0x88000000U);
	assert(get<uint32_t>(source,0x1bc)==7 && get<uint32_t>(source,0x1c0)==9 && source[0x1ca]==0x10);
	assert(display13BootBlitRecord[3]==1 && display13BootBlitRecord[4]==5000);
	// Not a framebuffer resource of the panel's base memory: untouched.
	assert(!display13BootBlitPrepare(other,saved) && get<uint32_t>(other,0x194)==3);
	// Another pitch or depth, or a linear description already: untouched.
	put(source,0xb8,uint64_t(8192));assert(!display13BootBlitPrepare(source,saved));put(source,0xb8,uint64_t(7680));
	put(source,0x194,0U);assert(!display13BootBlitPrepare(source,saved));put(source,0x194,3U);
	// After the first real frame, without a boot screen on the panel or switched off: untouched.
	display13BootFirstFrameTime=1;assert(!display13BootBlitPrepare(source,saved));display13BootFirstFrameTime=0;
	display13BootFirmwareStride=0;assert(!display13BootBlitPrepare(source,saved));display13BootFirmwareStride=0x78;
	display13BootBlitLinearOn=false;assert(!display13BootBlitPrepare(source,saved));display13BootBlitLinearOn=true;
	assert(get<uint32_t>(source,0x194)==3 && display13BootBlitRecord[1]==2 && display13BootBlitRecord[2]==2);
	puts("PASS WindowServer's first copy from the panel's framebuffer read linear: known resources, boot window, geometry, restored after");
}
'''
with tempfile.TemporaryDirectory(prefix='boot-blit-') as d:
 p=Path(d);(p/'test.cpp').write_text(code)
 subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I'+str(r/'WhateverXe'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
