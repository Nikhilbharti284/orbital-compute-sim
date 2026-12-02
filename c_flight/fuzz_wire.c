#include "otr_wire.h"
#include <assert.h>
#include <string.h>
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size);
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    otr_frame f;
    uint8_t encoded[OTR_FRAME_BYTES];
    if (otr_unpack(data,size,&f)==0) {
        assert(otr_pack(encoded,sizeof encoded,&f)==0);
        assert(memcmp(data,encoded,sizeof encoded)==0);
    }
    return 0;
}
