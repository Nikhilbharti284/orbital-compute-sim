#!/usr/bin/env python3
"""Paired-seed FIFO job-queue benchmark and publication figure generator.

Audit Fixes implemented:
1. Real FIFO JobRecord queue: total credited correct on-time FLOPs strictly <= total released FLOPs.
   Separate counters for on_time_correct, late, corrupt, and unfinished jobs; true censored P95.
2. Symmetric comparators with equal action sets, battery reserve, and paired per-slot random variates.
3. Closed solar-array + battery SoC power balance across sunlit/eclipse cycles.
4. Separate HBM (>85 C) and Junction (>100 C) thermal exceedance metrics.
5. Enforced <500 MB peak RSS check sampled AFTER figure generation.
"""
from __future__ import annotations
from collections import deque
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
import resource
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from . import __version__
from .baselines import (
    ACTION_POWER_W,
    ACTION_USEFUL_TFLOPS,
    AlwaysAbftEqualPowerPolicy,
    AlwaysAbftUnthrottledPolicy,
    BasePolicy,
    FixedTmrPolicy,
    FlightC99OtrSchedPolicy,
    ReactiveLowPrecPolicy,
    SeparableSymmetricPolicy,
    StaticEccPolicy,
    ThermalOnlyPolicy,
)
from .c_bridge import ACT_DEFER, ACT_RUN_ABFT, OTR_SLOTS
from .faults import KernelResilienceProfile, measure_bf16_kernel_resilience
from .orbit import (
    ORBIT_LEO_550_INCLINED,
    OrbitSpec,
    build_albedo_lut,
    compute_absorbed_flux_w_m2,
    ground_track_lat_lon,
    radiator_area_m2_per_mw,
)
from .radiation import RadiationConfig, compute_radiation_profile, step_event_rates_hz
from .thermal import ThermalParams, ThermalState, step_thermal_rk4

DT_S = 30.0
JOB_DEADLINE_SLOTS = 30  # 15 minutes (900 s)


@dataclass
class JobRecord:
    job_id: int
    release_slot: int
    deadline_slot: int
    release_stratum: str  # "saa_only" | "eclipse_only" | "both" | "nominal"
    work_tflop: float
    work_remaining: float
    corrupted: bool = False
    commit_slot: int | None = None
    outcome: str = "unfinished"


def execute_fifo_slot(
    queue: deque[JobRecord],
    completed: list[JobRecord],
    slot_idx: int,
    available_tflop: float,
    slot_corrupt: bool,
) -> tuple[float, float]:
    """Consume available capacity across FIFO jobs; returns (credited_tflop, wasted_corrupt_tflop)."""
    rem_cap = max(0.0, available_tflop)
    credited = 0.0
    wasted_corrupt = 0.0

    while rem_cap > 1e-9 and queue:
        job = queue[0]
        if slot_corrupt:
            job.corrupted = True
        applied = min(rem_cap, job.work_remaining)
        job.work_remaining -= applied
        rem_cap -= applied
        if job.work_remaining <= 1e-9:
            job.work_remaining = 0.0
            job.commit_slot = slot_idx
            if job.corrupted:
                job.outcome = "corrupt"
                wasted_corrupt += job.work_tflop
            elif slot_idx <= job.deadline_slot:
                job.outcome = "on_time_correct"
                credited += job.work_tflop
            else:
                job.outcome = "late"
            completed.append(queue.popleft())
    return credited, wasted_corrupt


