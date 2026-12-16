"""Rebuild the exact civilian EO reference from Git objects, without the network."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "evaluation/manifest.json"
OUT_NAMES = {"replay.json", "strict.json", "relaxed.json"}
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def check_hash(data, expected, description):
    if not HEX64.fullmatch(expected) or sha256(data) != expected:
        raise ValueError(f"SHA-256 mismatch: {description}")


def run(cmd, cwd):
    env = {**os.environ, "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1", "GIT_NO_LAZY_FETCH": "1"}
    # The frozen Makefile invokes python3 internally. Prefer this interpreter's bin directory.
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", os.defpath)
    for name in ("MAKEFLAGS", "MFLAGS", "GNUMAKEFLAGS", "MAKEFILES", "PYTHONPATH", "PYTHONHOME"):
        env.pop(name, None)
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=90)
    if proc.returncode:
        detail = proc.stderr or proc.stdout
        raise RuntimeError(f"{cmd[0]} exited {proc.returncode}: {detail.decode(errors='replace')[-1600:]}")
    return proc.stdout


def read_source(path, expected, commit, destination, repo):
    rel = PurePosixPath(path)
    if (rel.is_absolute() or ".." in rel.parts or path != rel.as_posix()
            or not path.startswith(("c_flight/", "examples/rmit_eo/"))):
        raise ValueError(f"unexpected manifest path: {path}")
    content = run(["git", "show", f"{commit}:{path}"], repo)
    check_hash(content, expected, path)
    out = destination / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(content)


def reproduce(out, custom=None):
    if out.exists() or out.is_symlink() or not out.parent.is_dir():
        raise ValueError("--out must name a new directory under an existing directory")
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    pin = manifest["frozen_commit"]
    expected_outputs = manifest["expected_output_sha256"]
    if manifest["schema_version"] != 1 or not HEX40.fullmatch(pin) or set(expected_outputs) != OUT_NAMES:
        raise ValueError("invalid frozen evaluation manifest")
    if run(["git", "rev-parse", "--verify", f"{pin}^{{commit}}"], REPO).decode().strip() != pin:
        raise ValueError("frozen evaluation commit missing; use a full clone")
    with TemporaryDirectory(prefix="orbital-reference-") as scratch:
        tmp = Path(scratch)
        for path, expected in sorted(manifest["source_sha256"].items()):
            read_source(path, expected, pin, tmp, REPO)
        build_cmd = ["make", "--no-print-directory", "-B", "-C", "c_flight", "all", "check", "cpp-hil"]
        build = run(build_cmd, tmp)
        replay = [sys.executable, "-B", "examples/rmit_eo/replay.py"]
        sweep = [sys.executable, "-B", "examples/rmit_eo/sweep.py"]
        commands = {
            "replay.json": replay,
            "strict.json": sweep,
            "relaxed.json": [*sweep, "--start-offsets", "0", "--power-percent", "100", "--max-missed-jobs", "2"],
        }
        artifacts = {name: run(cmd, tmp) for name, cmd in commands.items()}
        for name, expected in expected_outputs.items():
            check_hash(artifacts[name], expected, name)
        if custom is not None:
            # Use the evaluator's validated JSON parser. Do not copy the input into the bundle.
            artifacts["custom.json"] = run([*replay, "--trace", str(custom.resolve())], tmp)
        artifacts["build.log"] = build
        versions = {"python3": f"Python {platform.python_version()}"}
        for name in ("gcc", "g++", "make", "git"):
            version = run([name, "--version"], tmp)
            versions[name] = version.decode(errors="replace").splitlines()[0]
    report = {
        "schema_version": 1,
        "result": "reference_match",
        "evidence_scope": "software-only host run; caller identity and independence are not verified",
        "frozen_commit": pin,
        "manifest_sha256": sha256(manifest_bytes),
        "verified_input_sha256": manifest["source_sha256"],
        "output_sha256": {name: sha256(data) for name, data in sorted(artifacts.items())},
        "environment": {"os": platform.system(), "machine": platform.machine(), "tools": versions},
        "reference_commands": [build_cmd, *commands.values()],
        "custom_trace_replayed": custom is not None,
    }
    out.mkdir(exist_ok=False)
    for name, content in artifacts.items():
        (out / name).write_bytes(content)
    (out / "receipt.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory for evidence files")
    parser.add_argument("--custom-trace", type=Path, help="optional public or synthetic local JSON trace")
    args = parser.parse_args()
    try:
        report = reproduce(args.out, args.custom_trace)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as err:
        print(f"Reproduction failed: {err}", file=sys.stderr)
        return 1
    print(f"{report['result']} at {report['frozen_commit']}; receipt.json written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
