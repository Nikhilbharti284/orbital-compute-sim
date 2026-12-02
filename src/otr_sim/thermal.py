"""4-Node Coupled Electro-Thermal Orbital AI Node Model (RK4 integrator).

Nodes:
1. Die Junction (T_j): dynamic power + exponential subthreshold FinFET leakage
2. HBM3 Stack (T_hbm): tracks 85 C refresh/throttling cliff
3. Phase-Change Material Buffer (H_pcm): isothermal melting plateau (200 kJ/kg)
4. Two-Sided Deployable Radiator (T_rad): Stefan-Boltzmann radiative rejection to deep space
"""
from __future__ import annotations
from dataclasses import dataclass
import math
from .orbit import STEFAN_BOLTZMANN


@dataclass(frozen=True)
class ThermalParams:
    # Scaled to a 10 kW compute module (1/100th of 1 MW reference node; linear scaling)
    p_nominal_w: float = 10_000.0
    p_idle_w: float = 800.0
    p_leak_ref_w: float = 650.0        # Leakage at T_ref = 330 K
    t_leak_ref_k: float = 330.0
    leak_gamma: float = 0.028          # Exponential FinFET leakage slope (K^-1)

    # Radiator sizing: 13.30 m^2 = 1,330 m^2/MW (energy-average sizing @ 320 K inclined LEO)
    radiator_area_m2: float = 13.30
    eps_ir: float = 0.85

    # Thermal capacitances (J/K)
    c_j: float = 8.0e3
    c_hbm: float = 1.2e4
    c_rad: float = 2.6e5

    # Thermal conductances (W/K)
    k_j_hbm: float = 220.0
    k_j_rad: float = 290.0
    k_hbm_rad: float = 170.0
    k_pcm_rad: float = 750.0

    # PCM thermal buffer (active mass: 30 kg = 3,000 kg/MW -> 6 MJ latent storage)
    pcm_mass_kg: float = 30.0
    pcm_latent_j_kg: float = 200_000.0
    pcm_cp_j_kg_k: float = 2_200.0
    pcm_t_melt_k: float = 321.15       # 48.0 C melting plateau (below 85 C HBM cliff)

    # Limits
    t_hbm_limit_c: float = 85.0
    t_j_limit_c: float = 100.0

    @property
    def pcm_latent_j(self) -> float:
        return self.pcm_mass_kg * self.pcm_latent_j_kg

    @property
    def radiator_mass_kg(self) -> float:
        return 5.0 * self.radiator_area_m2  # 5 kg/m^2 planform

    @property
    def declared_thermal_mass_kg(self) -> float:
        return self.radiator_mass_kg + 1.25 * self.pcm_mass_kg  # +25% PCM enclosure


@dataclass
class ThermalState:
    t_j_k: float = 330.0
    t_hbm_k: float = 326.0
    h_pcm_j: float = 0.0        # Enthalpy relative to solid at T_melt (0..L_pcm = melting plateau)
    t_rad_k: float = 318.0
    total_energy_in_j: float = 0.0
    total_energy_out_j: float = 0.0

    def pcm_temp_k(self, p: ThermalParams) -> float:
        if p.pcm_mass_kg <= 0.0:
            return self.t_rad_k
        c_sens = p.pcm_mass_kg * p.pcm_cp_j_kg_k
        if self.h_pcm_j < 0.0:
            return p.pcm_t_melt_k + self.h_pcm_j / c_sens
        if self.h_pcm_j <= p.pcm_latent_j:
            return p.pcm_t_melt_k
        return p.pcm_t_melt_k + (self.h_pcm_j - p.pcm_latent_j) / c_sens

    def pcm_melt_fraction(self, p: ThermalParams) -> float:
        if p.pcm_latent_j <= 0.0:
            return 0.0
        return max(0.0, min(1.0, self.h_pcm_j / p.pcm_latent_j))

    @property
    def t_j_c(self) -> float:
        return self.t_j_k - 273.15

    @property
    def t_hbm_c(self) -> float:
        return self.t_hbm_k - 273.15

    @property
    def t_rad_c(self) -> float:
        return self.t_rad_k - 273.15


def chip_power_w(p_dyn_w: float, t_j_k: float, p: ThermalParams) -> float:
    """Dynamic + temperature-dependent exponential FinFET subthreshold leakage power."""
    if p_dyn_w <= 0.0:
        return p.p_idle_w
    leak = p.p_leak_ref_w * math.exp(min(4.0, p.leak_gamma * (t_j_k - p.t_leak_ref_k)))
    return p_dyn_w + leak