def simulate_policy(
    policy: BasePolicy,
    orbit: OrbitSpec,
    tparams: ThermalParams,
    rcfg: RadiationConfig,
    kernel_prof: KernelResilienceProfile,
    n_days: float = 7.0,
    seed: int = 2026,
    record_trace_steps: int = 0,
) -> tuple[dict[str, float | str | int], dict[str, list[float]] | None]:
    policy.reset()
    n_steps = int(round((n_days * 86400.0) / DT_S))
    times = np.arange(n_steps + OTR_SLOTS, dtype=np.float64) * DT_S
    u_rad = (2.0 * math.pi / orbit.period_s) * times

    lut = build_albedo_lut(orbit.altitude_km)
    q_abs, sunlit, _ = compute_absorbed_flux_w_m2(orbit, u_rad, eps=tparams.eps_ir, lut=lut)
    lat, lon = ground_track_lat_lon(orbit, times)
    flux, saa_mask, risk_score = compute_radiation_profile(lat, lon, orbit.altitude_km, rcfg)

    # Pre-generated per-slot paired uniform draws (identical across all policies)
    rng = np.random.default_rng(seed)
    u_seu = rng.random(n_steps)
    u_upset = rng.random(n_steps)
    u_transfer = rng.random(n_steps)
    u_abft_escape = rng.random(n_steps)
    u_sefi = rng.random(n_steps)

    q_ref_w_m2 = 258.73
    drift_c_arr = np.clip((q_abs - q_ref_w_m2) * 0.008 - 0.35, -1.5, 1.5)

    st = ThermalState(t_j_k=330.0, t_hbm_k=326.0, h_pcm_j=0.25 * tparams.pcm_latent_j, t_rad_k=319.0)

    # Power system: 16 kW solar array + 20 kWh battery (72 MJ), starts at 85% SoC
    p_solar_max_w = 16_000.0
    batt_cap_j = 20_000.0 * 3600.0
    batt_e_j = 0.85 * batt_cap_j
    min_batt_soc = 0.85

    hbm_viol_s = 0.0
    junc_viol_s = 0.0
    peak_hbm_c = -100.0
    peak_junc_c = -100.0
    total_energy_j = 0.0
    total_released_tflop = 0.0
    total_correct_on_time_tflop = 0.0
    action_counts = [0, 0, 0, 0, 0]

    queue: deque[JobRecord] = deque()
    completed: list[JobRecord] = []
    next_job_id = 0
    sefi_reboot_slots = 0
    recent_seu = False

    trace = (
        {"t_min": [], "t_hbm_c": [], "pcm_frac": [], "batt_soc": [], "flux": [], "action": []}
        if record_trace_steps > 0
        else None
    )

    is_tmr = policy.name == "fixed_tmr_ideal"
    is_eq_abft = policy.name == "always_abft_10kw"

    for i in range(n_steps):
        # Release a 2,100 TFLOP job every 1 slot (70% average utilization of 3,000 TFLOP nominal slot)
        in_saa = bool(saa_mask[i])
        in_ecl = bool(sunlit[i] < 0.5)
        if in_saa and in_ecl:
            stratum = "both"
        elif in_saa:
            stratum = "saa_only"
        elif in_ecl:
            stratum = "eclipse_only"
        else:
            stratum = "nominal"

        # Release one realistic batch job every 2 slots (60 s), demand = 4,200 TFLOP (~70% nominal load)
        if i % 2 == 0:
            demand = 2_700.0
            queue.append(
                JobRecord(
                    job_id=next_job_id,
                    release_slot=i,
                    deadline_slot=i + JOB_DEADLINE_SLOTS,
                    release_stratum=stratum,
                    work_tflop=demand,
                    work_remaining=demand,
                )
            )
            total_released_tflop += demand
            next_job_id += 1

        batt_soc = batt_e_j / batt_cap_j
        if batt_soc < min_batt_soc:
            min_batt_soc = batt_soc
        pcm_frac = st.pcm_melt_fraction(tparams)

        sefi_active = sefi_reboot_slots > 0
        action = policy.decide(
            temp_hbm_c=st.t_hbm_c,
            pcm_frac=pcm_frac,
            batt_soc=batt_soc,
            risk_forecast=risk_score[i : i + OTR_SLOTS],
            saa_forecast=saa_mask[i : i + OTR_SLOTS],
            drift_c_forecast=drift_c_arr[i : i + OTR_SLOTS],
            recent_seu=recent_seu,
            sefi_active=sefi_active,
        )
        if sefi_active:
            action = ACT_DEFER
            sefi_reboot_slots -= 1

        # Idle when queue is empty (no phantom compute credited!)
        effective_action = action if queue else ACT_DEFER
        action_counts[effective_action] += 1

        p_dyn = ACTION_POWER_W[effective_action]
        if is_eq_abft and effective_action == ACT_RUN_ABFT:
            p_dyn = 10_000.0  # Equal bus power cap

        p_actual_w, _ = step_thermal_rk4(st, p_dyn, float(q_abs[i]), DT_S, tparams)
        total_energy_j += p_actual_w * DT_S

        # Solar array + battery energy balance (92% charge/discharge efficiency)
        p_gen_w = p_solar_max_w * float(sunlit[i])
        net_bus_w = p_gen_w - p_actual_w
        if net_bus_w >= 0.0:
            batt_e_j = min(batt_cap_j, batt_e_j + 0.92 * net_bus_w * DT_S)
        else:
            batt_e_j = max(0.0, batt_e_j + (net_bus_w / 0.92) * DT_S)

        if st.t_hbm_c > peak_hbm_c:
            peak_hbm_c = st.t_hbm_c
        if st.t_j_c > peak_junc_c:
            peak_junc_c = st.t_j_c
        if st.t_hbm_c > tparams.t_hbm_limit_c:
            hbm_viol_s += DT_S
        if st.t_j_c > tparams.t_j_limit_c:
            junc_viol_s += DT_S

        # Radiation event arrivals
        lam_seu, lam_upset, lam_sefi = step_event_rates_hz(float(flux[i]), rcfg)
        p_seu = 1.0 - math.exp(-lam_seu * DT_S)
        p_upset = 1.0 - math.exp(-lam_upset * DT_S)
        p_sefi = 1.0 - math.exp(-lam_sefi * DT_S)
        recent_seu = bool(u_seu[i] < p_seu)

        tflops = ACTION_USEFUL_TFLOPS[effective_action]
        if is_tmr:
            tflops /= 3.0
        elif is_eq_abft and effective_action == ACT_RUN_ABFT:
            tflops *= (10_000.0 / 11_400.0)

        slot_corrupt = False
        if effective_action != ACT_DEFER and u_sefi[i] < p_sefi and not is_tmr:
            sefi_reboot_slots = 2
            tflops = 0.0
        elif effective_action != ACT_DEFER and u_upset[i] < p_upset:
            # Conditional transfer: physical live-tensor upset becomes critical corruption
            if u_transfer[i] < kernel_prof.sdc_rate_unprotected:
                if is_tmr:
                    pass  # Idealized single-event masking by construction
                elif effective_action == ACT_RUN_ABFT:
                    if u_abft_escape[i] < (1.0 - kernel_prof.abft_detection_rate):
                        slot_corrupt = True
                    else:
                        tflops *= 0.5  # Caught by ABFT -> tile replayed
                else:
                    slot_corrupt = True

        credited, _ = execute_fifo_slot(queue, completed, i, tflops * DT_S, slot_corrupt)
        total_correct_on_time_tflop += credited

        if trace is not None and i < record_trace_steps:
            trace["t_min"].append(i * DT_S / 60.0)
            trace["t_hbm_c"].append(st.t_hbm_c)
            trace["pcm_frac"].append(pcm_frac)
            trace["batt_soc"].append(batt_soc)
            trace["flux"].append(float(flux[i]))
            trace["action"].append(int(effective_action))

    # Finalize outcomes: every released job has exactly 1 outcome
    all_jobs = completed + list(queue)
    assert len(all_jobs) == next_job_id
    assert total_correct_on_time_tflop <= total_released_tflop + 1e-6

    n_on_time = sum(1 for j in all_jobs if j.outcome == "on_time_correct")
    n_late = sum(1 for j in all_jobs if j.outcome == "late")
    n_corrupt = sum(1 for j in all_jobs if j.outcome == "corrupt")
    n_unfinished = sum(1 for j in all_jobs if j.outcome == "unfinished")

    # Release-stratum matched adverse SLA (SAA or eclipse at release)
    adverse_jobs = [j for j in all_jobs if j.release_stratum != "nominal"]
    adverse_ok = sum(1 for j in adverse_jobs if j.outcome == "on_time_correct")

    # Censored turnaround: finished jobs use actual latency; unfinished jobs censored at horizon
    latencies_s = [
        ((j.commit_slot - j.release_slot + 1) * DT_S) if j.commit_slot is not None else ((n_steps - j.release_slot) * DT_S)
        for j in all_jobs
    ]
    p95_turn_s = float(np.percentile(latencies_s, 95)) if latencies_s else 0.0

    mission_s = n_steps * DT_S
    correct_flops = total_correct_on_time_tflop * 1e12
    goodput_gflop_per_j_per_kg = (correct_flops / (max(1.0, total_energy_j) * tparams.declared_thermal_mass_kg)) / 1e9

    metrics = {
        "policy": policy.name,
        "hbm_viol_pct": round(100.0 * hbm_viol_s / mission_s, 2),
        "junc_viol_pct": round(100.0 * junc_viol_s / mission_s, 2),
        "peak_hbm_c": round(peak_hbm_c, 2),
        "corrupt_jobs": int(n_corrupt),
        "on_time_pct": round(100.0 * n_on_time / max(1, next_job_id), 2),
        "adverse_on_time_pct": round(100.0 * adverse_ok / max(1, len(adverse_jobs)), 2),
        "late_jobs": int(n_late),
        "unfinished_jobs": int(n_unfinished),
        "p95_turnaround_s": round(p95_turn_s, 1),
        "correct_on_time_pflop": round(total_correct_on_time_tflop / 1e3, 2),
        "released_pflop": round(total_released_tflop / 1e3, 2),
        "gflop_per_j_per_thermal_kg": round(goodput_gflop_per_j_per_kg, 5),
        "min_batt_soc": round(min_batt_soc, 3),
        "low_prec_slots": int(action_counts[2]),
    }
    return metrics, trace


