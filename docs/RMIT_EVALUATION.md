# Civilian smallsat compute replay: researcher evaluation

## 1. Intended application and benefit

Replay one smallsat Earth-observation workload, such as screening image tiles
before a finite processing deadline. Compare job completion and energy when
the payload loses sunlight. The bundled scenario is a synthetic, five-minute
excerpt, not an orbital model, device measurement or RMIT mission dataset.

### Use it before commissioning a board test

Start with a public or synthetic payload workload, not a flight controller.
The useful question for an Australian EO lab is: **how many image tiles meet
their deadline if the lab insists on a battery reserve through a short eclipse
segment?** For context, [SmartSat CRC's civilian onboard smoke-detection
work][smoke] had to consider compute limits and transfer constraints. This
project does not run its classifier, process its imagery, or model its
hardware. There is no affiliation with that program.

[Basilisk][bsk] is a broader modular simulation environment, and [NASA NOS3][nos]
models smallsat hardware interfaces for software integration. This replay
covers a narrower earlier decision: compare two scheduling policies against
one supplied workload, publish the exact inputs and inspect the lost jobs and
energy margin. It can complement those tools; it does not replace them.

## 2. Current stage and validation

Host-tested prototype, with a C99 scheduler and standalone C++17
software-in-the-loop rail test. [Baseline release and technical note][release];
[baseline CI at 9d05d60][ci]. The historical make target is named
`cpp-hil`, but no physical device is connected. The core's reported host
mean is not target WCET. Independent lab validation is not claimed.

From the evaluation branch on CPU-only Linux with GCC/G++ and Python 3.10+:

```sh
make -B -C c_flight all && python3 examples/rmit_eo/replay.py
```

The command checks [expected.json][golden] exactly. The C99 policy completes
3/5 jobs on time and consumes 348 J of modeled incremental compute energy;
the reactive policy completes 5/5 and consumes 744 J, but idle load later takes
it below the modeled 20% battery reserve (17,136 J minimum vs. a 17,280 J floor).
Both use the same jobs, action/power table, supervisor limits and inputs. Idle
load is accounted for separately. This is an illustrative trade-off, not a
general advantage over the baseline. The replay also verifies 768 single-bit
cases and three two-replica quorum-loss cases in one nominal host state.

## Independent run

A [frozen reproduction kit](REPRODUCTION.md) rebuilds the exact tested commit,
checks the replay and both sensitivity outputs against SHA-256 references, and
generates a receipt with toolchain versions and output hashes. It lets an
external researcher verify the result without changing the scheduler. No
independent evaluation is implied by providing the kit.

## 3. Collaborations

This is an independent project. No external collaboration or RMIT validation
is claimed for this evaluation.

## 4. Scope, deliverables and cost

The published software and self-serve demo are free. A custom evaluation would
take one agreed public or synthetic trace, one baseline and one set of energy
and timing limits. Deliverables: a reproducible input and output bundle and
a short comparison with assumptions and limitations. Quote scope, turnaround
and cost in writing after the inputs are agreed. No hardware is needed for
this stage.

### Replay a lab's input, not just the included example

```sh
cp examples/rmit_eo/trace.json payload-trace.json
# Edit the copy; do not put proprietary or export-controlled data in a public PR.
python3 examples/rmit_eo/replay.py --trace payload-trace.json > evaluation.json
```

Use 30-second slots, 1–240 matched sunlight/temperature samples, and 1–1200
jobs with slot-aligned arrivals and deadlines. If permitted, use a short
de-identified or public job timing summary; the runner takes **no images**.
Provide timings, work estimates, power in mW, battery/energy limits in mJ,
and temperature in tenths of a degree Celsius. The observed work-per-action
mapping would need separate calibration; the core maintains its current fixed
work/thermal model. Optionally supply `incremental_action_power_mw` as an
object with integer `nominal`, `abft`, `low_precision`, and `throttle` values.
These are used in the shared power envelope and energy ledger, not as new
weights in the C99 planner.

