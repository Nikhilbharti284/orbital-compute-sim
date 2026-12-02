#ifndef OTR_FPRIME_HPP
#define OTR_FPRIME_HPP
#include "../otr_sched.h"
// Hold as a private member of the generated-base subclass.
// Call init once with the power interlock asserted.
struct OtrCore {
    otr_ctx context;
    int init() { return otr_sched_init(&context); }
    int tick(const otr_input& snapshot, otr_tlm& decision) {
        return otr_sched_step(&context, &snapshot, &decision);
    }
};
#endif
