#ifndef OTR_WIRE_H
#define OTR_WIRE_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
#define OTR_FRAME_BYTES 24U
/* type 1: sample (value=temp, detail=progress counter);
 * type 2: command (value=action, detail=request). */
typedef struct { uint32_t type, session, seq, value, detail; } otr_frame;
int otr_pack(uint8_t *dst, size_t capacity, const otr_frame *frame);
int otr_unpack(const uint8_t *src, size_t size, otr_frame *frame);
#ifdef __cplusplus
}
#endif
#endif