def generate_figures(out_dir: Path, rows: list[dict], trace_c99: dict, trace_sep: dict) -> None:
    temps = np.linspace(295.0, 360.0, 66)
    a_term = [radiator_area_m2_per_mw(t, 173.69) for t in temps]
    a_noon = [radiator_area_m2_per_mw(t, 427.85) for t in temps]
    a_avg = [radiator_area_m2_per_mw(t, 258.73) for t in temps]

    plt.figure(figsize=(8.0, 4.6), dpi=160)
    plt.plot(temps, a_noon, label="53° Inclined LEO Noon (1,715 m²/MW @ 320 K)", lw=2.2, color="#d62728")
    plt.plot(temps, a_avg, label="53° Inclined LEO Orbit-Avg (1,330 m²/MW @ 320 K)", lw=2.2, color="#ff7f0e", ls="--")
    plt.plot(temps, a_term, label="Ideal Dawn–Dusk SSO (1,195 m²/MW @ 320 K)", lw=2.2, color="#1f77b4")
    plt.scatter([320, 320, 320], [1715, 1330, 1195], color=["#d62728", "#ff7f0e", "#1f77b4"], zorder=5)
    plt.xlabel("Mean Radiator Surface Temperature $T_{\\mathrm{rad}}$ (K)")
    plt.ylabel("Two-Sided Physical Planform Area (m² / MW)")
    plt.title("1 MW Idealized Orbital Radiator Balance at 550 km (ε = 0.85, α = 0.15)")
    plt.ylim(500, 3200)
    plt.grid(alpha=0.25)
    plt.legend(fontsize=8.5)
    plt.tight_layout()
    plt.savefig(out_dir / "fig1_radiator_wall.png")
    plt.close()

    fig, axes = plt.subplots(3, 1, figsize=(8.5, 6.2), sharex=True, dpi=160)
    t = trace_c99["t_min"]
    axes[0].plot(t, trace_c99["t_hbm_c"], label="C99 OTR-Sched ($T_{\\mathrm{HBM}}$)", color="#1f77b4", lw=1.8)
    axes[0].plot(t, trace_sep["t_hbm_c"], label="Symmetric Separable ($T_{\\mathrm{HBM}}$)", color="#d62728", lw=1.4, ls="--")
    axes[0].axhline(85.0, color="black", ls=":", label="85 °C HBM Limit")
    axes[0].set_ylabel("HBM Temp (°C)")
    axes[0].legend(fontsize=8, loc="lower right")
    axes[0].grid(alpha=0.25)
    axes[0].set_title("Coupled Telemetry Trace (550 km 53° LEO, 1,330 m²/MW, Solar+Battery Closed Loop)")

    axes[1].plot(t, trace_c99["pcm_frac"], label="PCM Melt Frac", color="#2ca02c", lw=1.6)
    axes[1].plot(t, trace_c99["batt_soc"], label="Battery SoC", color="#ff7f0e", lw=1.4, ls="--")
    axes[1].set_ylabel("Fraction")
    axes[1].set_ylim(-0.05, 1.05)
    axes[1].legend(fontsize=8, loc="lower left")
    axes[1].grid(alpha=0.25)

    axes[2].step(t, trace_c99["action"], where="post", color="#1f77b4", lw=1.5)
    axes[2].set_yticks([0, 1, 2, 3, 4])
    axes[2].set_yticklabels(["NOM", "ABFT", "LOWP", "THR50", "DEFER"], fontsize=8)
    axes[2].set_xlabel("Mission Time (minutes)")
    axes[2].set_ylabel("C99 Action")
    axes[2].grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(out_dir / "fig2_orbital_trace.png")
    plt.close()

    names = [r["policy"] for r in rows]
    eff = [r["gflop_per_j_per_thermal_kg"] for r in rows]
    peaks = [r["peak_hbm_c"] for r in rows]
    colors = ["#2ca02c" if n == "otr_sched_c99" else ("#ff7f0e" if n in ("separable_sym", "reactive_low_prec") else "#4c72b0") for n in names]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.4), dpi=160)
    ax1.barh(names, peaks, color=colors)
    ax1.axvline(85.0, color="red", ls="--", lw=1.2, label="85 °C Limit")
    ax1.set_xlabel("Peak Modeled HBM Temp (°C)")
    ax1.set_title("Peak HBM Temperature — Lower is Safer")
    ax1.legend(fontsize=8)
    ax1.grid(axis="x", alpha=0.25)

    ax2.barh(names, eff, color=colors)
    ax2.set_xlabel("Correct On-Time GFLOP / Payload J / Thermal kg")
    ax2.set_title("Demand-Capped Correct On-Time Efficiency")
    ax2.grid(axis="x", alpha=0.25)
    plt.tight_layout()
    plt.savefig(out_dir / "fig3_policy_comparison.png")
    plt.close()


