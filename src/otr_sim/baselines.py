"""Symmetric Scheduling Comparators for OrbitalCompute-Sim v1.1.0.

Audit Fix 2:
- Unified power/work table shared identically with C99 otr_sched.c (100/88/86/50/0).
- All adaptive comparators (separable_threshold, reactive_low_prec, otr_sched_c99)
  have symmetric access to all 5 actions including RUN_LOW_PREC, plus identical
  85 C hard thermal interlock and 20% battery reserve floor.
- Includes equal-power continuous ABFT (always_abft_10kw) alongside unthrottled stress case.
"""
from __future__ import annotations
from typing import Sequence
from .c_bridge import (
    ACT_DEFER,
    ACT_RUN_ABFT,
    ACT_RUN_LOW_PREC,
    ACT_RUN_NOMINAL,
    ACT_THROTTLE_50,
    FLAG_HEARTBEAT_LOST,
    FLAG_LOW_PREC_OK,
    FLAG_READY,
    FLAG_REARM,
    FLAG_RESET_ACK,
    FLAG_SEU,
    FlightSchedulerC99,
)

# Unified action table matching C99 otr_sched.c work[] = {100, 88, 86, 50, 0}
ACTION_POWER_W = {
    ACT_RUN_NOMINAL: 10_000.0,
    ACT_RUN_ABFT: 11_400.0,      # +14% power for ABFT checksums at full clock
    ACT_RUN_LOW_PREC: 7_800.0,   # -22% power at reduced precision
    ACT_THROTTLE_50: 5_400.0,    # 50% DVFS throttle
    ACT_DEFER: 0.0,
}

ACTION_USEFUL_TFLOPS = {
    ACT_RUN_NOMINAL: 100.0,
    ACT_RUN_ABFT: 88.0,
    ACT_RUN_LOW_PREC: 86.0,
    ACT_THROTTLE_50: 50.0,
    ACT_DEFER: 0.0,
}

_RESTRICT_ORDER = {
    ACT_RUN_NOMINAL: 0,
    ACT_RUN_LOW_PREC: 1,
    ACT_RUN_ABFT: 2,
    ACT_THROTTLE_50: 3,
    ACT_DEFER: 4,
}


class BasePolicy:
    name: str = "base"
    enforce_interlock: bool = True

    def reset(self) -> None:
        pass

    def decide(
        self,
        temp_hbm_c: float,
        pcm_frac: float,
        batt_soc: float,
        risk_forecast: Sequence[int],
        saa_forecast: Sequence[int],
        drift_c_forecast: Sequence[float],
        recent_seu: bool,
        sefi_active: bool,
    ) -> int:
        raise NotImplementedError


class StaticEccPolicy(BasePolicy):
    name = "static_ecc"
    enforce_interlock = False

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        return ACT_DEFER if batt_soc <= 0.20 else ACT_RUN_NOMINAL


class AlwaysAbftUnthrottledPolicy(BasePolicy):
    """Uncontrolled 11.4 kW stress case (no thermal interlock)."""
    name = "always_abft_11kw"
    enforce_interlock = False

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        return ACT_DEFER if batt_soc <= 0.20 else ACT_RUN_ABFT


class AlwaysAbftEqualPowerPolicy(BasePolicy):
    """Equal-power (10 kW bus-capped) continuous ABFT comparator (~77.2 TFLOP/s)."""
    name = "always_abft_10kw"
    enforce_interlock = True

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        if batt_soc <= 0.20 or temp_hbm_c >= 85.0:
            return ACT_DEFER
        return ACT_RUN_ABFT


class ThermalOnlyPolicy(BasePolicy):
    name = "thermal_only"

    def __init__(self, warn_c: float = 78.0, release_c: float = 74.0):
        self.warn_c = warn_c
        self.release_c = release_c
        self.hot = False

    def reset(self) -> None:
        self.hot = False

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        if batt_soc <= 0.20 or temp_hbm_c >= 85.0:
            self.hot = True
            return ACT_DEFER
        if temp_hbm_c >= self.warn_c:
            self.hot = True
        elif temp_hbm_c <= self.release_c:
            self.hot = False
        return ACT_THROTTLE_50 if self.hot else ACT_RUN_NOMINAL


