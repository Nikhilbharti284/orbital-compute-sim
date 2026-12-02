"""Orbital mechanics, eclipse geometry, and exact Lambertian Earth albedo/IR view factors.

Implements the exact two-sided local-horizontal radiator flux model from Section 1 of
orbital-ai-thermal-radiation-study.md:
- 550 km circular LEO (inclination 53 deg, beta=0 deg or general beta)
- Ideal 550 km Dawn-Dusk SSO (beta=90 deg)
- Sentinel-1A (NORAD 39634, 693 km, 98.159 deg, period 98.641 min)
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np

R_EARTH_KM = 6371.0
MU_EARTH_KM3_S2 = 398600.44
OMEGA_EARTH_RAD_S = 7.2921159e-5
SOLAR_FLUX_W_M2 = 1361.0
EARTH_IR_W_M2 = 239.0
ALBEDO_DEFAULT = 0.30
STEFAN_BOLTZMANN = 5.670374419e-8


@dataclass(frozen=True)
class OrbitSpec:
    name: str
    altitude_km: float
    inclination_deg: float
    beta_deg: float
    raan0_deg: float = 0.0

    @property
    def radius_km(self) -> float:
        return R_EARTH_KM + self.altitude_km

    @property
    def period_s(self) -> float:
        return 2.0 * math.pi * math.sqrt((self.radius_km ** 3) / MU_EARTH_KM3_S2)

    @property
    def f_nadir(self) -> float:
        return (R_EARTH_KM / self.radius_km) ** 2

    @property
    def eclipse_beta_limit_deg(self) -> float:
        return math.degrees(math.asin(R_EARTH_KM / self.radius_km))


ORBIT_LEO_550_INCLINED = OrbitSpec("leo_550_53deg_beta0", altitude_km=550.0, inclination_deg=53.0, beta_deg=0.0)
ORBIT_SSO_550_TERMINATOR = OrbitSpec("sso_550_dawn_dusk", altitude_km=550.0, inclination_deg=97.6, beta_deg=90.0)
ORBIT_SENTINEL_1A = OrbitSpec("sentinel_1a_693km", altitude_km=693.0, inclination_deg=98.159, beta_deg=82.0, raan0_deg=292.9708)


def lambertian_albedo_factor(
    altitude_km: float,
    cos_solar_zenith: float,
    n_polar: int = 32,
    n_az: int = 64,
) -> float:
    """Gauss-Legendre quadrature for illuminated-Earth Lambertian albedo factor G_nadir.

    Matches Section 1 of orbital-ai-thermal-radiation-study.md:
    G_k = (1/pi) * integral_{visible Earth} max(0, n_k . u) * max(0, n_ground . s) dOmega.
    At 550 km: local noon (cos_sz=1) -> ~0.8418, terminator (cos_sz=0) -> ~0.0252, midnight -> 0.
    """
    r = R_EARTH_KM + altitude_km
    f_nadir = (R_EARTH_KM / r) ** 2
    cos_sz = float(np.clip(cos_solar_zenith, -1.0, 1.0))
    sin_sz = math.sqrt(max(0.0, 1.0 - cos_sz * cos_sz))

    # u_disk = sin^2(theta) in [0, f_nadir]
    nodes, weights = np.polynomial.legendre.leggauss(n_polar)
    u_disk = 0.5 * f_nadir * (nodes + 1.0)
    w_disk = 0.5 * f_nadir * weights

    sin_theta = np.sqrt(u_disk)
    cos_theta = np.sqrt(np.maximum(0.0, 1.0 - u_disk))
    radicand = np.maximum(0.0, R_EARTH_KM ** 2 - (r * sin_theta) ** 2)
    ell = r * cos_theta - np.sqrt(radicand)

    # Ground normal components parallel and perpendicular to local radial axis
    ng_par = (r - ell * cos_theta) / R_EARTH_KM
    ng_perp = (ell * sin_theta) / R_EARTH_KM

    az = np.linspace(0.0, 2.0 * math.pi, n_az, endpoint=False)
    cos_az = np.cos(az)[None, :]  # (1, n_az)

    # n_ground . s = ng_par * cos_sz + ng_perp * sin_sz * cos_az
    dot = ng_par[:, None] * cos_sz + ng_perp[:, None] * sin_sz * cos_az
    avg_pos = np.mean(np.maximum(0.0, dot), axis=1)
    return float(np.sum(w_disk * avg_pos))


def build_albedo_lut(altitude_km: float, n_grid: int = 201) -> tuple[np.ndarray, np.ndarray]:
    """Precompute fast lookup table of G_nadir(cos_solar_zenith) for streaming simulation."""
    xs = np.linspace(-1.0, 1.0, n_grid)
    ys = np.array([lambertian_albedo_factor(altitude_km, float(x), n_polar=32, n_az=64) for x in xs])
    return xs, ys


def compute_absorbed_flux_w_m2(
    orbit: OrbitSpec,
    u_rad: np.ndarray,
    eps: float = 0.85,
    alpha: float = 0.15,
    albedo: float = ALBEDO_DEFAULT,
    lut: tuple[np.ndarray, np.ndarray] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute two-sided absorbed environmental flux q_abs (W/m^2 planform) along orbit angle u.

    Returns (q_abs_w_m2, sunlit_mask, cos_sz).
    """
    beta = math.radians(orbit.beta_deg)
    c = math.cos(beta) * np.cos(u_rad)
    f_nadir = orbit.f_nadir
    umbra_thresh = -math.sqrt(max(0.0, 1.0 - f_nadir))
    sunlit = (c >= umbra_thresh).astype(np.float64)

    # Two-sided local-horizontal panel: zenith face sees Sun when c > 0, nadir face sees Sun when c < 0 (sunlit limb)
    mu_two_sided = np.abs(c) * sunlit
    q_direct = alpha * SOLAR_FLUX_W_M2 * mu_two_sided

    # Nadir face receives Earth IR + Lambertian reflected sunlight
    if lut is None:
        lut = build_albedo_lut(orbit.altitude_km)
    g_nadir = np.interp(c, lut[0], lut[1])
    q_albedo = alpha * albedo * SOLAR_FLUX_W_M2 * g_nadir
    q_earth_ir = np.full_like(u_rad, eps * EARTH_IR_W_M2 * f_nadir, dtype=np.float64)

    q_abs = q_direct + q_albedo + q_earth_ir
    return q_abs, sunlit, c


