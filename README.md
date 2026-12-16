# OrbitalCompute-Sim & `libotr_sched`

**Reproducible CPU-Only Orbital Thermo-Radiation AI Compute Benchmark & Host-Tested Bounded C99 Scheduler Prototype**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![C99 Prototype](https://img.shields.io/badge/C99-Zero--Alloc%20%7C%202--of--3%20CRC32C-blue.svg)](c_flight/otr_sched.c)
[![Peak RSS](https://img.shields.io/badge/Post--Plot%20RSS-89.8%20MB-brightgreen.svg)](results/benchmark_summary.json)

`OrbitalCompute-Sim` pairs a **host-tested, zero-allocation C99 bounded-horizon scheduler prototype (`libotr_sched`)** (with NASA F Prime and NASA cFS interface sketches) with a **CPU-only orbital thermal, solar/battery, synthetic radiation, and BF16 fault-injection benchmark**.

The [published v1.1.1 baseline](https://github.com/Nikhilbharti284/orbital-compute-sim/releases/tag/v1.1.1)
is commit [`9d05d60`](https://github.com/Nikhilbharti284/orbital-compute-sim/commit/9d05d6039e2a3cb56baede1547ded3c2b701dd0f).
The [civilian EO evaluation](docs/RMIT_EVALUATION.md) was added later on main.

The **89.8 MB** badge rounds `peak_rss_mb_after_plots = 89.84` MB from
[`results/benchmark_summary.json`](results/benchmark_summary.json). It measures
host process memory after plotting the archived seven-day benchmark. The
archived output retains its original producer version. The
[policy table](results/benchmark_table.csv) reports equal on-time completion
(75.9%) for C99 and the symmetric reactive comparator, with peak modeled
HBM temperatures of 66.49 °C and 67.95 °C, respectively.

---

## Verified Benchmark Results (7-Day Paired-Seed 550 km, 53° LEO, 1,330 m²/MW)

Executed via `PYTHONPATH=src python3 -m otr_sim.benchmark` driving the compiled x86-64 C99 shared library (`c_flight/libotr.so`) via `ctypes`, with a real FIFO `JobRecord` queue (demand-capped: credited FLOPs ≤ released FLOPs), closed solar-array + battery SoC balance, and paired per-slot random variates:

| Policy | HBM >85 °C (%) | Peak HBM (°C) | Corrupt Jobs | On-Time (%) | Adverse On-Time (%) | Censored P95 (s) | Correct On-Time (`GFLOP/J/thermal-kg`) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `static_ecc` | 0.00 | 58.21 | 0 | 100.0 | 100.0 | 30.0 | 0.07783 |
| `always_abft_11kw` *(unthrottled stress)* | 1.15 | 97.97 | 0 | 81.9 | 65.9 | 1,320.0 | 0.03639 |
| `always_abft_10kw` *(equal bus power)* | 0.00 | 79.87 | 0 | 100.0 | 99.9 | 720.0 | 0.04505 |
| `thermal_only` | 0.00 | 58.21 | 0 | 100.0 | 100.0 | 30.0 | 0.07783 |
| `reactive_low_prec` *(3-rule reactive)* | 0.00 | 67.95 | 0 | 73.1 | 56.3 | 1,920.0 | 0.04775 |
| `separable_sym` *(symmetric separable)* | 0.00 | 67.95 | 0 | 75.9 | 57.8 | 1,890.0 | 0.05759 |
| `fixed_tmr_ideal` *(idealized 1/3 rate)* | 0.00 | 79.87 | 0 | 0.4 | 0.3 | 206,430.0 | 0.00018 |
| **`otr_sched_c99` (C99 prototype)** | **0.00** | **66.49** | **0** | **75.9** | **57.8** | **1,890.0** | **0.05758** |

### Explicit Scope & Limitations
- **Host-tested C99 prototype:** Compiled with `-std=c99 -Os -Wall -Wextra -Werror -Wpedantic -Wconversion -Wshadow -Wstrict-prototypes -Wmissing-prototypes -Wvla -fno-common` on x86-64 Linux ([`96 B` 2-of-3 CRC-32C context, `288 B` input, `28 B` telemetry](c_flight/otr_sched.h)). Not flight-qualified; target WCET on GR740/Cortex-R, CBMC/libFuzzer execution, and full F Prime / cFS deployment builds remain open qualification work.
- **Fault management and observability**
  - `REARM` from `SAFE_HOLD`/`SEL_POWER_ISOLATE` now requires a **fresh monotonic `rearm_seq`** plus healthy prerequisites (`READY` asserted, `HEARTBEAT_LOST` clear, `temp <= release`).
  - `SEFI_WARM_REBOOT` uses an **idempotent `reset_pending` latch** so repeated ticks prior to `reset_timeout` do not prematurely consume retry attempts.
  - `otr_input` now observes **PCM melt fraction (`pcm_pct`)** and **battery SoC (`batt_pct`)**, and shares one unified action/work table (`100 / 88 / 86 / 50 / 0`) with Python.
- **Radiation & Kernel Scope:** `radiation.py` uses a parameterized synthetic geographic hazard field (separate trapped SAA & polar GCR/SEP scaling), not an AP9/AE9 transport run. `faults.py` evaluates BF16-rounded operands/outputs across 200 fault injections ([9/9 detected corruptions and 0/20 clean-control false alarms](results/benchmark_summary.json)) using a column-checksum ABFT + finite/range guard.
- **Mass Denominator:** `GFLOP/J/thermal-kg` normalizes by modeled payload electrical energy and declared thermal subsystem mass (5 kg/m² radiator + PCM with 25% enclosure allowance), not whole-spacecraft mass.

---

## Civilian smallsat evaluation

The [five-minute synthetic EO replay](docs/RMIT_EVALUATION.md) compares C99,
a reactive policy and an offline completion bound. Under strict deadline and
reserve criteria they pass 0, 4 and 5 of nine paired cases, respectively.
The [reproduction guide](docs/REPRODUCTION.md) separates the current comparison
from the frozen two-policy reference and explains how to supply a custom trace.

## Quickstart

Use a full Linux clone with GCC, G++, Make and Python 3.10 or newer.
Install the test dependencies with `python3 -m pip install -e '.[dev]'`
in a virtual environment. The EO scripts themselves need only the standard
library and a rebuilt C core.

```bash
make -B -C c_flight all check cpp-hil
python3 -m pytest -q
python3 examples/rmit_eo/offline_bound.py
python3 evaluation/reproduce.py --out ../civilian-eo-reproduction

# Optional separate seven-day benchmark. Regenerates results and plots.
PYTHONPATH=src python3 -m otr_sim.benchmark
```

---

## Repository Layout

- `c_flight/` — Bounded C99 scheduler prototype (`otr_sched.c/h`), 24-byte big-endian CRC-32C private wire codec (`otr_wire.c/h`), `bench.c`, `fuzz_wire.c`, `proof.c`, `golden.csv`, `replay.py`, and NASA F Prime / cFS interface sketches (`adapters/`).
- `src/otr_sim/` — Idealized orbital geometry & numerical Lambertian albedo (`orbit.py`), 4-node RK4 thermal/FinFET-leakage/PCM ODE (`thermal.py`), synthetic SAA + GCR hazard field (`radiation.py`), BF16-rounded GEMM/Attention fault injection (`faults.py`), symmetric comparators (`baselines.py`), and FIFO benchmark + plotting (`benchmark.py`).
- `tests/test_suite.py` — 8 automated tests covering idealized radiator sizing, RK4 energy balance, hand-solvable FIFO queue accounting, multi-tick C99 FDIR safety invariants, PCM/battery observability, and clean-control BF16 fault injection.
- `results/` — Reproducible `benchmark_summary.json`, `benchmark_table.csv`, and 3 figures (`fig1_radiator_wall.png`, `fig2_orbital_trace.png`, `fig3_policy_comparison.png`).
- `docs/orbital-ai-thermal-radiation-study.md` — Design and literature review with 53 references.

---

## Author & Citation

**Nikhil Bharti** — Independent Open-Source Systems & Security Researcher, Una, Himachal Pradesh, India  
ORCID: `0009-0006-3130-9141` | GitHub: `@Nikhilbharti284` | License: MIT (`CITATION.cff` included)
