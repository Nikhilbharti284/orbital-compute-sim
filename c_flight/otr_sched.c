#include "otr_sched.h"
#include <stddef.h>

static const otr_tlm hold = { SAFE_HOLD, DEFER, KEEP_OFF, 2U, 1U, 0U, 0U };

/* CRC-32C over 7 canonical big-endian words, independent of struct padding. */
static uint32_t checksum(const otr_tlm *d)
{
    const uint32_t words[7] = {
        d->mode, d->action, d->request, d->attempts,
        d->hot, d->last_rearm_seq, d->reset_pending
    };
    uint32_t crc = UINT32_MAX;
    for (unsigned i = 0U; i < 7U; ++i) {
        for (unsigned j = 0U; j < 4U; ++j) {
            crc ^= (words[i] >> (24U - 8U * j)) & 255U;
            for (unsigned bit = 0U; bit < 8U; ++bit) {
                crc = (crc >> 1U) ^ ((0U - (crc & 1U)) & UINT32_C(0x82f63b78));
            }
        }
    }
    return ~crc;
}

static int equal(const otr_tlm *a, const otr_tlm *b)
{
    return a->mode == b->mode && a->action == b->action &&
           a->request == b->request && a->attempts == b->attempts &&
           a->hot == b->hot && a->last_rearm_seq == b->last_rearm_seq &&
           a->reset_pending == b->reset_pending;
}

static void store(otr_ctx *ctx, const otr_tlm *value)
{
    const uint32_t crc = checksum(value);
    for (unsigned i = 0U; i < 3U; ++i) {
        ctx->copy[i].data = *value;
        ctx->copy[i].crc = crc;
    }
}

int otr_sched_init(otr_ctx *ctx)
{
    const otr_tlm boot = { BOOT, DEFER, NONE, 0U, 0U, 0U, 0U };
    if (ctx == NULL) { return -1; }
    store(ctx, &boot);
    return 0;
}

int otr_sched_get_telemetry(const otr_ctx *ctx, otr_tlm *out)
{
    unsigned good[3];
    if (out == NULL) { return -1; }
    *out = hold;
    if (ctx == NULL) { return -1; }
    for (unsigned i = 0U; i < 3U; ++i) {
        const otr_copy *c = &ctx->copy[i];
        good[i] = (unsigned)(
            c->crc == checksum(&c->data) &&
            c->data.mode <= SAFE_HOLD &&
            c->data.action <= DEFER &&
            c->data.request <= KEEP_OFF &&
            c->data.attempts <= 2U &&
            c->data.hot <= 1U &&
            c->data.reset_pending <= 1U
        );
    }
    for (unsigned i = 0U; i < 2U; ++i) {
        for (unsigned j = i + 1U; j < 3U; ++j) {
            if (good[i] && good[j] && equal(&ctx->copy[i].data, &ctx->copy[j].data)) {
                *out = ctx->copy[i].data;
                return 0;
            }
        }
    }
    return 1;
}

static int valid(const otr_input *in)
{
    if (in->valid != 1U || in->flags > 255U || in->age_ms > 1500U ||
        in->eph_age_s > 120U || in->temp > 1750U || in->warn < 1000U ||
        in->warn > 1340U || in->release < 900U || in->release >= in->warn ||
        in->rad_guard < 1U || in->rad_guard > 1000U ||
        in->pcm_pct > 1000U || in->batt_pct > 1000U ||
        in->reset_timeout > 1U) {
        return 0;
    }
    for (unsigned k = 0U; k < OTR_SLOTS; ++k) {
        if (in->risk[k] > 1000U || in->saa[k] > 1U || in->drift[k] > 200U) {
            return 0;
        }
    }
    return 1;
}

/*
 * Unified action table shared with Python simulator:
 *   Action:        NOMINAL  ABFT  LOW_PREC  THROTTLE_50  DEFER
 *   Useful work:   100      88    86        50           0
 *   Base heat:     12       15    8         4            0   (deci-C/slot)
 * When PCM buffer is nearly depleted (pcm_pct >= 800), effective thermal rise
 * increases (+3 deci-C/slot for active modes) because latent buffering is gone.
 */
static unsigned plan(const otr_input *in, unsigned hot)
{
    static const int32_t heat[5] = { 12, 15, 8, 4, 0 };
    static const uint32_t work[5] = { 100U, 88U, 86U, 50U, 0U };
    const int32_t pcm_penalty = (in->pcm_pct >= 800U) ? 3 : 0;
    unsigned best_action = DEFER;
    uint32_t best_score = 0U;

    if (in->batt_pct <= 200U) {
        return DEFER;
    }

    for (unsigned base = 0U; base < 5U; ++base) {
        int32_t t = (int32_t)in->temp;
        unsigned latched = hot;
        unsigned first = DEFER;
        uint32_t score = 0U;
        int feasible = 1;

        for (unsigned k = 0U; k < OTR_SLOTS; ++k) {
            unsigned a = base;
            const int guarded = (in->risk[k] >= in->rad_guard) ||
                                (k == 0U && (in->flags & SEU) != 0U);
            if (t >= (int32_t)in->warn) { latched = 1U; }
            if (t <= (int32_t)in->release) { latched = 0U; }

            if (in->saa[k] != 0U || (latched && guarded)) { a = DEFER; }
            else if (a != DEFER && guarded) { a = RUN_ABFT; }
            else if (a != DEFER && latched) { a = THROTTLE_50; }

            if (a == RUN_LOW_PREC && (in->flags & LOW_PREC_OK) == 0U) {
                feasible = 0;
            }
            if (k == 0U) { first = a; }

            const int32_t extra = (a != DEFER) ? pcm_penalty : 0;
            t += (int32_t)in->drift[k] - 100 + heat[a] + extra;
            if (t >= 1350 || t < 0) { feasible = 0; }
            score += work[a];
        }
        if (feasible && score > best_score) {
            best_score = score;
            best_action = first;
        }
    }
    return best_action;
}

