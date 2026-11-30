#!/usr/bin/env python3
"""Compose the production rule that keeps pipe A's cursor off while the panel's black holds the primary off."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
start=s.index('static bool display13CursorBlackOff,display13PrimaryBlack,display13CursorHeldOn;')
end=s.index('\n}\n',s.index('template<class Read,class Write> static void display13CursorRelease('))+3
code=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <map>
static bool display13PlaneOff;
'''+s[start:end]+r'''
static std::map<uint32_t,uint32_t> regs;static unsigned writes;
static uint32_t rd(uint32_t r) {return regs[r];}
static void wr(uint32_t r,uint32_t v) {regs[r]=v;++writes;}
int main() {
	// No black: the cursor passes.
	assert(display13CursorWhileBlack(0x10000027)==0x10000027);
	// Black on: an enable is kept aside and written off, a later disable ends the wait.
	display13PrimaryBlack=true;
	assert(display13CursorWhileBlack(0x10000027)==0x10000000 && display13CursorHeldOn && display13CursorHeld==0x10000027);
	assert(display13CursorWhileBlack(0x10000000)==0x10000000 && !display13CursorHeldOn && display13CursorBlackRecord[1]==1);
	// Kept aside again, then the primary's update writes it back, armed by the base, and ends the black.
	assert(display13CursorWhileBlack(0x10000027)==0x10000000);
	regs[0x70084]=0x04040000;writes=0;
	display13CursorRelease(rd,wr,2);
	assert(regs[0x70080]==0x10000027 && regs[0x70084]==0x04040000 && writes==2 && !display13PrimaryBlack && display13CursorBlackRecord[2]==1);
	assert(display13CursorWhileBlack(0x10000027)==0x10000027);
	// Nothing kept: the release only ends the black.
	display13PrimaryBlack=true;writes=0;display13CursorRelease(rd,wr,3);assert(!writes && !display13PrimaryBlack);
	// The watch writes it back too.
	display13PrimaryBlack=true;assert(display13CursorWhileBlack(0x10000027)==0x10000000);
	display13CursorRelease(rd,wr,3);assert(regs[0x70080]==0x10000027 && display13CursorBlackRecord[3]==1);
	// -wex-no-cursor-black: the cursor always passes.
	display13CursorBlackOff=true;display13PrimaryBlack=true;assert(display13CursorWhileBlack(0x10000027)==0x10000027);
	assert(display13CursorBlackRecord[0]==3);
	puts("PASS pipe A's cursor off while the panel's primary is black: kept aside, disable passes, written back armed by update or watch");
}
'''
with tempfile.TemporaryDirectory(prefix='cursor-black-') as d:
 p=Path(d);(p/'test.cpp').write_text(code)
 subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
