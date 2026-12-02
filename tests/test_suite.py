"""Comprehensive verification suite for OrbitalCompute-Sim + libotr_sched v1.1.0."""
from __future__ import annotations
from collections import deque
import math
import numpy as np
import pytest

from otr_sim.benchmark import JobRecord, execute_fifo_slot
from otr_sim.c_bridge import (
    ACT_DEFER,
    ACT_RUN_LOW_PREC,
    FLAG_HEARTBEAT_LOST,
    FLAG_LOW_PREC_OK,
    FLAG_READY,
    FLAG_REARM,
    FLAG_RESET_ACK,
    FLAG_SEL_TRIP,
    FlightSchedulerC99,
    MODE_BOOT,
    MODE_SAFE_HOLD,
    MODE_SEFI_WARM_REBOOT,
    MODE_SEL_POWER_ISOLATE,
    REQ_KEEP_OFF,
    REQ_WARM_RESET,
)
from otr_sim.faults import measure_bf16_kernel_resilience
from otr_sim.orbit import (
    ORBIT_LEO_550_INCLINED,
    ORBIT_SENTINEL_1A,
    ORBIT_SSO_550_TERMINATOR,
    compute_absorbed_flux_w_m2,
    lambertian_albedo_factor,
    radiator_area_m2_per_mw,
)
from otr_sim.radiation import RadiationConfig, compute_radiation_profile
from otr_sim.thermal import (
    ThermalParams,
    ThermalState,
    step_thermal_rk4,
    stored_thermal_energy_j,
)


def test_stefan_boltzmann_radiator_wall():
    g_noon = lambertian_albedo_factor(550.0, 1.0, n_polar=48, n_az=128)
    g_term = lambertian_albedo_factor(550.0, 0.0, n_polar=48, n_az=128)
    assert abs(g_noon - 0.84179) < 0.003
    assert abs(g_term - 0.02519) < 0.002
    assert abs(radiator_area_m2_per_mw(320.0, 173.69) - 1195.0) / 1195.0 < 0.005
    assert abs(radiator_area_m2_per_mw(320.0, 427.85) - 1715.0) / 1715.0 < 0.005
    assert abs(radiator_area_m2_per_mw(320.0, 258.73) - 1330.0) / 1330.0 < 0.005


def test_orbit_periods_and_mean_absorbed_flux():
    assert abs(ORBIT_LEO_550_INCLINED.period_s / 60.0 - 95.50) < 0.15
    assert abs(ORBIT_SENTINEL_1A.period_s / 60.0 - 98.64) < 0.25
    u = np.linspace(0.0, 2.0 * math.pi, 720, endpoint=False)
    q_abs, sunlit, _ = compute_absorbed_flux_w_m2(ORBIT_LEO_550_INCLINED, u)
    assert abs(float(np.mean(q_abs)) - 258.73) < 2.0
    assert abs(float(np.mean(sunlit)) - 0.627) < 0.01
    q_sso, sunlit_sso, _ = compute_absorbed_flux_w_m2(ORBIT_SSO_550_TERMINATOR, u)
    assert float(np.mean(sunlit_sso)) == 1.0
    assert abs(float(np.mean(q_sso)) - 173.69) < 1.5


def test_thermal_ode_energy_conservation():
    p = ThermalParams()
    st = ThermalState(t_j_k=330.0, t_hbm_k=326.0, h_pcm_j=0.1 * p.pcm_latent_j, t_rad_k=319.0)
    e0 = stored_thermal_energy_j(st, p)
    for step in range(100):
        step_thermal_rk4(st, 10_000.0, 427.85 if step < 50 else 172.14, 30.0, p)
    e1 = stored_thermal_energy_j(st, p)
    rel_residual = abs((e1 - e0) - (st.total_energy_in_j - st.total_energy_out_j)) / max(1.0, st.total_energy_in_j)
    assert rel_residual < 0.005


def test_fifo_queue_hand_solvable_cases():
    """Audit Fix 1: Hand-solvable FIFO accounting cases (demand-capped, corrupt, late, unfinished)."""
    q: deque[JobRecord] = deque()
    done: list[JobRecord] = []

    # Case A: Two jobs accumulate during blackout, both finish in one high-capacity slot
    q.append(JobRecord(0, 0, 5, "saa_only", 1000.0, 1000.0))
    q.append(JobRecord(1, 1, 6, "saa_only", 1000.0, 1000.0))
    c1, w1 = execute_fifo_slot(q, done, slot_idx=3, available_tflop=3000.0, slot_corrupt=False)
    assert c1 == 2000.0 and w1 == 0.0  # Strictly capped at demand (2000, NOT 3000!)
    assert len(done) == 2 and all(j.outcome == "on_time_correct" for j in done)
    assert done[0].release_stratum == "saa_only"  # Preserves release stratum

    # Case B: Corrupt job earns 0 credited goodput
    q.append(JobRecord(2, 4, 10, "nominal", 1000.0, 1000.0))
    c2, w2 = execute_fifo_slot(q, done, slot_idx=5, available_tflop=2000.0, slot_corrupt=True)
    assert c2 == 0.0 and w2 == 1000.0 and done[-1].outcome == "corrupt"

    # Case C: Late job earns 0 on-time credit; unfinished tail stays in queue
    q.append(JobRecord(3, 0, 2, "nominal", 1000.0, 1000.0))
    q.append(JobRecord(4, 5, 10, "nominal", 2500.0, 2500.0))
    c3, _ = execute_fifo_slot(q, done, slot_idx=6, available_tflop=1500.0, slot_corrupt=False)
    assert c3 == 0.0 and done[-1].outcome == "late"
    assert len(q) == 1 and q[0].outcome == "unfinished" and q[0].work_remaining == 2000.0


