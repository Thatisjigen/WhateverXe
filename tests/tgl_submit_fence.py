#!/usr/bin/env python3
"""Barrier before the native execlist submit. Check from the source that it is the last step before the one native
submitExecList call in the existing wrapper, with its switches and counts, and that no route is added."""
from pathlib import Path
import re
from production_source import read_source
r=Path(__file__).resolve().parents[1];s=read_source(r/'WhateverXe/kern_xe.cpp')
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()

# The one native call, right after the barrier.
submit=fn('void XE::wrapTGLHostSubmit(')
assert s.count('callbackXE->orgTGLHostSubmit)(')==1
assert re.search(r' if\(__atomic_load_n\(&tglSubmitFenceOn,__ATOMIC_RELAXED\)\) \{\n'
                 r'  asm volatile\("mfence":::"memory"\);__atomic_fetch_add\(&tglSubmitFenceCount\[0\],1ULL,__ATOMIC_RELAXED\);\n'
                 r' \} else __atomic_fetch_add\(&tglSubmitFenceCount\[1\],1ULL,__ATOMIC_RELAXED\);\n'
                 r' FunctionCast\(wrapTGLHostSubmit,callbackXE->orgTGLHostSubmit\)\(streamer,flags\);',submit)
# Switches and record: on by default, the boot argument starts it off, the sysctl registered once after the host routes.
assert 'static int tglSubmitFenceOn=1;' in s
assert 'SYSCTL_INT(_debug,OID_AUTO,wex_submit_fence,CTLFLAG_RW|CTLFLAG_LOCKED,&tglSubmitFenceOn,0,"");' in s
assert s.count('checkKernelArgument("-wex-no-submit-fence")')==1
assert s.count('sysctl_register_oid(&sysctl__debug_wex_submit_fence);')==1
route='const bool hostOK=installTGLHostObservation(patcher,index,address,size);'
install=s[s.index(route):s.index(route)+1200]
for need in ['if(checkKernelArgument("-wex-no-submit-fence"))tglSubmitFenceOn=0;',
             '__atomic_store_n(&tglSubmitFenceRouted,1U,__ATOMIC_RELEASE);','if(!fenceRegistered) {',
             'setProperty("WEXSubmitFence",live)']:
    assert need in install,need
# No route added: the submit symbol stays in its route request and address check only, updateRingTail is not routed.
assert s.count('"__ZN26IGHardwareCommandStreamer514submitExecListEj"')==2
assert not re.search(r'\{"__ZN17IGHardwareContext14updateRingTailEj",',s)
print('PASS source: barrier as the last step before the one native submit, switches, record, no route added')

