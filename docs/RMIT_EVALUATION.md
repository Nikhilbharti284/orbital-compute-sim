# Civilian smallsat compute replay: researcher evaluation

## 1. Intended application and benefit

Replay one smallsat Earth-observation workload, such as screening image tiles
before a finite processing deadline. Compare job completion and energy when
the payload loses sunlight. The bundled scenario is a synthetic, five-minute
excerpt, not an orbital model, device measurement or RMIT mission dataset.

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
