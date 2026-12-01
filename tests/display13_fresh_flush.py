#!/usr/bin/env python3
"""Surfaces allocated again at a known address (WindowServer's framebuffers when the panel's depth changes at lock and unlock).
Compose the production write-back tokens with the production scanout write-back over a modeled GGTT, the production first-flip
record of the scanout coherence, the framebuffer addresses and the mapRange calls into them, the optional write-back of natively
displayable framebuffers made again, the first flip's wait taken by the accelerator's transaction before the framebuffer holds
the double buffer; check from the source how the tokens are produced and consumed and where the transaction takes the wait."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()
def line(start):i=s.index(start);return s[i:s.index('\n',i)+1]
tokens=s[s.index('struct Display13ScanoutSeen {'):s.index('static void display13ScanoutFlush(const void *plane) {')]
ring=line('static void *scanoutRing[16];')+line('static volatile uint32_t scanoutNext;')
code=r'''
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
template <typename T,size_t N> constexpr size_t arrsize(const T (&)[N]) {return N;}
namespace Display13FBMemory {
template<class T> T field(const void *p,size_t off) {T v;memcpy(&v,static_cast<const uint8_t *>(p)+off,sizeof(v));return v;}
}
struct Map {uint8_t *base;uint64_t getLength() const {return 0x1000000;} uintptr_t getVirtualAddress() const {return reinterpret_cast<uintptr_t>(base);}};
static struct {Map *map;} display13FBPower;
static int display13ScanoutFlushOn=1,display13ScanoutNative,display13ScanoutFirstDelayMs;static bool atInterrupt;
static std::vector<unsigned> delays;
static void IODelay(unsigned us) {delays.push_back(us);}
static uintptr_t thisThread=0x1000;
static void *current_thread() {return reinterpret_cast<void *>(thisThread);}
static uint64_t now;
static uint64_t mach_absolute_time() {return now;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns) {*ns=t;}
static uint64_t display13ScanoutFlushRecord[6],display13ScanoutFlushLastMs;
static uint64_t display13NowMs() {return now/1000000;}
static std::vector<uint64_t> flushed;
static void flushPhys(uint64_t pa,uint32_t n) {assert(n==4096);flushed.push_back(pa);}
static int validPage(uint32_t) {return 1;}
static int interrupt() {return atInterrupt;}
static uintptr_t display13FlushPhys=reinterpret_cast<uintptr_t>(flushPhys),display13ValidPage=reinterpret_cast<uintptr_t>(validPage),
	display13AtInterrupt=reinterpret_cast<uintptr_t>(interrupt);
'''+tokens+fn('static void display13ScanoutFlush(const void *plane) {')+r'''
typedef unsigned long clock_sec_t;typedef unsigned clock_usec_t;
static void clock_get_calendar_microtime(clock_sec_t *sec,clock_usec_t *usec) {*sec=1800000000;*usec=0;}
static unsigned allocated;
static void *IOMalloc(size_t n) {++allocated;return malloc(n);}
static void IOFree(void *p,size_t) {--allocated;free(p);}
struct OSSerialize {};
static std::vector<uint64_t> published;
struct OSData {
	static OSData *withBytes(const void *p,unsigned n) {
		published.assign(static_cast<const uint64_t *>(p),static_cast<const uint64_t *>(p)+n/8);return new OSData;
	}
	bool serialize(OSSerialize *) {return true;}
	void release() {delete this;}
};
static void *(*scanoutGetStorage)(void *);
static void *sameStorage(void *resource) {return resource;}
'''+ring+fn('static bool scanoutRecord(void *resource) {')+'\n'+fn('static bool scanoutKnown(const void *storage) {')+'\n'+ \
	line('static uintptr_t scanoutMapVtable;')+fn('static bool scanoutPlaneRange(void *pipe,void *resource,uint64_t &address,uint64_t &length) {')+r'''
enum {kSecondScale=1000000000};
static void clock_interval_to_absolutetime_interval(uint32_t n,uint32_t scale,uint64_t *t) {*t=uint64_t(n)*scale;}
static uint8_t plane[0x200];
static void flip(uint32_t surface) {
	const uint32_t control=0x94001000,stride=0x3c,size=(1079U<<16)|1919U;
	memcpy(plane+0x100,&control,4);memcpy(plane+0x118,&stride,4);memcpy(plane+0x11C,&size,4);memcpy(plane+0x120,&surface,4);
	display13ScanoutFlush(plane);
}
int main() {
	// A 1920x1080 Y-tiled surface: 60 units of 128 bytes a row, rows rounded to 32, 2040 pages, each mapped and valid.
	static Map map {static_cast<uint8_t *>(calloc(0x1000000,1))};display13FBPower.map=&map;
	for(uint32_t va:{0x40c00000U,0x41400000U})for(uint32_t i=0;i<2040;++i) {
		const uint64_t entry=(uint64_t(va>>12)+i)<<12|1;memcpy(map.base+0x800000+((va>>12)+i)*8,&entry,8);
	}
	auto &rec=display13ScanoutFlushRecord;auto &fresh=display13ScanoutFreshRecord;
	flip(0x40c00000);assert(rec[0]==1 && rec[1]==2040 && !rec[2] && flushed.size()==2040 && flushed[0]==0x40c00000ULL && !fresh[0]);
	flip(0x40c00000);assert(rec[0]==1 && flushed.size()==2040);
	// A first flip at a known address leaves a token: the next update writes that address back again, once.
	display13ScanoutFreshNote();flip(0x40c00000);assert(rec[0]==2 && fresh[0]==1 && !display13ScanoutFlushFresh);
	flip(0x40c00000);assert(rec[0]==2);
	// At most four tokens; an update at interrupt or with the write-back off leaves them for the next one.
	for(unsigned i=0;i<6;++i)display13ScanoutFreshNote();
	assert(display13ScanoutFlushFresh==4);
	atInterrupt=true;flip(0x40c00000);assert(rec[0]==2 && display13ScanoutFlushFresh==4);atInterrupt=false;
	display13ScanoutFlushOn=0;flip(0x40c00000);assert(rec[0]==2 && display13ScanoutFlushFresh==4);display13ScanoutFlushOn=1;
	// A new address is written back as before and takes a pending token with it.
	now=5000000000ULL;flip(0x41400000);assert(rec[0]==3 && display13ScanoutFlushFresh==3 && fresh[0]==2 && fresh[1]==5000);
	flip(0x40c00000);flip(0x40c00000);flip(0x40c00000);flip(0x40c00000);
	assert(rec[0]==6 && !display13ScanoutFlushFresh && fresh[0]==5 && !display13ScanoutFreshTake());
	// The same address over other pages is another surface: written back once more, counted apart.
	auto remap=[&](uint32_t va,uint32_t page,uint64_t pa) {const uint64_t entry=pa<<12|1;memcpy(map.base+0x800000+((va>>12)+page)*8,&entry,8);};
	const auto flushes=rec[0];remap(0x40c00000,0,0x500000);flip(0x40c00000);
	assert(rec[0]==flushes+1 && display13ScanoutRemapRecord[0]==1 && fresh[0]==5);
	flip(0x40c00000);assert(rec[0]==flushes+1);
	remap(0x40c00000,2039,0x600000);flip(0x40c00000);assert(rec[0]==flushes+2 && display13ScanoutRemapRecord[0]==2);
	remap(0x40c00000,1000,0x700000);flip(0x40c00000);assert(rec[0]==flushes+2);
	// A primary update inside a flip of a natively displayable surface is skipped, tokens and all; another thread's flip is not.
	const auto before=rec[0];const auto tokens=display13ScanoutFlushFresh;
	display13ScanoutTransactions[2]={thisThread,true};display13ScanoutFreshNote();
	flip(0x41400000+0x1000);assert(rec[0]==before && display13ScanoutNativeSkipped==1 && display13ScanoutFlushFresh==tokens+1);
	thisThread=0x2000;flip(0x41400000+0x1000);assert(rec[0]==before+1 && display13ScanoutNativeSkipped==1);thisThread=0x1000;
	display13ScanoutTransactions[2]={thisThread,false};flip(0x41400000+0x2000);assert(rec[0]==before+2 && display13ScanoutNativeSkipped==1);
	display13ScanoutTransactions[2]={};while(display13ScanoutFreshTake()) {}
	// The native mode, on by default: a natively displayable flip is written back at its first flip on pages not seen at its address,
	// a new address included; the same pages again are not, and no token is spent.
	display13ScanoutNative=1;display13ScanoutTransactions[2]={thisThread,true};display13ScanoutFreshNote();
	const auto nativeBefore=rec[0],skippedBefore=display13ScanoutNativeSkipped;
	flip(0x41d00000);assert(rec[0]==nativeBefore+1 && display13ScanoutNativeWritten==1 && display13ScanoutFlushFresh==1);
	flip(0x41d00000);assert(rec[0]==nativeBefore+1 && display13ScanoutNativeSkipped==skippedBefore+1);
	remap(0x41d00000,0,0x800000);flip(0x41d00000);
	assert(rec[0]==nativeBefore+2 && display13ScanoutNativeWritten==2 && display13ScanoutFlushFresh==1 && display13ScanoutRemapRecord[0]==3);
	flip(0x41d00000);assert(rec[0]==nativeBefore+2 && display13ScanoutNativeWritten==2);
	display13ScanoutNative=0;remap(0x41d00000,0,0x900000);flip(0x41d00000);assert(rec[0]==nativeBefore+2);
	display13ScanoutNative=0;display13ScanoutTransactions[2]={};while(display13ScanoutFreshTake()) {}
	puts("PASS native write-back: mode 0 skips; mode 1 at the first flip on new pages, a new address too, no token spent");

	// The first flip's wait: the first update to an address on pages not seen there waits, natively displayable or not,
	// at most 50 ms; the same address on the same pages does not.
	display13ScanoutTransactions[2]={thisThread,true};display13ScanoutFirstDelayMs=20;delays.clear();
	flip(0x43000000);flip(0x43000000);assert(delays.size()==1 && delays[0]==20000 && display13ScanoutDelayed==1);
	remap(0x43000000,0,0xa00000);flip(0x43000000);assert(delays.size()==2 && display13ScanoutDelayed==2);
	display13ScanoutFirstDelayMs=200;remap(0x43000000,0,0xb00000);flip(0x43000000);assert(delays.size()==3 && delays[2]==50000);
	display13ScanoutFirstDelayMs=0;remap(0x43000000,0,0xc00000);flip(0x43000000);assert(delays.size()==3);
	// At most 8 natively displayable first flips a second get the wait and the write-back.
	now=6500000000ULL;display13ScanoutNative=1;display13ScanoutFirstDelayMs=10;delays.clear();
	const auto written=display13ScanoutNativeWritten;
	for(uint32_t k=0;k<9;++k)flip(0x44000000+k*0x1000000);
	assert(delays.size()==8 && display13ScanoutNativeWritten==written+8 && display13ScanoutNativeLimited==1);
	now=7500000000ULL;flip(0x4d000000);assert(delays.size()==9 && display13ScanoutNativeWritten==written+9);
	now=5000000000ULL;display13ScanoutNative=0;display13ScanoutFirstDelayMs=0;
	display13ScanoutTransactions[2]={};
	puts("PASS first delay: the first update to an address on new pages waits, at most 50 ms, never with the switch at 0, at most 8 native ones a second");
	// The wait taken by the accelerator's transaction, before the framebuffer holds the double buffer: its primary plane update
	// writes back without waiting again; a natively displayable first flip refused by the per-second allowance neither waits nor
	// is written back; a storage the system does not mark displayable waits without the allowance; nothing at interrupt, with
	// the write-back off or without a delay.
	now=9500000000ULL;display13ScanoutNative=1;display13ScanoutFirstDelayMs=30;delays.clear();
	const auto writtenEarly=display13ScanoutNativeWritten,delayedBefore=display13ScanoutDelayed;
	Display13ScanoutTransaction waited {thisThread,true,0};display13ScanoutFirstWait(waited);
	assert(waited.early==1 && delays.size()==1 && delays[0]==30000 && display13ScanoutDelayedEarly==1 && display13ScanoutDelayed==delayedBefore+1);
	display13ScanoutTransactions[2]=waited;flip(0x51000000);
	assert(delays.size()==1 && display13ScanoutNativeWritten==writtenEarly+1 && display13ScanoutDelayed==delayedBefore+1);
	for(unsigned k=0;k<7;++k)assert(display13ScanoutNativeTake());
	const auto limitedBefore=display13ScanoutNativeLimited,skippedEarly=display13ScanoutNativeSkipped;
	Display13ScanoutTransaction refused {thisThread,true,0};display13ScanoutFirstWait(refused);
	assert(refused.early==2 && delays.size()==1 && display13ScanoutNativeLimited==limitedBefore+1);
	display13ScanoutTransactions[2]=refused;flip(0x52000000);
	assert(delays.size()==1 && display13ScanoutNativeWritten==writtenEarly+1 && display13ScanoutNativeSkipped==skippedEarly+1 &&
		display13ScanoutNativeLimited==limitedBefore+1);
	const auto flushesPlain=rec[0];
	Display13ScanoutTransaction plain {thisThread,false,0};display13ScanoutFirstWait(plain);
	assert(plain.early==1 && delays.size()==2 && display13ScanoutDelayedEarly==2);
	display13ScanoutTransactions[2]=plain;flip(0x53000000);assert(delays.size()==2 && rec[0]==flushesPlain+1);
	Display13ScanoutTransaction idle {thisThread,true,0};
	atInterrupt=true;display13ScanoutFirstWait(idle);atInterrupt=false;
	display13ScanoutFlushOn=0;display13ScanoutFirstWait(idle);display13ScanoutFlushOn=1;
	display13ScanoutFirstDelayMs=0;display13ScanoutFirstWait(idle);
	assert(!idle.early && delays.size()==2 && display13ScanoutDelayedEarly==2 && display13ScanoutNativeLimited==limitedBefore+1);
	now=5000000000ULL;display13ScanoutNative=0;display13ScanoutTransactions[2]={};delays.clear();
	puts("PASS early wait: a transaction waits before the double buffer is held and its plane update writes back without waiting again; refused by the allowance, neither");
	// The write-back the transaction takes after its wait, over the GGTT range it hands to the framebuffer: the plane update at that
	// address only records it; another address, or fewer pages written than the plane scans, is written back again inside;
	// nothing without the wait, for a natively displayable surface outside mode 1, or over a range that is not a whole surface.
	for(uint32_t i=0;i<2040;++i) {
		const uint64_t entry=(uint64_t(0x54000000U>>12)+i)<<12|1;memcpy(map.base+0x800000+((0x54000000U>>12)+i)*8,&entry,8);
	}
	now=10500000000ULL;display13ScanoutNative=1;display13ScanoutFirstDelayMs=30;delays.clear();flushed.clear();
	const auto flushesEarly=rec[0],nativeEarly=display13ScanoutNativeWritten;
	Display13ScanoutTransaction full {thisThread,true,0,0,0};display13ScanoutFirstWait(full);
	display13ScanoutFirstWriteBack(full,0x54000000,2040*4096);
	assert(full.early==3 && full.surface==0x54000000 && full.written==2040 && flushed.size()==2040 && rec[0]==flushesEarly+1 &&
		display13ScanoutWrittenEarly==1);
	display13ScanoutTransactions[2]=full;flip(0x54000000);
	assert(delays.size()==1 && flushed.size()==2040 && rec[0]==flushesEarly+1 && display13ScanoutNativeWritten==nativeEarly+1 &&
		!display13ScanoutEarlyRedone);
	flip(0x54000000);assert(flushed.size()==2040 && rec[0]==flushesEarly+1);
	Display13ScanoutTransaction moved {thisThread,true,0,0,0};display13ScanoutFirstWait(moved);
	display13ScanoutFirstWriteBack(moved,0x54000000,2040*4096);flushed.clear();
	display13ScanoutTransactions[2]=moved;flip(0x55000000);
	assert(delays.size()==2 && display13ScanoutEarlyRedone==1 && rec[0]==flushesEarly+3 && display13ScanoutWrittenEarly==2);
	Display13ScanoutTransaction part {thisThread,true,0,0,0};display13ScanoutFirstWait(part);
	display13ScanoutFirstWriteBack(part,0x56000000,2040*4096);assert(part.early==3 && !part.written);
	display13ScanoutTransactions[2]=part;flip(0x56000000);assert(display13ScanoutEarlyRedone==2 && rec[0]==flushesEarly+5);
	const auto writtenEarlyBefore=display13ScanoutWrittenEarly;
	Display13ScanoutTransaction unwaited {thisThread,true,0,0,0},refusedWait {thisThread,true,2,0,0},odd {thisThread,false,1,0,0};
	display13ScanoutFirstWriteBack(unwaited,0x54000000,2040*4096);display13ScanoutFirstWriteBack(refusedWait,0x54000000,2040*4096);
	display13ScanoutNative=2;Display13ScanoutTransaction mode2 {thisThread,true,1,0,0};
	display13ScanoutFirstWriteBack(mode2,0x54000000,2040*4096);display13ScanoutNative=1;
	display13ScanoutFirstWriteBack(odd,0x54000800,2040*4096);display13ScanoutFirstWriteBack(odd,0x54000000,0);
	display13ScanoutFirstWriteBack(odd,0x54000000,8193ULL*4096);display13ScanoutFirstWriteBack(odd,0x1FFFFF000ULL,4096);
	assert(!unwaited.early && refusedWait.early==2 && mode2.early==1 && odd.early==1 && display13ScanoutWrittenEarly==writtenEarlyBefore);
	// A storage the system does not mark displayable is written back by its transaction whatever the mode.
	display13ScanoutNative=0;Display13ScanoutTransaction plainEarly {thisThread,false,1,0,0};
	display13ScanoutFirstWriteBack(plainEarly,0x54000000,2040*4096);assert(plainEarly.early==3 && plainEarly.written==2040);
	now=5000000000ULL;display13ScanoutNative=0;display13ScanoutFirstDelayMs=0;display13ScanoutTransactions[2]={};delays.clear();flushed.clear();
	puts("PASS early write-back: the transaction writes its range back after the wait and the plane update at that address only records it; elsewhere or short, written again inside");
	// At most eight tokens a second, whatever is spent meanwhile.
	now=6000000000ULL;for(unsigned i=0;i<8;++i) {display13ScanoutFreshNote();assert(display13ScanoutFreshTake());}
	display13ScanoutFreshNote();assert(!display13ScanoutFreshTake());
	now=7000000000ULL;display13ScanoutFreshNote();assert(display13ScanoutFreshTake() && !display13ScanoutFreshTake());
	puts("PASS fresh write-back: a token or other first or last pages rewrite a known address once, a natively displayable flip never; at most four tokens wait and eight a second");

	// The first flip of a storage the system does not mark displayable leaves a token; a known or displayable one does not.
	scanoutGetStorage=sameStorage;
	static uint8_t storage[20][0x200];storage[1][0x1CB]=8;
	assert(scanoutRecord(storage[0]) && !scanoutRecord(storage[0]) && !scanoutRecord(storage[1]) && scanoutNext==2);
	assert(scanoutKnown(storage[0]) && scanoutKnown(storage[1]) && !scanoutKnown(storage[2]));
	assert(!scanoutRecord(nullptr));
	for(unsigned i=2;i<17;++i)assert(scanoutRecord(storage[i]));
	assert(scanoutRecord(storage[0]) && scanoutNext==18);
	puts("PASS first flips: undeclared storages new to the ring of 16, displayable ones and repeats leave no token");
	// The range performTransaction hands to the framebuffer: the map at +0x40 of the resource, the rotation map at +0x238 for a pipe
	// turned 90° or 270° unless pipe+0x1296 bit 6, slot 0x128 for the address and 0x168 for the length, only with the map's vtable known.
	struct FakeMap {void **vtable;uint64_t va,len;};
	static void *mapSlots[0x30],*otherSlots[0x30];
	mapSlots[0x128/8]=reinterpret_cast<void *>(+[](void *m) -> uint64_t {return static_cast<FakeMap *>(m)->va;});
	mapSlots[0x168/8]=reinterpret_cast<void *>(+[](void *m) -> uint64_t {return static_cast<FakeMap *>(m)->len;});
	otherSlots[0x128/8]=mapSlots[0x128/8];otherSlots[0x168/8]=mapSlots[0x168/8];
	FakeMap upright {mapSlots,0x57000000,2040*4096},rotated {mapSlots,0x58000000,2040*4096},foreign {otherSlots,0x59000000,4096};
	static uint8_t pipeObject[0x1300],resourceObject[0x300];
	const auto put=[](uint8_t *at,const void *p) {memcpy(at,&p,sizeof(p));};
	uint64_t address=0,length=0;
	assert(!scanoutPlaneRange(pipeObject,resourceObject,address,length));
	scanoutMapVtable=reinterpret_cast<uintptr_t>(mapSlots);assert(!scanoutPlaneRange(pipeObject,resourceObject,address,length));
	put(resourceObject+0x40,&upright);
	assert(scanoutPlaneRange(pipeObject,resourceObject,address,length) && address==0x57000000 && length==2040*4096);
	put(resourceObject+0x238,&rotated);
	for(uint32_t transform:{3U,5U}) {
		const uint32_t value=transform<<4;memcpy(pipeObject+0x1290,&value,4);
		assert(scanoutPlaneRange(pipeObject,resourceObject,address,length) && address==0x58000000);
		pipeObject[0x1296]=0x40;assert(scanoutPlaneRange(pipeObject,resourceObject,address,length) && address==0x57000000);pipeObject[0x1296]=0;
	}
	const uint32_t turned=4U<<4;memcpy(pipeObject+0x1290,&turned,4);
	assert(scanoutPlaneRange(pipeObject,resourceObject,address,length) && address==0x57000000);
	put(resourceObject+0x40,&foreign);assert(!scanoutPlaneRange(pipeObject,resourceObject,address,length));
	scanoutMapVtable=0;
	puts("PASS plane range: the resource's map, the rotation map for a pipe turned 90 or 270 degrees, slots 0x128 and 0x168, only with the known vtable");

	free(map.base);
}
'''
with tempfile.TemporaryDirectory(prefix='fresh-flush-') as d:
	t=Path(d);(t/'test.cpp').write_text(code)
	subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(t/'test.cpp'),'-o',str(t/'test')],check=True)
	subprocess.run([str(t/'test')],check=True)

# Tokens come from the accelerator's flips of plane 0 and are spent by primary plane updates only.
perform=fn('static uint64_t scanoutPerformTransaction(void *pipe,void *transaction) {')
assert 'if(scanoutRecord(scanoutPlaneResource(transaction,plane,0)) && !plane)display13ScanoutFreshNote();' in perform
update=fn('void XE::wrapDisplay13PlaneUpdate(void *plane,bool arm) {')
assert 'if(planeControl==0x70180 || planeControl==0x71180 || planeControl==0x72180)display13ScanoutFlush(plane);' in update
assert s.count('display13ScanoutFreshNote()')==2 and s.count('display13ScanoutFreshTake()')==2
# WEXDisplay13AB version 3 appends the fresh write-backs, the tokens pending and the time of the last; version 4 the remapped ones;
# version 9 the waits and the write-backs taken by the transaction and the write-backs made again inside.
ab=fn('static bool display13ABSerialize(void *,void *,OSSerialize *serializer) {')
assert 'uint64_t r[] {9,' in ab and 'display13ScanoutFreshRecord[0],__atomic_load_n(&display13ScanoutFlushFresh,__ATOMIC_RELAXED),' in ab
assert 'uint64_t(display13ScanoutNative),display13ScanoutNativeWritten,uint64_t(display13ScanoutFirstDelayMs),display13ScanoutDelayed,\n\t\tdisplay13ScanoutNativeLimited,display13ScanoutDelayedEarly,display13ScanoutWrittenEarly,display13ScanoutEarlyRedone};' in ab
# The transaction marks its thread with whether plane 0's storage is natively displayable, before the flip runs, and clears it after.
claim=perform.index('t.native=storage && (storage[0x1CB]&8);t.early=0;slot=&t;')
assert perform.index('const auto resource=scanoutPlaneResource(transaction,0,0);')<claim<perform.index('FunctionCast(scanoutPerformTransaction,scanoutOrgTransaction)(pipe,transaction);')<perform.index('if(slot)__atomic_store_n(&slot->thread,uintptr_t(0),__ATOMIC_RELEASE);')
# A plane 0 storage new to the ring takes the first flip's wait, then its write-back over the range the framebuffer will get,
# before the framebuffer's flip and after the ring has learnt it.
assert perform.index('const bool first=storage && !scanoutKnown(storage);')<claim< \
	perform.index('if(scanoutRecord(scanoutPlaneResource(transaction,plane,0)) && !plane)display13ScanoutFreshNote();')< \
	perform.index('if(slot && first) {')<perform.index('display13ScanoutFirstWait(*slot);')< \
	perform.index('if(slot->early==1 && scanoutPlaneRange(pipe,resource,address,length))display13ScanoutFirstWriteBack(*slot,address,length);')< \
	perform.index('FunctionCast(scanoutPerformTransaction,scanoutOrgTransaction)(pipe,transaction);')
# The range is read only with the donor's own choice of the map and call, and IGAccelMemoryMap's vtable with getLength at 0x168.
install=fn('static bool scanoutCoherentInstall(KernelPatcher &patcher,size_t index,mach_vm_address_t address,size_t size) {')
guard=install[install.index('static const uint8_t mapChoice[] {'):install.index('scanoutMapVtable=address+0xCCEF8+0x10;')]
choice=bytes(int(x,0) for x in guard[guard.index('{')+1:guard.index('};')].replace('\n',' ').split(','))
for instruction in (b'\x41\x8b\x86\x90\x12\x00\x00',b'\x83\xf8\x03\x74\x05\x83\xf8\x05',b'\x41\xf6\x86\x96\x12\x00\x00\x40',
	b'\x49\x8b\xbf\x38\x02\x00\x00',b'\x49\x8b\x7f\x40\x48\x8b\x07\xff\x90\x28\x01\x00\x00'):
	assert instruction in choice,instruction  # movl 0x1290(%r14); cmpl $3/$5; testb $0x40,0x1296(%r14); maps at +0x238, +0x40; callq *0x128
assert len(choice)==58 and choice.endswith(b'\xff\x90\x28\x01\x00\x00')
assert '!memcmp(reinterpret_cast<const void *>(address+0x8112D),mapChoice,sizeof(mapChoice))' in guard
assert '*reinterpret_cast<const mach_vm_address_t *>(address+0xCCEF8+0x10+0x168)==address+0x1118A' in guard
assert install.index('scanoutMapVtable=address+0xCCEF8+0x10;')<install.index('ready=patcher.routeMultiple(index,routes,arrsize(routes),address,size);')
assert 'root->setProperty("WEXScanoutPlaneRangeReady",ready && scanoutMapVtable);' in install
flush=fn('static void display13ScanoutFlush(const void *plane) {')
assert flush.index('display13ScanoutFlushRecent[slot]=now;\n\t// Written back by the transaction')< \
	flush.index('if(transaction.early!=3 || transaction.surface!=surface || transaction.written<pages) {')< \
	flush.index('display13ScanoutWritePages(base,surface,first,pages);')
assert flush.index('const bool nativeFirst=native && !same && (waited || (!transaction.early && display13ScanoutNativeTake()));')< \
	flush.index('IODelay(static_cast<unsigned>(delay>50 ? 50 : delay)*1000U);')< \
	flush.index("if(native && (__atomic_load_n(&display13ScanoutNative,__ATOMIC_RELAXED)!=1 || !nativeFirst)) {")< \
	flush.index('const bool fresh=!native && display13ScanoutFreshTake();')
# The native mode starts at 1 and -wex-no-scanout-native turns it and the first delay off.
assert 'static int display13ScanoutNative=1;' in s and 'static int display13ScanoutFirstDelayMs=30;' in s
assert 'if(checkKernelArgument("-wex-no-scanout-native")) {display13ScanoutNative=0;display13ScanoutFirstDelayMs=0;}' in s
print('PASS fresh write-back sources: tokens from plane 0 first flips, spent on primary updates')
