import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_rebuild_from_git_and_check_receipt(tmp_path):
    out = tmp_path / "reference"
    cmd = [sys.executable, str(ROOT / "evaluation/reproduce.py"), "--out", str(out)]
    subprocess.run(cmd, check=True, cwd=tmp_path, capture_output=True)
    proof = json.loads((out / "receipt.json").read_text())
    manifest = json.loads((ROOT / "evaluation/manifest.json").read_text())
    assert proof["result"] == "reference_match"
    assert proof["frozen_commit"] == manifest["frozen_commit"]
    assert all(cmd[0] == sys.executable for cmd in proof["reference_commands"][1:])
    for name, expected in manifest["expected_output_sha256"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == expected
    assert json.loads((out / "strict.json").read_text())["outcomes"]["neither"] == 5
    assert json.loads((out / "relaxed.json").read_text())["outcomes"]["c99_only"] == 1

    receipt_before = (out / "receipt.json").read_bytes()
    repeat = subprocess.run(cmd, cwd=tmp_path, capture_output=True)
    assert repeat.returncode == 1 and b"new directory" in repeat.stderr
    assert (out / "receipt.json").read_bytes() == receipt_before
