#!/usr/bin/env python3
"""Compose the production rule that keeps a USB-C display's plane black until WindowServer draws there."""
from pathlib import Path
import re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
def function(signature):
 return re.search(re.escape(signature)+r'.*?\n\}',s,re.S).group()
code=(r/'tests/display13_other_plane_black_fixture.cpp').read_text()
code=code.replace('// PRODUCTION_ON_BASE',function('static bool display13OtherOnBase(const void *plane) {'))
code=code.replace('// PRODUCTION_HARDWARE_ON_BASE',function('static bool display13OtherHardwareOnBase(void *access,unsigned n,uint32_t (*read)(void *,uint64_t)) {'))
code=code.replace('// PRODUCTION_PLANE_CONTROL',function('static uint32_t display13OtherPlaneControl(void *access,unsigned n,uint32_t value,uint32_t (*read)(void *,uint64_t)) {'))
with tempfile.TemporaryDirectory(prefix='other-plane-black-') as d:
 p=Path(d);(p/'test.cpp').write_text(code)
 subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-I'+str(r/'WhateverXe'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
