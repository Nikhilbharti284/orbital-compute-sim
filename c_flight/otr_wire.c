#include "otr_wire.h"
#include "otr_sched.h"

static uint32_t crc20(const uint8_t *p)
{
    uint32_t crc=UINT32_MAX;
    for (unsigned i=0U; i<20U; ++i) {
        crc^=p[i];
        for (unsigned j=0U; j<8U; ++j) {
            crc=(crc>>1U)^((0U-(crc&1U))&UINT32_C(0x82F63B78));
        }
    }
    return ~crc;
}

static void put32(uint8_t *p, uint32_t word)
{
    for (unsigned i=0U; i<4U; ++i) { p[i]=(uint8_t)(word>>(24U-8U*i)); }
}

static uint32_t get32(const uint8_t *p)
{
    uint32_t word=0U;
    for (unsigned i=0U; i<4U; ++i) { word=(word<<8U)|p[i]; }
    return word;
}

static int fields_ok(const otr_frame *f)
{
    if (f->session==0U || f->seq==0U) { return 0; }
    if (f->type==1U) { return f->value<=1750U; }
    return f->type==2U && f->value<=DEFER && f->detail<=KEEP_OFF &&
           (f->detail==NONE || f->value==DEFER);
}

int otr_pack(uint8_t *dst, size_t capacity, const otr_frame *f)
{
    if (dst==NULL || f==NULL || capacity<OTR_FRAME_BYTES || !fields_ok(f)) { return -1; }
    dst[0]=1U;
    dst[1]=(uint8_t)f->type;
    dst[2]=0U;
    dst[3]=24U;
    put32(dst+4,f->session);
    put32(dst+8,f->seq);
    put32(dst+12,f->value);
    put32(dst+16,f->detail);
    put32(dst+20,crc20(dst));
    return 0;
}

int otr_unpack(const uint8_t *src, size_t size, otr_frame *f)
{
    otr_frame next;
    if (src==NULL || f==NULL || size!=OTR_FRAME_BYTES) { return -1; }
    if (src[0]!=1U || src[2]!=0U || src[3]!=24U || get32(src+20)!=crc20(src)) { return -1; }
    next.type=src[1];
    next.session=get32(src+4);
    next.seq=get32(src+8);
    next.value=get32(src+12);
    next.detail=get32(src+16);
    if (!fields_ok(&next)) { return -1; }
    *f=next;
    return 0;
}
