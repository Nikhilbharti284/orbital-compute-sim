/* CBMC bounded properties for one tick with a healthy initial quorum. */
#include "otr_sched.h"
#include <assert.h>
extern uint32_t nondet_uint32_t(void);
int main(void)
{
    otr_ctx c;
    otr_tlm t;
    otr_input x = {0};
    x.flags=nondet_uint32_t();
    x.valid=nondet_uint32_t();
    x.temp=nondet_uint32_t();
    x.warn=nondet_uint32_t();
    x.release=nondet_uint32_t();
    x.rad_guard=nondet_uint32_t();
    x.age_ms=nondet_uint32_t();
    x.eph_age_s=nondet_uint32_t();
    for (unsigned k=0U; k<OTR_SLOTS; ++k) {
        x.risk[k]=nondet_uint32_t();
        x.saa[k]=nondet_uint32_t();
        x.drift[k]=nondet_uint32_t();
    }
    assert(otr_sched_init(&c)==0);
    assert(otr_sched_step(&c,&x,&t)==0);
    assert(t.mode<=SAFE_HOLD && t.action<=DEFER);
    if ((x.flags & SEL_TRIP)!=0U) {
        assert(t.mode==SEL_POWER_ISOLATE && t.request==KEEP_OFF && t.action==DEFER);
    }
    if (x.valid!=1U || x.age_ms>1500U || x.eph_age_s>120U || x.temp>=1350U) {
        assert(t.action==DEFER && t.request==KEEP_OFF);
    }
    return 0;
}
