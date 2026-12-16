# OrbitalCompute-Sim · Civilian Earth observation

## 1. Intended application and benefits to researchers or industry

How many image-processing jobs can a payload finish before their deadlines
while preserving battery reserve through loss of sunlight? Researchers can
[replay a public or synthetic workload](REPRODUCTION.md#current-replay-and-optional-traces)
to identify when a different scheduling policy might help. The demo processes
job descriptions without imagery or mission telemetry.

## 2. Current stage of development and independent validation

The [published v1.1.1 prototype](https://github.com/Nikhilbharti284/orbital-compute-sim/releases/tag/v1.1.1)
includes the host-tested C99 scheduler. The subsequent five-minute
[synthetic replay](../examples/rmit_eo/trace.json) uses ten 30-second slots.
A strict pass requires all deadlines met, no reserve crossing and no unserved idle load.

| Policy | On time | Compute energy | Minimum reserve margin | Strict cases passed |
|---|---:|---:|---:|---:|
| C99 | 3/5 | 348 J | +252 J | 0/9 |
| Reactive | 5/5 | 744 J | −144 J | 4/9 |
| [Offline upper bound](../examples/rmit_eo/offline_bound.py) | 5/5 | 600 J | 0 J | 5/9 |

The final column varies initial charge and compute power. At nominal settings,
starting margin plus solar input less idle load leaves 420 + 1,680 − 1,500 = **600 J**. With
hindsight, five low-precision, three throttled and two deferred slots use
every available joule. Without low precision, all five jobs require at least
720 J. Inference accuracy is unmeasured. The gap motivates testing battery-aware
policies with thermal feedback. It establishes no algorithmic superiority.

The external temperature trace is prescribed. Throttling receives 0 °C
cooling credit. C99 extrapolates the latest slope over 20 slots. Early rises
of +1.8 and +2.2 °C/slot drive deferrals affecting `tile-a` and `tile-b`.
C99 has no battery lookahead. Even with a reserve below 20%, active work
requires a starting charge of at least 201 permille (20.1%).

All 768 single-bit checks, three two-replica quorum-loss checks and the
10,000-tick simulated rail test are **software-only**. There have been
**zero independent laboratory or academic validations**.
[Reproduction instructions](REPRODUCTION.md) cover both the frozen reference
and the current comparison.

## 3. Previous research or industry collaborations

Nikhil Bharti developed this project independently. There have been no prior
institutional research or industry collaborations.

## 4. Indicative scope, deliverables, and costs

The public self-serve demo is free. A tailored study can compare policies on
one agreed trace and deliver reproducible inputs, results and a short report
on assumptions and limitations. Scope, schedule and costs are agreed
separately after reviewing the inputs.
