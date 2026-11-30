#!/usr/bin/env python3
"""The HBR2 cap. Run the production clamp of a sink's maximum link rate in DPCD reads, then check from the source that the native
AUX read applies it only after an admitted read of an external DisplayPort, never the panel, and only with -wex-dp-max-hbr2."""
from pathlib import Path
import json,re,subprocess,tempfile
r=Path(__file__).resolve().parents[1];s=(r/'WhateverXe/kern_xe.cpp').read_text()
def fn(sig):return re.search(re.escape(sig)+r'.*?\n\}',s,re.S).group()
code=r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
"""+fn('static unsigned display13ClampLinkRate(')+r"""
int main() {
	// A DP 1.4 sink: receiver capabilities HBR2, extended ones HBR3, as the sink of this case reads them.
	uint8_t base[16]={0x12,0x14,0xc2,0x81},ext[16]={0x14,0x1e,0xc2,0x81};
	assert(!display13ClampLinkRate(0x0000,base,16) && base[1]==0x14);
	assert(display13ClampLinkRate(0x2200,ext,16)==1 && ext[1]==0x14 && ext[0]==0x14 && ext[2]==0xc2 && ext[3]==0x81);
	uint8_t hbr3[16]={0x12,0x1e,0xc4};assert(display13ClampLinkRate(0x0000,hbr3,16)==1 && hbr3[1]==0x14 && hbr3[2]==0xc4);
	uint8_t one[1]={0x1e};assert(display13ClampLinkRate(0x2201,one,1)==1 && one[0]==0x14);
	uint8_t after[4]={0x1e,0x1e,0x1e,0x1e};assert(!display13ClampLinkRate(0x0002,after,4) && after[0]==0x1e);
	uint8_t first[1]={0x1e};assert(!display13ClampLinkRate(0x0000,first,1) && first[0]==0x1e);
	uint8_t other[16];memset(other,0x1e,16);assert(!display13ClampLinkRate(0x2210,other,16) && other[0]==0x1e);
	uint8_t top[16];memset(top,0x1e,16);assert(!display13ClampLinkRate(0xFFFFFFF0U,top,16));
	uint8_t hbr[2]={0,0x0a};assert(!display13ClampLinkRate(0,hbr,2) && hbr[1]==0x0a);
	assert(!display13ClampLinkRate(0,nullptr,16));
	puts("PASS link rate cap: only bytes 0x0001 and 0x2201 above HBR2 are lowered, never raised, within the read");
}
"""
with tempfile.TemporaryDirectory(prefix='link-rate-cap-') as d:
	t=Path(d);(t/'test.cpp').write_text(code)
	subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(t/'test.cpp'),'-o',str(t/'test')],check=True)
	subprocess.run([str(t/'test')],check=True)

# The cap applies after a successful, still admitted native read, only to an external DisplayPort, never to the panel.
read=fn('uint32_t XE::wrapDisplay13ReadAUX(')
call=read.index('orgDisplay13ReadAUX)(port,address,data,length)')
cap=read.index('display13ClampLinkRate(address')
assert call<cap and 'if(!r && complete && display13DPMaxHBR2 && ddi<7 && (s->adlnOutputWiring.dp&(1U<<ddi)) && !(s->adlnOutputWiring.panel&(1U<<ddi)))' in read
install=fn('bool XE::processDisplay13FramebufferAUX(')
assert install.count('checkKernelArgument("-wex-dp-max-hbr2")')==1 and s.count('checkKernelArgument("-wex-dp-max-hbr2")')==1
assert 'if(display13DPMaxHBR2)if(auto live=OSSerializer::forTarget(nullptr,display13LinkRateCapSerialize))' in install
names=json.loads((r/'tests/fixtures/boot_argument_names.json').read_text())
assert names['-wex-dp-max-hbr2']==[]
print('PASS link rate cap sources: after admitted reads of external DisplayPort only, behind -wex-dp-max-hbr2')
