#!/usr/bin/env python3
"""Stamps a recovery leaves behind. Run the production snapshot at the end of a recovery and the production closing before
finishAllStamps over a modeled IOAccelEventMachineFast2 (stamp table +0x28, count +0x30, last handed-out value +0xFC + 24*index,
reached through the channel's owner +0x380 as TGLRecovery::resetAndResume does); check from the source where both run, the
switches and the record."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];w=r/'WhateverXe';s=(w/'kern_xe.cpp').read_text()
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()

# Where: the snapshot after the whole recovery, the closing before the native finishAllStamps and only it.
recovery=fn('void XE::wrapTGLRecovery(')
assert recovery.index('TGLRecovery::resetAndResume(')<recovery.index('gpuResetDumpAfter(channel);')<recovery.index(
    'stampCloseSnapshot(channel);')
finish=fn('static uint32_t wrapTGLFinishAllStamps(')
assert finish.index('stampCloseFrozen(machine,reason);')<finish.index('(orgTGLFinishAllStamps)(machine,reason);')
assert s.count('stampCloseSnapshot(')==2 and s.count('stampCloseFrozen(')==2
# Switches: on by default, -wex-no-stamp-close starts it off, the sysctl is root's and registered once, the route under no
# boot-arg so the sysctl can turn it on.
install=fn('static bool gpuResetTraceInstall(')
close=install[install.index('// Stamp close (kern_tgl_stamp_close.hpp).'):install.index(' return ready;')]
for need in ['if(checkKernelArgument("-wex-no-stamp-close"))stampCloseOn=0;','if(!stampCloseLock)stampCloseLock=IOSimpleLockAlloc();',
             'sysctl_register_oid(&sysctl__debug_wex_stamp_close);','root->setProperty("WEXStampClose",live)']:
    assert need in close,need
assert 'static int stampCloseOn=1;' in s and s.count('checkKernelArgument("-wex-no-stamp-close")')==1
assert 'SYSCTL_INT(_debug,OID_AUTO,wex_stamp_close,CTLFLAG_RW|CTLFLAG_LOCKED,&stampCloseOn,0,"");' in s
print('PASS source: snapshot after the recovery, closing before the native finishAllStamps, switches and record')

production=s[s.index('// Stamp close (kern_tgl_stamp_close.hpp). On by default'):s.index('static bool stampCloseSerialize(')]
code=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "kern_tgl_recovery.hpp"
#include "kern_tgl_stamp_close.hpp"
#define SYSCTL_INT(...)
struct IOSimpleLock {int held;};
static IOSimpleLock modelLock;
static void IOSimpleLockLock(IOSimpleLock *l) {assert(!l->held);l->held=1;}
static void IOSimpleLockUnlock(IOSimpleLock *l) {assert(l->held);l->held=0;}
static uint64_t modelNow;
static void clock_get_uptime(uint64_t *t) {*t=modelNow;}
static void absolutetime_to_nanoseconds(uint64_t a,uint64_t *ns) {*ns=a;}
// The production check wants kernel addresses; the model's live in user space.
static bool tglKernelPointer(const void *p) {return p!=nullptr;}
'''+production+r'''
static const uint64_t s1=1000000000ULL;
struct Machine {
 alignas(16) uint8_t bytes[0xDC0] {};
 uint32_t slots[64] {};volatile uint32_t *table[64] {};
 Machine(int32_t count) {
  for(unsigned i=0;i<64;++i)table[i]=&slots[i];
  auto t=table;memcpy(bytes+0x28,&t,sizeof(t));memcpy(bytes+0x30,&count,sizeof(count));
 }
 uint32_t &handedOut(unsigned i) {return *reinterpret_cast<uint32_t *>(bytes+0xFC+24*i);}
};
int main() {
 Machine m(64),other(64);
 uint8_t owner[0x400] {},channel[0x40] {};
 void *mp=m.bytes,*op=owner;memcpy(owner+0x380,&mp,sizeof(mp));memcpy(channel+0x18,&op,sizeof(op));
 // Without the lock nothing runs.
 stampCloseSnapshot(channel);assert(stampCloseFrozen(m.bytes,0x65)==0 && stampCloseRecord[0]==0);
 stampCloseLock=&modelLock;
 // At the end of the recovery: 15 and 16 behind (the blitter waiting on the render), 7 behind and still running, 3 even.
 m.slots[15]=1;m.handedOut(15)=4;m.slots[16]=0;m.handedOut(16)=0xF;
 m.slots[7]=0x20;m.handedOut(7)=0x24;m.slots[3]=9;m.handedOut(3)=9;
 m.slots[40]=0xFFFFFFFE;m.handedOut(40)=1;   // across the wrap
 modelNow=100*s1;stampCloseSnapshot(channel);
 assert(stampCloseMachine==m.bytes && stampCloseBehind==((1ULL<<15)|(1ULL<<16)|(1ULL<<7)|(1ULL<<40)) && stampCloseRecord[0]==1);
 // Inside the quiet time nothing is closed.
 modelNow+=1*s1;assert(stampCloseFrozen(m.bytes,0x65)==0 && m.slots[15]==1);
 // 7 moved; 3 gets new work and stays there: it was even at the recovery, so it is not ours.
 m.slots[7]=0x22;m.handedOut(3)=10;m.handedOut(16)=0x11;
 modelNow+=5*s1;
 // Another event machine: counted, nothing closed.
 assert(stampCloseFrozen(other.bytes,0x65)==0 && stampCloseRecord[4]==1);
 // Switched off: nothing.
 stampCloseOn=0;assert(stampCloseFrozen(m.bytes,0x65)==0 && m.slots[15]==1 && stampCloseRecord[1]==3);stampCloseOn=1;
 const uint32_t n=stampCloseFrozen(m.bytes,0x68);
 assert(n==3 && m.slots[15]==4 && m.slots[16]==0x11 && m.slots[40]==1);
 assert(m.slots[7]==0x22 && m.slots[3]==9);
 assert(stampCloseRecord[2]==1 && stampCloseRecord[3]==3 && stampCloseRecord[5]==((1U<<15)|(1U<<16)) && stampCloseRecord[6]==(1U<<8));
 // Four counted calls since the lock: the quiet one, the other machine, the switched-off one, this one.
 assert(stampCloseRecord[7]==0x68 && stampCloseRecord[1]==4);
 // Closed stamps leave the snapshot; 7 stays and is not touched while it keeps moving.
 assert(stampCloseBehind==(1ULL<<7));
 modelNow+=10*s1;m.slots[7]=0x24;assert(stampCloseFrozen(m.bytes,0x65)==0 && m.slots[7]==0x24);
 // A new recovery replaces the snapshot; a stamp stuck since then is closed, never beyond its handed-out value.
 m.slots[20]=5;m.handedOut(20)=8;modelNow+=1*s1;stampCloseSnapshot(channel);
 // 3 had new work at 10 that never ran, so it is behind at this recovery too and closed with 20.
 m.handedOut(20)=9;modelNow+=5*s1;assert(stampCloseFrozen(m.bytes,0x65)==2 && m.slots[20]==9 && m.slots[3]==10);
 // The predicate alone.
 using StampClose::frozen;
 assert(frozen(true,5,5,6) && !frozen(false,5,5,6) && !frozen(true,5,6,7) && !frozen(true,5,5,5) && !frozen(true,5,5,4));
 assert(frozen(true,0xFFFFFFFF,0xFFFFFFFF,0) && !frozen(true,0,0,0x80000000U));
 puts("PASS model: snapshot of the stamps behind, quiet time, other event machine, switch, frozen ones raised to their handed-out value, moving and later ones kept");
}
'''
with tempfile.TemporaryDirectory() as d:
    t=Path(d);(t/'test.cpp').write_text(code)
    subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    '-I',str(w),str(t/'test.cpp'),'-o',str(t/'test')],check=True)
    subprocess.run([str(t/'test')],check=True)