static void advance(otr_tlm *s, const otr_input *in)
{
    const uint32_t f = in->flags;
    const uint32_t prior = s->mode;
    s->action = DEFER;
    s->request = NONE;

    /* Highest priority: destructive SEL rail trip always latches isolation. */
    if ((f & SEL_TRIP) != 0U) {
        s->mode = SEL_POWER_ISOLATE;
        s->request = KEEP_OFF;
        s->reset_pending = 0U;
        return;
    }

    /* Invalid telemetry, hardware thermal trip, or >= 85.0 C forces SAFE_HOLD. */
    if (!valid(in) || (f & THERMAL_TRIP) != 0U || in->temp >= 1350U) {
        s->mode = SAFE_HOLD;
        s->request = KEEP_OFF;
        s->reset_pending = 0U;
        return;
    }

    /*
     * Audit Fix 5a: Safe rearm from SAFE_HOLD / SEL_POWER_ISOLATE requires:
     * - REARM flag asserted
     * - Fresh monotonic rearm_seq > last_rearm_seq (held level cannot re-trigger)
     * - Healthy prerequisites: READY asserted, HEARTBEAT_LOST clear, temp <= release
     */
    if (prior == SAFE_HOLD || prior == SEL_POWER_ISOLATE) {
        s->request = KEEP_OFF;
        if ((f & REARM) != 0U &&
            in->rearm_seq > s->last_rearm_seq &&
            (f & READY) != 0U &&
            (f & HEARTBEAT_LOST) == 0U &&
            in->temp <= in->release) {
            s->mode = BOOT;
            s->request = NONE;
            s->attempts = 0U;
            s->hot = 0U;
            s->reset_pending = 0U;
            s->last_rearm_seq = in->rearm_seq;
        }
        return;
    }

    /*
     * Audit Fix 5b: Idempotent warm-reset handling.
     * While a reset is pending, do NOT consume a second attempt just because
     * the scheduler ticked again; wait for RESET_ACK or explicit reset_timeout.
     */
    if (prior == SEFI_WARM_REBOOT) {
        if ((f & RESET_ACK) != 0U && (f & HEARTBEAT_LOST) == 0U && (f & READY) != 0U) {
            s->mode = BOOT;
            s->reset_pending = 0U;
            return;
        }
        if (s->reset_pending != 0U && in->reset_timeout == 0U) {
            /* Still waiting for actuator ACK within deadline; keep WARM_RESET idempotent. */
            s->mode = SEFI_WARM_REBOOT;
            s->request = WARM_RESET;
            return;
        }
        /* Reset timed out without ACK: consume next attempt or escalate to SAFE_HOLD. */
        if (s->attempts < 2U) {
            ++s->attempts;
            s->mode = SEFI_WARM_REBOOT;
            s->request = WARM_RESET;
            s->reset_pending = 1U;
        } else {
            s->mode = SAFE_HOLD;
            s->request = KEEP_OFF;
            s->reset_pending = 0U;
        }
        return;
    }

    if ((f & HEARTBEAT_LOST) != 0U) {
        if (s->attempts < 2U) {
            ++s->attempts;
            s->mode = SEFI_WARM_REBOOT;
            s->request = WARM_RESET;
            s->reset_pending = 1U;
        } else {
            s->mode = SAFE_HOLD;
            s->request = KEEP_OFF;
            s->reset_pending = 0U;
        }
        return;
    }

    if ((f & READY) == 0U) {
        s->mode = BOOT;
        return;
    }

    /* Normal active scheduling */
    if (in->temp >= in->warn) { s->hot = 1U; }
    if (in->temp <= in->release) { s->hot = 0U; }

    if (in->saa[0] != 0U) {
        s->mode = SAA_DEFER;
    } else if (s->hot != 0U) {
        s->mode = THERMAL_THROTTLE;
    } else if (in->risk[0] >= in->rad_guard || (f & SEU) != 0U) {
        s->mode = ABFT_GUARDED;
    } else {
        s->mode = NOMINAL;
    }
    s->action = plan(in, s->hot);
}

int otr_sched_step(otr_ctx *ctx, const otr_input *in, otr_tlm *out)
{
    otr_tlm next;
    int rc;
    if (out == NULL) { return -1; }
    *out = hold;
    if (ctx == NULL || in == NULL) { return -1; }
    rc = otr_sched_get_telemetry(ctx, &next);
    if (rc == 0) { advance(&next, in); }
    store(ctx, &next);
    *out = next;
    return rc;
}