def ground_track_lat_lon(orbit: OrbitSpec, times_s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fast deterministic circular-orbit ground track (geocentric lat, lon in degrees)."""
    n_rad_s = 2.0 * math.pi / orbit.period_s
    inc = math.radians(orbit.inclination_deg)
    raan0 = math.radians(orbit.raan0_deg)

    u = n_rad_s * times_s
    sin_lat = math.sin(inc) * np.sin(u)
    lat_rad = np.arcsin(np.clip(sin_lat, -1.0, 1.0))

    # Inertial longitude relative to ascending node, minus Earth rotation
    dlon = np.arctan2(math.cos(inc) * np.sin(u), np.cos(u))
    lon_rad = raan0 + dlon - OMEGA_EARTH_RAD_S * times_s
    lon_deg = (np.degrees(lon_rad) + 180.0) % 360.0 - 180.0
    lat_deg = np.degrees(lat_rad)
    return lat_deg, lon_deg


def radiator_area_m2_per_mw(
    t_rad_k: float,
    q_abs_w_m2: float,
    eps: float = 0.85,
) -> float:
    """Two-sided physical planform area (m^2/MW) for a given radiator surface temp & absorbed load."""
    q_emit_two_sided = 2.0 * eps * STEFAN_BOLTZMANN * (t_rad_k ** 4)
    q_net = q_emit_two_sided - q_abs_w_m2
    if q_net <= 0.0:
        return float("inf")
    return 1.0e6 / q_net