class ReactiveLowPrecPolicy(BasePolicy):
    """3-rule reactive comparator with full low-precision access (zero lookahead)."""
    name = "reactive_low_prec"

    def __init__(self, rad_guard: int = 550):
        self.rad_guard = rad_guard

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        if batt_soc <= 0.20 or temp_hbm_c >= 85.0 or saa_forecast[0]:
            return ACT_DEFER
        if risk_forecast[0] >= self.rad_guard or recent_seu:
            return ACT_RUN_ABFT
        return ACT_RUN_LOW_PREC


class SeparableSymmetricPolicy(BasePolicy):
    """Symmetric reactive separable comparator: identical 5 actions (including RUN_LOW_PREC)
    and identical 85 C / 20% battery interlock, combining independent Thermal + Radiation rules."""
    name = "separable_sym"

    def __init__(self, warn_c: float = 78.0, release_c: float = 74.0, rad_guard: int = 550):
        self.warn_c = warn_c
        self.release_c = release_c
        self.rad_guard = rad_guard
        self.hot = False

    def reset(self) -> None:
        self.hot = False

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        if batt_soc <= 0.20 or temp_hbm_c >= 85.0:
            self.hot = True
            return ACT_DEFER
        if temp_hbm_c >= self.warn_c:
            self.hot = True
        elif temp_hbm_c <= self.release_c:
            self.hot = False

        # Independent thermal rule (uses LOW_PREC proactively above 70 C or PCM > 75%, THROTTLE when hot)
        if self.hot:
            a_th = ACT_THROTTLE_50
        elif temp_hbm_c >= 70.0 or pcm_frac >= 0.75:
            a_th = ACT_RUN_LOW_PREC
        else:
            a_th = ACT_RUN_NOMINAL

        # Independent radiation rule
        if saa_forecast[0]:
            a_rad = ACT_DEFER
        elif risk_forecast[0] >= self.rad_guard or recent_seu:
            a_rad = ACT_RUN_ABFT
        else:
            a_rad = ACT_RUN_NOMINAL

        if a_th == ACT_THROTTLE_50 and a_rad == ACT_RUN_ABFT:
            return ACT_DEFER
        return a_th if _RESTRICT_ORDER[a_th] >= _RESTRICT_ORDER[a_rad] else a_rad


class FixedTmrPolicy(BasePolicy):
    """Idealized fixed-power TMR baseline (1/3 useful throughput; single-event masking by construction)."""
    name = "fixed_tmr_ideal"

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        if batt_soc <= 0.20 or temp_hbm_c >= 85.0:
            return ACT_DEFER
        return ACT_RUN_NOMINAL


class FlightC99OtrSchedPolicy(BasePolicy):
    """Drives the actual compiled C99 libotr.so v1.1.0 binary with live PCM, battery, and FDIR loop."""
    name = "otr_sched_c99"

    def __init__(self, warn_c: float = 78.0, release_c: float = 74.0, rad_guard: int = 550):
        self.warn_c = warn_c
        self.release_c = release_c
        self.rad_guard = rad_guard
        self.core = FlightSchedulerC99()
        self._in_hold = False
        self._rearm_seq = 0
        self._reset_ticks = 0

    def reset(self) -> None:
        self.core = FlightSchedulerC99()
        self._in_hold = False
        self._rearm_seq = 0
        self._reset_ticks = 0

    def decide(self, temp_hbm_c, pcm_frac, batt_soc, risk_forecast, saa_forecast, drift_c_forecast, recent_seu, sefi_active) -> int:
        flags = FLAG_READY | FLAG_LOW_PREC_OK
        if recent_seu:
            flags |= FLAG_SEU
        reset_timeout = 0
        if sefi_active:
            flags |= FLAG_HEARTBEAT_LOST
            self._reset_ticks += 1
        elif self._reset_ticks > 0:
            flags |= FLAG_RESET_ACK
            self._reset_ticks = 0

        if self._in_hold and temp_hbm_c <= self.release_c and not sefi_active:
            self._rearm_seq += 1
            flags |= FLAG_REARM

        tlm = self.core.step(
            temp_c=temp_hbm_c,
            risk_forecast=risk_forecast,
            saa_forecast=saa_forecast,
            drift_c_forecast=drift_c_forecast,
            pcm_frac=pcm_frac,
            batt_soc=batt_soc,
            flags=flags,
            warn_c=self.warn_c,
            release_c=self.release_c,
            rad_guard=self.rad_guard,
            rearm_seq=self._rearm_seq,
            reset_timeout=reset_timeout,
        )
        self._in_hold = tlm["mode"] >= 6
        return tlm["action"]
