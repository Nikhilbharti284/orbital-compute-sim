#include <array>
#include <cassert>
#include <cstdio>
#include <limits>
#include "otr_fprime.hpp"

namespace {
struct SimulatedRailActuator {
    bool rail_energized{true};
    bool reset_in_progress{false};
    uint32_t warm_resets_executed{0U};
    void apply(const Payload::ActuatorCommand& cmd) noexcept {
        if (cmd.request == KEEP_OFF) { rail_energized = false; reset_in_progress = false; }
        else if (cmd.request == WARM_RESET) {
            if (!reset_in_progress) { ++warm_resets_executed; reset_in_progress = true; }
        } else if (cmd.mode == BOOT && cmd.request == NONE) {
            rail_energized = true; reset_in_progress = false;
        }
    }
};
Payload::SensorSnapshot make_nominal_snap(double temp_c = 50.0) noexcept {
    Payload::SensorSnapshot s{};
    s.valid = true; s.flags = READY | LOW_PREC_OK; s.age_ms = 20U; s.eph_age_s = 5U;
    s.temp_c = temp_c; s.pcm_frac = 0.25; s.batt_soc = 0.85; s.drift_c.fill(-0.2);
    return s;
}
} // namespace

int main() {
    Payload::OtrComponent comp;
    SimulatedRailActuator rail;
    assert(comp.init() && comp.set_rad_guard(550U));
    auto c1 = comp.sched_in_handler(make_nominal_snap(50.0)); rail.apply(c1);
    assert(c1.core_rc == 0 && c1.mode == NOMINAL && c1.action == RUN_NOMINAL && rail.rail_energized);
    std::array<uint8_t, OTR_FRAME_BYTES> wire{};
    assert(comp.encode_command_frame(1U, 1U, c1, wire));
    otr_frame decoded{};
    assert(otr_unpack(wire.data(), wire.size(), &decoded) == 0 && decoded.value == RUN_NOMINAL);
    auto c2 = comp.sched_in_handler(make_nominal_snap(std::numeric_limits<double>::quiet_NaN())); rail.apply(c2);
    assert(c2.mode == SAFE_HOLD && c2.request == KEEP_OFF && !rail.rail_energized);
    comp.cmd_rearm();
    auto bad = make_nominal_snap(40.0); bad.flags = HEARTBEAT_LOST;
    auto c3 = comp.sched_in_handler(bad); rail.apply(c3);
    assert(c3.mode == SAFE_HOLD && !rail.rail_energized);
    comp.cmd_rearm();
    auto c4 = comp.sched_in_handler(make_nominal_snap(40.0)); rail.apply(c4);
    assert(c4.mode == BOOT && rail.rail_energized);
    auto hb = make_nominal_snap(55.0); hb.flags = READY | HEARTBEAT_LOST;
    auto c5a = comp.sched_in_handler(hb); rail.apply(c5a);
    auto c5b = comp.sched_in_handler(hb); rail.apply(c5b);
    assert(c5a.attempts == 1U && c5b.attempts == 1U && rail.warm_resets_executed == 1U);
    auto sel = make_nominal_snap(45.0); sel.flags = READY | SEL_TRIP;
    auto c6 = comp.sched_in_handler(sel); rail.apply(c6);
    assert(c6.mode == SEL_POWER_ISOLATE && !rail.rail_energized);
    comp.cmd_rearm(); (void)comp.sched_in_handler(make_nominal_snap(40.0));
    uint32_t active = 0U;
    for (uint32_t i = 0U; i < 10000U; ++i) {
        auto s = make_nominal_snap(55.0 + static_cast<double>(i % 20U));
        s.pcm_frac = (i % 2U == 0U) ? 0.25 : 0.85;
        auto out = comp.sched_in_handler(s);
        assert(out.core_rc == 0 && out.mode <= SAFE_HOLD);
        if (out.action != DEFER) { ++active; }
    }
    std::printf("C++17 F Prime HIL Actuator Test PASSED (active_ticks=%u/10000, warm_resets=%u)\n", active, rail.warm_resets_executed);
    return 0;
}