The JSON records the input SHA-256 and, for each policy, deadline misses,
minimum reserve margin (negative means the reserve was crossed), and idle
energy shortfall. Discuss these three values together. A positive reserve
margin says what happened on the supplied trace; it is not proof of safety
for another orbit or of flight readiness. The stock no-argument replay still
checks the bundled expected output; a supplied trace is an evaluation, not
a pass/fail certification.

### Check whether the conclusion survives different assumptions

After building the host library, run the paired what-if grid:

```sh
python3 examples/rmit_eo/sweep.py > sweep.json
# For another trace, choose explicit start-charge offsets and power multipliers:
python3 examples/rmit_eo/sweep.py --trace payload-trace.json \
  --start-offsets -4 0 10 --power-percent 75 100 125 --max-missed-jobs 0
```

Offsets are changes in thousandths of *full* battery capacity, not percentages
of initial charge. The multipliers apply only to incremental compute power;
idle power, temperatures, sunlight and work are held fixed. Each case records a
fingerprint, the aggregate outcome for each policy, and which
constraint failed. Physically invalid input cases are marked **not evaluated**,
never counted as passing or silently clamped.

On the nine bundled synthetic cases, using **zero missed jobs, no reserve
crossing, and no unserved idle energy** as the evaluation criteria:

| Starting charge offset | 75% compute power | 100% | 125% |
|---|---|---|---|
| −0.4 percentage points | Neither | Neither | Neither |
| unchanged | Reactive only | Neither | Neither |
| +1.0 percentage point | Reactive only | Reactive only | Reactive only |

The C99 policy meets all three criteria in **0/9** cases; the reactive policy
does in **4/9**. At the unchanged-charge / nominal-power point, allowing up to
two missed jobs makes **only C99** satisfy the relaxed criteria, using the same
trace and without changing either policy. This is why the lab's actual deadline
budget matters. These are deliberate sensitivity cases, not probabilities,
measured uncertainties, or a guarantee outside the sampled grid.

### What the fixture measures

- A 24 Wh modeled battery, ideal conversion, 5 W always-on idle bus load and
  14 W synthetic sunlight input for the first four 30 s slots; no battery
  voltage, ageing or thermal model. The initial charge is 17,700 J.
- Same feasible actions and constraints for both policies. Incremental power
  for nominal / guarded / low precision / throttled / defer is assumed to be
  4 / 5 / 2.8 / 2 / 0 W. Work quanta for the same actions are
  100 / 88 / 86 / 50 / 0 per slot; these are not measured throughput.
- Temperature is prescribed for both policies, with common 72 °C / 70 °C
  hysteresis and an 85 °C hard cutoff. The C99 predictor receives the most
  recent temperature slope held across its horizon, not access to future
  trace values. No modeled radiation exposure is enabled for this replay.
- Active compute is held off at or below 200 permille (integer C99 input)
  or if it would put the end-of-slot balance below the reserve. Idle load
  may still cross the reserve; reserve pressure and unserved energy are
  reported explicitly. A selected action is billed for the full slot.
- FIFO work is capped by demand. The entire job must finish by the deadline;
  partial work on expired jobs is not counted as on-time completion.
- The fault check runs the actual C99 return path and verifies
  `SAFE_HOLD / DEFER / KEEP_OFF`, including the next healthy tick without
  re-arm. It does not simulate physical rail behavior, a real brownout,
  common-mode radiation upsets, or persistent storage recovery.

Not flight-qualified. No TVAC, radiation-beam, target-board timing, or
NASA/ECSS compliance claim.

[release]: https://github.com/Nikhilbharti284/orbital-compute-sim/releases/tag/v1.1.1
[ci]: https://github.com/Nikhilbharti284/orbital-compute-sim/actions/runs/46832623837
[golden]: ../examples/rmit_eo/expected.json
[smoke]: https://smartsatcrc.com/research-programs/energy-efficient-on-board-ai-for-early-fire-smoke-detection/
[bsk]: https://avslab.github.io/basilisk/Learn/bskPrinciples/bskPrinciples-0.html
[nos]: https://software.nasa.gov/software/GSC-17737-1
