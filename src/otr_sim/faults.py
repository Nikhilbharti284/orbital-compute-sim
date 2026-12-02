"""BF16-emulated GEMM & Attention fault-injection benchmark with software ABFT / finite guard.

Audit Fix 4 improvements:
- Evaluates across multiple independent random input matrices (not 1 fixed matrix).
- Injects across sign, exponent, mantissa, and 2-bit MBU strata on BF16-rounded storage outputs.
- Explicitly measures clean-run false-alarm rate alongside conditional detection & escape counts.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


def to_bf16_emulated(arr: np.ndarray) -> np.ndarray:
    """Round-to-nearest-even BF16 emulation stored in float32 (low 16 bits zeroed)."""
    u32 = arr.astype(np.float32).view(np.uint32)
    rounding_bias = np.uint32(0x7FFF) + ((u32 >> np.uint32(16)) & np.uint32(1))
    bf16_u32 = (u32 + rounding_bias) & np.uint32(0xFFFF0000)
    return bf16_u32.view(np.float32)


def inject_bf16_bitflip(arr_bf16: np.ndarray, rng: np.random.Generator, stratum: str) -> np.ndarray:
    """Inject bit-flip into BF16-rounded tensor (bits 16..31 only; low 16 bits stay 0)."""
    out = arr_bf16.copy()
    flat = out.view(np.uint32).ravel()
    idx = int(rng.integers(0, flat.size))
    if stratum == "sign":
        flat[idx] ^= np.uint32(1 << 31)
    elif stratum == "exponent":
        bit = int(rng.integers(23, 31))
        flat[idx] ^= np.uint32(1 << bit)
    elif stratum == "mantissa":
        bit = int(rng.integers(16, 23))
        flat[idx] ^= np.uint32(1 << bit)
    elif stratum == "mbu_2bit":
        bit = int(rng.integers(22, 30))
        flat[idx] ^= np.uint32((1 << bit) | (1 << (bit + 1)))
    else:
        raise ValueError(f"Unknown fault stratum: {stratum}")
    return out


def gemm_abft_check(a: np.ndarray, b: np.ndarray, c: np.ndarray, rtol: float = 2.5e-2) -> bool:
    """Column checksum ABFT: checks ||C * 1 - A * (B * 1)|| and finite values."""
    if not np.all(np.isfinite(c)):
        return True
    ones = np.ones((b.shape[1], 1), dtype=np.float64)
    lhs = c.astype(np.float64) @ ones
    rhs = a.astype(np.float64) @ (b.astype(np.float64) @ ones)
    err = float(np.linalg.norm(lhs - rhs))
    ref = float(np.linalg.norm(rhs)) + 1e-6
    return (err / ref) > rtol


def attention_finite_guard(scores: np.ndarray, probs: np.ndarray, out: np.ndarray) -> bool:
    """Lightweight finite/range guard (subset of full ATTNChecker)."""
    if not (np.all(np.isfinite(scores)) and np.all(np.isfinite(probs)) and np.all(np.isfinite(out))):
        return True
    if float(np.max(np.abs(scores))) > 1e4:
        return True
    row_sums = np.sum(probs, axis=-1)
    return float(np.max(np.abs(row_sums - 1.0))) > 1e-2


@dataclass(frozen=True)
class KernelResilienceProfile:
    n_trials: int
    n_clean_controls: int
    false_alarm_count: int
    corrupt_unprotected_count: int
    abft_detected_count: int
    abft_escaped_count: int
    sdc_rate_unprotected: float
    abft_detection_rate: float
    false_alarm_rate: float
    exponent_sdc_rate: float
    mantissa_sdc_rate: float


def measure_bf16_kernel_resilience(seed: int = 42, n_trials: int = 200, dim: int = 64) -> KernelResilienceProfile:
    """Empirically measure BF16-stored GEMM+Attention SDC, ABFT detection, and false-alarm rates."""
    rng = np.random.default_rng(seed)
    scale = 1.0 / np.sqrt(float(dim))

    # 1. Clean control runs (measure false alarm rate across 20 distinct random inputs)
    n_clean = 20
    false_alarms = 0
    for _ in range(n_clean):
        a = to_bf16_emulated(rng.standard_normal((dim, dim), dtype=np.float32) * 0.25)
        b = to_bf16_emulated(rng.standard_normal((dim, dim), dtype=np.float32) * 0.25)
        v = to_bf16_emulated(rng.standard_normal((dim, dim), dtype=np.float32) * 0.25)
        c_bf16 = to_bf16_emulated((a.astype(np.float32) @ b.astype(np.float32)))
        s = c_bf16.astype(np.float64) * scale
        s_sh = s - np.max(s, axis=-1, keepdims=True)
        p = np.exp(s_sh) / np.sum(np.exp(s_sh), axis=-1, keepdims=True)
        o = p @ v.astype(np.float64)
        if gemm_abft_check(a, b, c_bf16) or attention_finite_guard(s, p, o):
            false_alarms += 1

    # 2. Fault-injected runs across rotating independent input matrices
    strata_choices = ["sign", "exponent", "mantissa", "mbu_2bit"]
    strata_probs = [0.10, 0.40, 0.30, 0.20]

    corrupt_unprot = 0
    abft_caught = 0
    abft_escaped = 0
    exp_tot = exp_sdc = 0
    man_tot = man_sdc = 0

    for t in range(n_trials):
        if t % 10 == 0:
            a = to_bf16_emulated(rng.standard_normal((dim, dim), dtype=np.float32) * 0.25)
            b = to_bf16_emulated(rng.standard_normal((dim, dim), dtype=np.float32) * 0.25)
            v = to_bf16_emulated(rng.standard_normal((dim, dim), dtype=np.float32) * 0.25)
            c_clean = to_bf16_emulated(a.astype(np.float32) @ b.astype(np.float32))
            s_gold = c_clean.astype(np.float64) * scale
            s_sh = s_gold - np.max(s_gold, axis=-1, keepdims=True)
            p_gold = np.exp(s_sh) / np.sum(np.exp(s_sh), axis=-1, keepdims=True)
            o_gold = p_gold @ v.astype(np.float64)
            gold_norm = float(np.linalg.norm(o_gold)) + 1e-9

        stratum = str(rng.choice(strata_choices, p=strata_probs))
        c_fault = inject_bf16_bitflip(c_clean, rng, stratum)
        with np.errstate(over="ignore", invalid="ignore"):
            s_fault = c_fault.astype(np.float64) * scale
            s_max = np.max(s_fault, axis=-1, keepdims=True)
            p_fault = np.exp(s_fault - s_max)
            p_fault = p_fault / np.sum(p_fault, axis=-1, keepdims=True)
            o_fault = p_fault @ v.astype(np.float64)

        is_corrupt = (not np.all(np.isfinite(o_fault))) or (
            float(np.linalg.norm(o_fault - o_gold)) / gold_norm > 0.01
        )
        detected = gemm_abft_check(a, b, c_fault) or attention_finite_guard(s_fault, p_fault, o_fault)

        if is_corrupt:
            corrupt_unprot += 1
            if detected:
                abft_caught += 1
            else:
                abft_escaped += 1

        if stratum == "exponent":
            exp_tot += 1
            exp_sdc += int(is_corrupt)
        elif stratum == "mantissa":
            man_tot += 1
            man_sdc += int(is_corrupt)

    return KernelResilienceProfile(
        n_trials=n_trials,
        n_clean_controls=n_clean,
        false_alarm_count=false_alarms,
        corrupt_unprotected_count=corrupt_unprot,
        abft_detected_count=abft_caught,
        abft_escaped_count=abft_escaped,
        sdc_rate_unprotected=corrupt_unprot / n_trials,
        abft_detection_rate=(abft_caught / corrupt_unprot) if corrupt_unprot > 0 else 0.0,
        false_alarm_rate=false_alarms / n_clean,
        exponent_sdc_rate=(exp_sdc / exp_tot) if exp_tot > 0 else 0.0,
        mantissa_sdc_rate=(man_sdc / man_tot) if man_tot > 0 else 0.0,
    )
