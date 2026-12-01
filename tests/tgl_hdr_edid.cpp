#include "kern_tgl_hdr_edid.hpp"
#include <cassert>
#include <cstring>
#include <cstdio>
#include <initializer_list>
static void checksum(uint8_t *b) {b[127]=0;unsigned s=0;for(unsigned i=0;i<127;++i)s+=b[i];b[127]=static_cast<uint8_t>(-s);}
// A revision 3 CTA-861 extension: a video data block, the given data blocks, then the start of a detailed timing.
static void cta(uint8_t *b,const uint8_t *blocks,unsigned length) {
 static const uint8_t video[]={0x42,0x10,0x04};
 memset(b,0,128);b[0]=2;b[1]=3;
 memcpy(b+4,video,sizeof(video));memcpy(b+4+sizeof(video),blocks,length);
 b[2]=static_cast<uint8_t>(4+sizeof(video)+length);b[b[2]]=0x01;b[b[2]+1]=0x1d;
 checksum(b);
}
int main() {
 uint8_t b[128];
 const uint8_t both=TGLHDREDID::PQ|TGLHDREDID::HLG;
 // EOTF byte: bit 0 traditional SDR, 1 traditional HDR, 2 SMPTE ST 2084, 3 HLG; only the last two count.
 for(unsigned eotf=0;eotf<256;++eotf) {
  const uint8_t full[]={0xE3,0x06,static_cast<uint8_t>(eotf),0x01};
  cta(b,full,sizeof(full));assert(TGLHDREDID::transfers(b,128)==(eotf&both));
  const uint8_t shortest[]={0xE2,0x06,static_cast<uint8_t>(eotf)};
  cta(b,shortest,sizeof(shortest));assert(TGLHDREDID::transfers(b,128)==(eotf&both));
 }
 // After other blocks, and two declarations add up.
 const uint8_t later[]={0x23,0x09,0x07,0x07,0x83,0x01,0x00,0x00,0xE2,0x06,0x04,0xE2,0x06,0x08};
 cta(b,later,sizeof(later));assert(TGLHDREDID::transfers(b,128)==both);
 // No EOTF byte, another extended tag (colorimetry), a vendor block carrying the same bytes.
 const uint8_t empty[]={0xE1,0x06};
 cta(b,empty,sizeof(empty));assert(!TGLHDREDID::transfers(b,128));
 const uint8_t colorimetry[]={0xE3,0x05,0xFF,0x01};
 cta(b,colorimetry,sizeof(colorimetry));assert(!TGLHDREDID::transfers(b,128));
 const uint8_t vendor[]={0x66,0x03,0x0C,0x00,0x06,0x0C,0x0C};
 cta(b,vendor,sizeof(vendor));assert(!TGLHDREDID::transfers(b,128));
 // A block running past the collection ends the walk; what came before it stays.
 const uint8_t overrun[]={0xE3,0x06,0x0C};
 cta(b,overrun,sizeof(overrun));assert(!TGLHDREDID::transfers(b,128));
 const uint8_t before[]={0xE2,0x06,0x04,0xE5,0x06,0x08};
 cta(b,before,sizeof(before));assert(TGLHDREDID::transfers(b,128)==TGLHDREDID::PQ);
 // Any changed byte breaks the checksum; other revisions, tags, lengths and collection bounds declare nothing.
 const uint8_t pq[]={0xE3,0x06,0x04,0x01};
 cta(b,pq,sizeof(pq));assert(TGLHDREDID::transfers(b,128)==TGLHDREDID::PQ);
 for(unsigned i=0;i<128;++i) {b[i]^=0x10;assert(!TGLHDREDID::transfers(b,128));b[i]^=0x10;}
 assert(!TGLHDREDID::transfers(b,127) && !TGLHDREDID::transfers(b,256) && !TGLHDREDID::transfers(nullptr,128));
 for(unsigned revision:{0U,1U,2U}) {cta(b,pq,sizeof(pq));b[1]=revision;checksum(b);assert(!TGLHDREDID::transfers(b,128));}
 for(unsigned tag:{0x00U,0x10U,0x40U,0x70U,0xF0U,0xFFU}) {cta(b,pq,sizeof(pq));b[0]=tag;checksum(b);assert(!TGLHDREDID::transfers(b,128));}
 for(unsigned end:{0U,1U,3U,4U,128U,255U}) {cta(b,pq,sizeof(pq));b[2]=end;checksum(b);assert(!TGLHDREDID::transfers(b,128));}
 puts("PASS: CTA-861 HDR Static Metadata PQ/HLG bits, block walk, checksum, revision, tag and collection bounds");
}
