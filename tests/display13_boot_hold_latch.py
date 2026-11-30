#!/usr/bin/env python3
"""External display at boot: the watermark latch of pipe A during the boot screen hold, with the real Display13WM::latch."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()
wm=(r/'tests/display13_wm.cpp').read_text().split('int main() {')[0]
hold=s[s.index('static uint32_t display13BootHoldControl,'):s.index('// The register write hook calls this last')]
latch='\n'.join(fn(x) for x in ['static uint32_t display13BootPlaneLatchControl(uint32_t value) {',
 'static uint32_t display13LatchRegister(uint32_t reg,uint32_t value) {','static bool display13LatchHeldByBootHold(unsigned pipe,Display13WM::Latch &result) {'])
code=(r/'tests/display13_boot_hold_latch_fixture.cpp').read_text().replace('// FIXTURE_IO',wm).replace('// PRODUCTION_HOLD',hold).replace('// PRODUCTION_LATCH',latch)
with tempfile.TemporaryDirectory(prefix='boot-hold-latch-') as d:
 p=Path(d);(p/'test.cpp').write_text(code)
 subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I'+str(r/'WhateverXe'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
