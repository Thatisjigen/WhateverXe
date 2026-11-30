#!/usr/bin/env python3
"""Compose the production rule that keeps the firmware's boot screen over WindowServer's first frames."""
from pathlib import Path
import subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
hold=s[s.index('static uint32_t display13BootHoldControl,'):s.index('// The register write hook calls this last')]
code=(r/'tests/display13_boot_hold_fixture.cpp').read_text().replace('// PRODUCTION_HOLD',hold)
with tempfile.TemporaryDirectory(prefix='boot-hold-') as d:
 p=Path(d);(p/'test.cpp').write_text(code)
 subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I'+str(r/'WhateverXe'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
