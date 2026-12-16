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
git clone --branch research/rmit-eo-replay https://github.com/Nikhilbharti284/orbital-compute-sim.git
cd orbital-compute-sim
python3 evaluation/reproduce.py --out ../civilian-eo-reproduction
```

For the optional custom evaluation, add `--custom-trace /path/to/trace.json`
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
