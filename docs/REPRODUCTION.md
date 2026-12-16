# Independent reproduction checklist: civilian EO reference

The scientific reference is the full Git commit
`f90c5b1cbbfa7056da556ffa655a267767054e14`, **not** a new release.
Published v1.1.1 remains at `9d05d60`. Package metadata in that historical
checkout still says 1.1.0; use commit and file hashes for this evaluation.

## Run in a clean Linux checkout

Prerequisites: Git, Python 3.10 or newer, GNU Make, GCC and G++. A complete
checkout is needed for the pinned ancestor. The reproduction runner itself
needs no package installation or network after cloning.

```sh
git clone --branch main --single-branch https://github.com/Nikhilbharti284/orbital-compute-sim.git
cd orbital-compute-sim
python3 evaluation/reproduce.py --out ../civilian-eo-reproduction
```

The frozen runner always uses the historical code, including its original JSON schema.
For current battery diagnostics and the offline bound see the [EO evaluation](RMIT_EVALUATION.md).
For the optional frozen custom evaluation, add `--custom-trace /path/to/trace.json`
and choose a fresh output directory. Use an approved public or synthetic trace;
no images, private telemetry, credentials or flight commands are required.
The runner saves the computed report, not the original trace. Review its
scenario and job IDs before sharing any output.

## What to verify

- [ ] The wrapper extracts only manifest-listed source files from the frozen
  commit, checks all SHA-256 values and rebuilds the C core in a fresh temporary
  directory. It does not use the checkout's tracked shared library.
- [ ] The original golden-vector diff and 10,000-tick **software-only** rail
  test pass. The `cpp-hil` name is historical.
- [ ] `replay.json`, `strict.json` and `relaxed.json` match the maintainer
  reference hashes exactly. The strict grid yields 0 C99-only, 4 reactive-only,
  5 neither. The relaxed nominal case yields C99-only.
- [ ] An optional public or synthetic external trace can run without editing
  source. Deadline misses, reserve crossing and input errors are visible.
- [ ] Record one decision the results informed, or say why they added no value.

`receipt.json` records the frozen commit, input and output hashes, exact
reference commands, system architecture and toolchain versions. Share it
along with the relevant result, or share the failure and environment if the
runner exits nonzero. A mismatched result or failed build creates no successful
receipt. Existing output directories are never overwritten.

The [manifest](../evaluation/manifest.json) is a **project-maintainer reference**.
CI results are project-controlled. Only an external evaluator's own run and
feedback would establish independent reproduction and usefulness. Even then,
this is a host simulation with prescribed temperatures and assumed power,
not device validation, TVAC, radiation validation, or flight qualification.

## Current replay and optional traces

Use the current checkout for the battery diagnostics and the offline comparison.
The separate frozen runner above still extracts the historical source and checks
the original three output hashes.

```sh
make -B -C c_flight all check cpp-hil
python3 examples/rmit_eo/replay.py
python3 examples/rmit_eo/offline_bound.py > offline.json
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

### Vary charge and processing power

Run the paired grid with the same host build.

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

### Battery limits and the offline bound

For every policy the integer state of charge at slot start must exceed 200
permille before active work can begin. The first eligible reading is 201
permille. The report shows both this minimum charge and the nominal effective
floor, the larger of the configured reserve and 20% of capacity (rounded up
to whole mJ). The configured reserve remains the end-of-slot constraint.
A lower input reserve triggers a warning and cannot disable the start gate.
Idle demand may still push charge below reserve even if compute is off.

The [offline search](../examples/rmit_eo/offline_bound.py) covers the bundled
ten slots and nine paired cases. It sees future arrivals, sunlight and external
temperatures. At each slot it tries all allowed actions and keeps the fewest
misses, breaking ties by energy and then action IDs. Each chosen sequence is
run through the same supervisor, FIFO queue and full-slot billing as the online
policies. A strict pass requires zero misses, no reserve crossing and zero
unserved idle demand. Allowing two misses at nominal settings lets only C99
pass among the two online policies.

For the no-low-precision diagnostic, the search also starts at full charge.
It first checks that even the most expensive action in every slot with no solar
input would leave both battery limits satisfied. This isolates the least energy
needed to meet all deadlines. It does not change the nominal pass criteria.
The model assumes the same useful work quality across modes and does not
measure inference accuracy.

### Forecast sensitivity

In the bundled trace the first two temperature increases are +1.8 and
+2.2 °C per 30-second slot. C99 repeats each latest slope over 20 slots
(600 seconds), even though the entire trace lasts 300 seconds. Holding the
forecast environmental drift at zero with the measured trace unchanged
removes both misses but leaves a −36 J minimum reserve margin. See the
[regression tests](../tests/test_rmit_eo_bound.py).
