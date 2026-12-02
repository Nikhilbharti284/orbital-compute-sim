#ifndef OTR_CFS_H
#define OTR_CFS_H
#include "cfe.h"
#include "../otr_sched.h"
/* Native SB types. Define matching mission EDS/ground dictionary for downlink. */
typedef struct {
    CFE_MSG_TelemetryHeader_t TelemetryHeader;
    otr_tlm Payload;
} OTR_Hk_t;
typedef struct {
    CFE_MSG_CommandHeader_t CommandHeader;
} OTR_RearmCmd_t;
#endif
