#ifndef OTR_SCHED_H
#define OTR_SCHED_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

#define OTR_SLOTS 20U

enum otr_mode {
    BOOT = 0,
    NOMINAL = 1,
    ABFT_GUARDED = 2,
    THERMAL_THROTTLE = 3,
    SAA_DEFER = 4,
    SEFI_WARM_REBOOT = 5,
    SEL_POWER_ISOLATE = 6,
    SAFE_HOLD = 7
};

enum otr_action {
    RUN_NOMINAL = 0,
    RUN_ABFT = 1,
    RUN_LOW_PREC = 2,
    THROTTLE_50 = 3,
    DEFER = 4
};

enum otr_request {
    NONE = 0,
    WARM_RESET = 1,
    KEEP_OFF = 2
};

enum otr_flags {
    READY = 1,
    HEARTBEAT_LOST = 2,
    SEL_TRIP = 4,
    SEU = 8,
    REARM = 16,
    RESET_ACK = 32,
    LOW_PREC_OK = 64,
    THERMAL_TRIP = 128
};

/*
 * All ages from trusted supervisor clock.
 * - temp, warn, release: deci-C + 500 (e.g. 85.0 C -> 1350).
 * - drift[k]: deci-C per 30 s slot + 100 (0..200).
 * - pcm_pct: PCM melt fraction in permille (0=solid/full headroom, 1000=fully melted).
 * - batt_pct: Battery SoC in permille (0..1000); <=200 enforces eclipse reserve DEFER.
 * - rearm_seq: Monotonic authorization counter; REARM requires rearm_seq > last_rearm_seq.
 * - reset_timeout: Nonzero when supervisor reports pending reset ACK deadline expired.
 */
typedef struct {
    uint32_t valid;
    uint32_t flags;
    uint32_t age_ms;
    uint32_t eph_age_s;
    uint32_t temp;
    uint32_t warn;
    uint32_t release;
    uint32_t rad_guard;
    uint32_t pcm_pct;
    uint32_t batt_pct;
    uint32_t rearm_seq;
    uint32_t reset_timeout;
    uint32_t risk[OTR_SLOTS];
    uint32_t saa[OTR_SLOTS];
    uint32_t drift[OTR_SLOTS];
} otr_input;

typedef struct {
    uint32_t mode;
    uint32_t action;
    uint32_t request;
    uint32_t attempts;
    uint32_t hot;
    uint32_t last_rearm_seq;
    uint32_t reset_pending;
} otr_tlm;

typedef struct {
    otr_tlm data;
    uint32_t crc;
} otr_copy;

typedef struct {
    otr_copy copy[3];
} otr_ctx;

/* Single writer, non-overlapping caller-owned objects.
 * Returns: 0 = success, 1 = state quorum lost (safe fallback), -1 = invalid pointer. */
int otr_sched_init(otr_ctx *ctx);
int otr_sched_step(otr_ctx *ctx, const otr_input *in, otr_tlm *out);
int otr_sched_get_telemetry(const otr_ctx *ctx, otr_tlm *out);

#ifdef __cplusplus
}
#endif
#endif
