#ifndef OTR_FPRIME_HPP
#define OTR_FPRIME_HPP

#include <array>
#include <cmath>
#include <cstdint>
#include "../otr_sched.h"
#include "../otr_wire.h"

static_assert(OTR_SLOTS == 20U, "F Prime OtrComponent expects 20 forecast slots");
static_assert(sizeof(otr_ctx) <= 128U, "TMR context exceeds 128 B static RAM budget");
static_assert(sizeof(otr_input) <= 512U, "Input snapshot exceeds 512 B static RAM budget");
static_assert(OTR_FRAME_BYTES == 24U, "Wire frame must be fixed 24 bytes");

namespace Payload {

struct SensorSnapshot {
    bool valid{false};
    uint32_t flags{0U};
    uint32_t age_ms{0U};
    uint32_t eph_age_s{0U};
    double temp_c{0.0};
    double pcm_frac{0.0};
    double batt_soc{0.0};
    uint32_t reset_timeout{0U};
    std::array<uint32_t, OTR_SLOTS> risk{};
    std::array<uint32_t, OTR_SLOTS> saa{};
    std::array<double, OTR_SLOTS> drift_c{};
};

struct ActuatorCommand {
    uint32_t mode{SAFE_HOLD};
    uint32_t action{DEFER};
    uint32_t request{KEEP_OFF};
    uint32_t attempts{0U};
    bool mode_changed{false};
    int core_rc{0};
};

class OtrComponent final {
public:
    static constexpr uint32_t kDefaultWarnDeci = 1280U;
    static constexpr uint32_t kDefaultReleaseDeci = 1240U;
    static constexpr uint32_t kDefaultRadGuard = 600U;

    OtrComponent() noexcept = default;

    bool init() noexcept {
        initialized_ = (otr_sched_init(&ctx_) == 0);
        prev_mode_ = BOOT;
        pending_rearm_ = false;
        rearm_seq_ = 0U;
        return initialized_;
    }

    bool set_rad_guard(uint32_t guard) noexcept {
        if (guard < 1U || guard > 1000U) { return false; }
        rad_guard_ = guard;
        return true;
    }

    void cmd_rearm() noexcept {
        ++rearm_seq_;
        pending_rearm_ = true;
    }

    ActuatorCommand sched_in_handler(const SensorSnapshot& snap) noexcept {
        ActuatorCommand cmd{};
        if (!initialized_) { cmd.core_rc = -1; return cmd; }
        otr_input in{};
        const bool floats_ok =
            std::isfinite(snap.temp_c) && std::isfinite(snap.pcm_frac) && std::isfinite(snap.batt_soc);
        in.valid = (snap.valid && floats_ok) ? 1U : 0U;
        in.flags = snap.flags;
        if (pending_rearm_) {
            in.flags |= REARM;
            in.rearm_seq = rearm_seq_;
            pending_rearm_ = false;
        } else {
            in.rearm_seq = rearm_seq_;
        }
        in.age_ms = snap.age_ms;
        in.eph_age_s = snap.eph_age_s;
        in.temp = to_deci_temp(snap.temp_c);
        in.warn = warn_deci_;
        in.release = release_deci_;
        in.rad_guard = rad_guard_;
        in.pcm_pct = to_permille(snap.pcm_frac);
        in.batt_pct = to_permille(snap.batt_soc);
        in.reset_timeout = snap.reset_timeout;
        for (uint32_t k = 0U; k < OTR_SLOTS; ++k) {
            if (!std::isfinite(snap.drift_c[k])) { in.valid = 0U; }
            in.risk[k] = snap.risk[k];
            in.saa[k] = snap.saa[k];
            in.drift[k] = to_drift_offset(snap.drift_c[k]);
        }
        otr_tlm out{};
        cmd.core_rc = otr_sched_step(&ctx_, &in, &out);
        cmd.mode = out.mode;
        cmd.action = out.action;
        cmd.request = out.request;
        cmd.attempts = out.attempts;
        cmd.mode_changed = (out.mode != prev_mode_);
        prev_mode_ = out.mode;
        return cmd;
    }

    bool encode_command_frame(uint32_t session, uint32_t seq, const ActuatorCommand& cmd,
                              std::array<uint8_t, OTR_FRAME_BYTES>& wire_out) const noexcept {
        otr_frame f{2U, session, seq, cmd.action, cmd.request};
        return otr_pack(wire_out.data(), wire_out.size(), &f) == 0;
    }

private:
    static uint32_t to_deci_temp(double c) noexcept {
        if (!std::isfinite(c)) { return 1750U; }
        const double s = c * 10.0 + 500.0;
        return (s <= 0.0) ? 0U : (s >= 1750.0 ? 1750U : static_cast<uint32_t>(s + 0.5));
    }
    static uint32_t to_permille(double f) noexcept {
        if (!std::isfinite(f) || f <= 0.0) { return 0U; }
        return (f >= 1.0) ? 1000U : static_cast<uint32_t>(f * 1000.0 + 0.5);
    }
    static uint32_t to_drift_offset(double dc) noexcept {
        if (!std::isfinite(dc)) { return 200U; }
        const double v = dc * 10.0 + 100.0;
        return (v <= 0.0) ? 0U : (v >= 200.0 ? 200U : static_cast<uint32_t>(v + 0.5));
    }
    otr_ctx ctx_{};
    bool initialized_{false};
    uint32_t prev_mode_{BOOT};
    uint32_t warn_deci_{kDefaultWarnDeci};
    uint32_t release_deci_{kDefaultReleaseDeci};
    uint32_t rad_guard_{kDefaultRadGuard};
    uint32_t rearm_seq_{0U};
    bool pending_rearm_{false};
};

} // namespace Payload
#endif