def step_thermal_rk4(
    st: ThermalState,
    p_dyn_w: float,
    q_abs_w_m2: float,
    dt_s: float,
    p: ThermalParams,
    substeps: int = 6,
) -> tuple[float, float]:
    """Advance 4-node electro-thermal ODE by dt_s using RK4 substeps.

    Returns (actual_electrical_power_w, net_radiated_w) averaged over the step.
    """
    h = dt_s / substeps
    e_in_step = 0.0
    e_out_step = 0.0

    def pcm_temp_from_h(h_j: float) -> float:
        if p.pcm_mass_kg <= 0.0:
            return st.t_rad_k
        c_sens = p.pcm_mass_kg * p.pcm_cp_j_kg_k
        if h_j < 0.0:
            return p.pcm_t_melt_k + h_j / c_sens
        if h_j <= p.pcm_latent_j:
            return p.pcm_t_melt_k
        return p.pcm_t_melt_k + (h_j - p.pcm_latent_j) / c_sens

    def derivs(tj: float, th: float, hp: float, tr: float):
        p_tot = chip_power_w(p_dyn_w, tj, p)
        # 80% dissipated in logic die, 20% in HBM3 stack (refresh rises above 85 C)
        hbm_refresh_penalty = 1.0 + (0.18 if th > 358.15 else 0.0)
        q_die = 0.80 * p_tot
        q_hbm = 0.20 * p_tot * hbm_refresh_penalty

        t_pcm = pcm_temp_from_h(hp) if p.pcm_mass_kg > 0.0 else tr
        q_pcm_in = p.k_pcm_rad * (tr - t_pcm) if p.pcm_mass_kg > 0.0 else 0.0

        q_rad_emit = 2.0 * p.radiator_area_m2 * p.eps_ir * STEFAN_BOLTZMANN * (tr ** 4)
        q_rad_abs = p.radiator_area_m2 * q_abs_w_m2
        q_rad_net = q_rad_emit - q_rad_abs

        dtj = (q_die - p.k_j_hbm * (tj - th) - p.k_j_rad * (tj - tr)) / p.c_j
        dth = (q_hbm + p.k_j_hbm * (tj - th) - p.k_hbm_rad * (th - tr)) / p.c_hbm
        dhp = q_pcm_in
        dtr = (p.k_j_rad * (tj - tr) + p.k_hbm_rad * (th - tr) - q_pcm_in - q_rad_net) / p.c_rad
        return dtj, dth, dhp, dtr, (q_die + q_hbm), q_rad_net

    tj, th, hp, tr = st.t_j_k, st.t_hbm_k, st.h_pcm_j, st.t_rad_k
    for _ in range(substeps):
        k1 = derivs(tj, th, hp, tr)
        k2 = derivs(tj + 0.5 * h * k1[0], th + 0.5 * h * k1[1], hp + 0.5 * h * k1[2], tr + 0.5 * h * k1[3])
        k3 = derivs(tj + 0.5 * h * k2[0], th + 0.5 * h * k2[1], hp + 0.5 * h * k2[2], tr + 0.5 * h * k2[3])
        k4 = derivs(tj + h * k3[0], th + h * k3[1], hp + h * k3[2], tr + h * k3[3])

        tj += (h / 6.0) * (k1[0] + 2.0 * k2[0] + 2.0 * k3[0] + k4[0])
        th += (h / 6.0) * (k1[1] + 2.0 * k2[1] + 2.0 * k3[1] + k4[1])
        hp += (h / 6.0) * (k1[2] + 2.0 * k2[2] + 2.0 * k3[2] + k4[2])
        tr += (h / 6.0) * (k1[3] + 2.0 * k2[3] + 2.0 * k3[3] + k4[3])

        p_in = (k1[4] + 2.0 * k2[4] + 2.0 * k3[4] + k4[4]) / 6.0
        q_out = (k1[5] + 2.0 * k2[5] + 2.0 * k3[5] + k4[5]) / 6.0
        e_in_step += p_in * h
        e_out_step += q_out * h

    st.t_j_k, st.t_hbm_k, st.h_pcm_j, st.t_rad_k = tj, th, hp, tr
    st.total_energy_in_j += e_in_step
    st.total_energy_out_j += e_out_step
    return e_in_step / dt_s, e_out_step / dt_s


def stored_thermal_energy_j(st: ThermalState, p: ThermalParams) -> float:
    """Total internal thermal energy (relative to 0 K / PCM solid melt baseline) for conservation checks."""
    return p.c_j * st.t_j_k + p.c_hbm * st.t_hbm_k + p.c_rad * st.t_rad_k + st.h_pcm_j