def test_c99_fdir_audit_fixes_rearm_and_idempotent_reset():
    """Audit Fix 5: Verify SEL isolation survives unsafe rearm & pending reset doesn't double-burn."""
    sched = FlightSchedulerC99()
    zeros = [0] * 20
    drifts = [-0.4] * 20

    # 1. SEL_TRIP followed by REARM | HEARTBEAT_LOST MUST stay isolated
    t1 = sched.step(50.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_SEL_TRIP)
    assert t1["mode"] == MODE_SEL_POWER_ISOLATE and t1["request"] == REQ_KEEP_OFF
    t2 = sched.step(40.0, zeros, zeros, drifts, flags=FLAG_REARM | FLAG_HEARTBEAT_LOST, rearm_seq=1)
    assert t2["mode"] == MODE_SEL_POWER_ISOLATE and t2["request"] == REQ_KEEP_OFF

    # 2. Fresh authorized rearm (READY + no HB_LOST + cool + rearm_seq=1) clears to BOOT
    t3 = sched.step(40.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_REARM, rearm_seq=1)
    assert t3["mode"] == MODE_BOOT and t3["last_rearm_seq"] == 1

    # 3. Held rearm_seq=1 CANNOT release a subsequent 85 C trip
    t4 = sched.step(85.0, zeros, zeros, drifts, flags=FLAG_READY)
    assert t4["mode"] == MODE_SAFE_HOLD
    t5 = sched.step(40.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_REARM, rearm_seq=1)
    assert t5["mode"] == MODE_SAFE_HOLD
    t6 = sched.step(40.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_REARM, rearm_seq=2)
    assert t6["mode"] == MODE_BOOT

    # 4. Pending SEFI warm reset MUST NOT consume 2nd attempt before reset_timeout=1
    r1 = sched.step(50.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_HEARTBEAT_LOST)
    assert r1["mode"] == MODE_SEFI_WARM_REBOOT and r1["attempts"] == 1 and r1["reset_pending"] == 1
    r2 = sched.step(50.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_HEARTBEAT_LOST, reset_timeout=0)
    assert r2["mode"] == MODE_SEFI_WARM_REBOOT and r2["attempts"] == 1 and r2["request"] == REQ_WARM_RESET
    r3 = sched.step(50.0, zeros, zeros, drifts, flags=FLAG_READY | FLAG_RESET_ACK)
    assert r3["mode"] == MODE_BOOT and r3["reset_pending"] == 0


def test_c99_pcm_headroom_and_battery_observability():
    """Audit Fix 3: Identical HBM temp (68 C) with healthy vs depleted PCM alters C99 trajectory."""
    s_healthy = FlightSchedulerC99()
    s_depleted = FlightSchedulerC99()
    zeros = [0] * 20
    drifts = [-0.2] * 20

    # At 68.0 C, healthy PCM (20%) allows NOMINAL or LOW_PREC; depleted PCM (90%) triggers +3 penalty
    t_h = s_healthy.step(68.0, zeros, zeros, drifts, pcm_frac=0.20, batt_soc=0.80, flags=FLAG_READY | FLAG_LOW_PREC_OK)
    t_d = s_depleted.step(68.0, zeros, zeros, drifts, pcm_frac=0.90, batt_soc=0.80, flags=FLAG_READY | FLAG_LOW_PREC_OK)
    assert t_h["action"] != t_d["action"] or t_d["action"] == ACT_RUN_LOW_PREC

    # Low battery (<=20%) enforces DEFER
    t_b = s_healthy.step(50.0, zeros, zeros, drifts, pcm_frac=0.20, batt_soc=0.18, flags=FLAG_READY | FLAG_LOW_PREC_OK)
    assert t_b["action"] == ACT_DEFER


def test_bf16_fault_injection_and_clean_controls():
    prof = measure_bf16_kernel_resilience(seed=42, n_trials=120, dim=64)
    assert prof.false_alarm_count == 0
    assert prof.exponent_sdc_rate > prof.mantissa_sdc_rate
    assert prof.abft_detection_rate >= 0.85


def test_saa_and_gcr_independent_scaling():
    lats = np.array([0.0, -28.0, 68.0])
    lons = np.array([120.0, -45.0, 10.0])
    f1, saa1, _ = compute_radiation_profile(lats, lons, 550.0, RadiationConfig(trapped_scale=1.0, gcr_sep_scale=1.0))
    f2, _, _ = compute_radiation_profile(lats, lons, 550.0, RadiationConfig(trapped_scale=1.0, gcr_sep_scale=5.0))
    assert f1[1] / f1[0] > 1000.0 and saa1[1] == 1
    assert f2[2] > f1[2] * 3.0 and abs(f2[1] - f1[1]) / f1[1] < 0.05
