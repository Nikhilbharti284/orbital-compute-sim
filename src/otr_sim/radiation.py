"""Synthetic geographic LEO radiation hazard field with separate trapped-proton and GCR/SEP populations.

Event basis (v1.1.0 Audit Fix 4):
- Uses ONE dimensionally consistent physical event basis:
  Trapped SAA protons + polar GCR/SEP flux (cm^-2 s^-1) folded with scalar sensitivity cross-sections
  (anchored to Jetson Orin NX 480 MeV SEU/SEFI & Google Trillium v6e unflagged HBM mismatch).
- Trapped SAA and GCR/SEP populations scale independently; SAA mask uses the scaled trapped flux.
- Explicit disclaimer: this is a parameterized synthetic geographic field for controller benchmarking,
  not an AP9/AE9 energy-spectrum transport calculation.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class RadiationConfig:
    sigma_seu_cm2: float = 3.90e-9
    sigma_upset_live_cm2: float = 8.30e-10  # Live-tensor upset cross-section (Trillium anchor)
    sigma_sefi_cm2: float = 1.59e-9
    n_accelerators: int = 10
    flux_quiet_cm2_s: float = 1.5
    flux_saa_peak_cm2_s: float = 3.5e3
    flux_polar_gcr_cm2_s: float = 85.0
    trapped_scale: float = 1.0              # Scales trapped SAA protons independently
    gcr_sep_scale: float = 1.0              # Scales polar GCR/SEP independently (e.g. solar storm)
    saa_threshold_cm2_s: float = 400.0


def compute_radiation_profile(
    lat_deg: np.ndarray,
    lon_deg: np.ndarray,
    altitude_km: float = 550.0,
    cfg: RadiationConfig = RadiationConfig(),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute synthetic particle flux (cm^-2 s^-1), SAA mask, and normalized risk [0..1000]."""
    alt_scale = math.exp((altitude_km - 550.0) / 140.0)

    # Trapped SAA lobe (scaled independently)
    dlat = (lat_deg - (-28.0)) / 18.0
    dlon = ((lon_deg - (-45.0) + 180.0) % 360.0 - 180.0) / 36.0
    flux_saa = cfg.flux_saa_peak_cm2_s * cfg.trapped_scale * alt_scale * np.exp(-0.5 * (dlat ** 2 + dlon ** 2))

    # High-latitude GCR / polar SEP population (scaled independently)
    polar_weight = 1.0 / (1.0 + np.exp(-(np.abs(lat_deg) - 56.0) / 4.5))
    flux_polar = cfg.flux_polar_gcr_cm2_s * cfg.gcr_sep_scale * polar_weight

    flux_total = cfg.flux_quiet_cm2_s + flux_saa + flux_polar
    saa_mask = (flux_saa >= cfg.saa_threshold_cm2_s).astype(np.int32)

    log_f = np.log10(np.maximum(1.0, flux_total))
    risk_0_1000 = np.clip((log_f / 3.8) * 1000.0, 0.0, 1000.0).astype(np.int32)
    return flux_total, saa_mask, risk_0_1000


def step_event_rates_hz(flux_cm2_s: float, cfg: RadiationConfig = RadiationConfig()) -> tuple[float, float, float]:
    """Return (lambda_seu_hz, lambda_live_upset_hz, lambda_sefi_hz) for the 10-chip module."""
    scale = cfg.n_accelerators * flux_cm2_s
    return (
        scale * cfg.sigma_seu_cm2,
        scale * cfg.sigma_upset_live_cm2,
        scale * cfg.sigma_sefi_cm2,
    )
