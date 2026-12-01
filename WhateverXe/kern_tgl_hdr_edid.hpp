// CTA-861 extension blocks of an EDID: the HDR transfer functions a sink declares.
#ifndef KERN_TGL_HDR_EDID_HPP
#define KERN_TGL_HDR_EDID_HPP
#include <stdint.h>
#include <stddef.h>
struct TGLHDREDID {
 // EOTF byte of the HDR Static Metadata data block (CTA-861.3, extended tag 6).
 static constexpr uint8_t PQ=4,HLG=8; // SMPTE ST 2084, ITU-R BT.2100 HLG
 // The PQ and HLG bits one 128-byte extension block declares. Any other block,
 // a bad checksum or a revision without a data block collection declares none;
 // a data block that runs past the collection ends the walk.
 static uint8_t transfers(const uint8_t *block,size_t length) {
  if(!block || length!=128 || block[0]!=2 || block[1]<3)return 0;
  unsigned sum=0;
  for(unsigned i=0;i<128;++i)sum+=block[i];
  const unsigned end=block[2]; // first detailed timing: the collection is bytes 4 to end-1
  if((sum&255) || end<4 || end>127)return 0;
  uint8_t found=0;
  for(unsigned i=4;i<end;) {
   const unsigned tag=block[i]>>5,size=block[i]&31;
   if(i+1+size>end)break;
   if(tag==7 && size>=2 && block[i+1]==6)found|=block[i+2]&(PQ|HLG);
   i+=1+size;
  }
  return found;
 }
};
#endif