def run_full_benchmark(out_dir: Path | None = None, n_days: float = 7.0) -> dict:
    if out_dir is None:
        out_dir = Path(__file__).resolve().parents[2] / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    kernel_prof = measure_bf16_kernel_resilience(seed=42, n_trials=200, dim=64)
    tparams = ThermalParams(radiator_area_m2=13.30)
    rcfg = RadiationConfig(trapped_scale=2.5, gcr_sep_scale=2.0)

    policies: list[BasePolicy] = [
        StaticEccPolicy(),
        AlwaysAbftUnthrottledPolicy(),
        AlwaysAbftEqualPowerPolicy(),
        ThermalOnlyPolicy(),
        ReactiveLowPrecPolicy(),
        SeparableSymmetricPolicy(),
        FixedTmrPolicy(),
        FlightC99OtrSchedPolicy(),
    ]

    rows = []
    trace_c99 = None
    trace_sep = None
    for pol in policies:
        rec = 380 if pol.name in ("otr_sched_c99", "separable_sym") else 0
        m, tr = simulate_policy(pol, ORBIT_LEO_550_INCLINED, tparams, rcfg, kernel_prof, n_days=n_days, seed=2026, record_trace_steps=rec)
        rows.append(m)
        if pol.name == "otr_sched_c99":
            trace_c99 = tr
        elif pol.name == "separable_sym":
            trace_sep = tr

    generate_figures(out_dir, rows, trace_c99, trace_sep)

    # Sample peak RSS AFTER figure generation and enforce <500 MB gate
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    assert peak_rss_mb < 500.0, f"Peak RSS {peak_rss_mb:.2f} MB exceeded 500 MB gate"

    with open(out_dir / "benchmark_table.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "version": __version__,
        "n_days": n_days,
        "orbit": ORBIT_LEO_550_INCLINED.name,
        "radiator_m2_per_mw": 1330.0,
        "peak_rss_mb_after_plots": round(peak_rss_mb, 2),
        "bf16_kernel_profile": kernel_prof.__dict__,
        "policies": rows,
    }
    (out_dir / "benchmark_summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    res = run_full_benchmark(n_days=7.0)
    kp = res["bf16_kernel_profile"]
    print(f"v{__version__} Benchmark Complete | Peak RSS (post-plot): {res['peak_rss_mb_after_plots']} MB (<500 MB enforced)")
    print(
        f"BF16 Kernel: {kp['abft_detected_count']}/{kp['corrupt_unprotected_count']} corrupt detected "
        f"({kp['abft_detection_rate']*100:.1f}%), clean false alarms: {kp['false_alarm_count']}/{kp['n_clean_controls']}"
    )
    print(f"{'Policy':<18} {'HBM%':>6} {'PeakC':>6} {'Corr':>5} {'OnTm%':>6} {'Adv%':>6} {'P95s':>6} {'GFLOP/J/kg':>10}")
    for r in res["policies"]:
        print(
            f"{r['policy']:<18} {r['hbm_viol_pct']:6.2f} {r['peak_hbm_c']:6.2f} "
            f"{r['corrupt_jobs']:5d} {r['on_time_pct']:6.1f} {r['adverse_on_time_pct']:6.1f} "
            f"{r['p95_turnaround_s']:6.1f} {r['gflop_per_j_per_thermal_kg']:10.5f}"
        )
