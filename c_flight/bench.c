/* Host benchmark. Substitute board cycle counter on flight targets. */
#define _POSIX_C_SOURCE 200809L
#include <time.h>
#include <stdio.h>
#include <inttypes.h>
#include "otr_sched.h"
static uint64_t ns(struct timespec t)
{
    return (uint64_t)t.tv_sec * UINT64_C(1000000000) + (uint64_t)t.tv_nsec;
}
int main(void)
{
    otr_ctx c;
    otr_input in = {0};
    otr_tlm out;
    uint64_t total = 0, maximum = 0;
    const unsigned count = 100000U;
    in.valid = 1U; in.flags = READY; in.temp = 1000U;
    in.warn = 1300U; in.release = 1280U; in.rad_guard = 600U;
    in.pcm_pct = 200U; in.batt_pct = 800U;
    for (unsigned k = 0U; k < 20U; ++k) { in.drift[k] = 96U; }
    if (otr_sched_init(&c) != 0) { return 1; }
    for (unsigned i = 0U; i < count; ++i) {
        struct timespec a, b;
        if (clock_gettime(CLOCK_MONOTONIC, &a) != 0) { return 1; }
        if (otr_sched_step(&c, &in, &out) != 0) { return 1; }
        if (clock_gettime(CLOCK_MONOTONIC, &b) != 0) { return 1; }
        const uint64_t elapsed = ns(b) - ns(a);
        total += elapsed;
        if (elapsed > maximum) { maximum = elapsed; }
    }
    printf("ticks=%u mean_ns=%" PRIu64 " max_observed_ns=%" PRIu64 "\n",
           count, total / count, maximum);
    printf("ctx=%zu input=%zu telemetry=%zu bytes\n", sizeof c, sizeof in, sizeof out);
    return 0;
}
