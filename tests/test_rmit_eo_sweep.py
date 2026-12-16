import copy
import json
import subprocess
import sys

import pytest

from examples.rmit_eo import replay, sweep


def fixture():
    return replay.load_trace(replay.HERE / "trace.json")


def test_default_grid_reports_tradeoffs_without_crowning_a_winner():
    trace, digest = fixture()
    output = sweep.sweep(trace, digest, replay.bind())
    assert output["input_sha256"] == digest
    assert output["evaluated_cases"] == 9
    assert output["outcomes"] == {
        "both": 0, "c99_only": 0, "reactive_only": 4,
        "neither": 5, "not_evaluated": 0,
    }
    assert output["coverage"]["c99"]["constraints_met_cases"] == 0
    assert len({r["case_sha256"] for r in output["cases"]}) == 9


def test_same_case_changes_outcome_only_when_deadline_budget_changes():
    trace, digest = fixture()
    lib = replay.bind()
    zero_misses = sweep.sweep(trace, digest, lib, [0], [100])
    two_misses = sweep.sweep(trace, digest, lib, [0], [100], max_missed=2)
    a, b = zero_misses["cases"][0], two_misses["cases"][0]
    assert a["case_sha256"] == b["case_sha256"]
    assert a["outcome"] == "neither" and b["outcome"] == "c99_only"
    assert a["c99"]["violations"] == ["deadline_budget"]
    assert b["reactive"]["violations"] == ["battery_reserve"]


def test_invalid_cells_are_missing_evidence_not_zero_failures():
    trace, digest = fixture()
    original = copy.deepcopy(trace)
    lib = replay.bind()
    report = sweep.sweep(trace, digest, lib, [-1000], [100])
    assert report["evaluated_cases"] == 0
    assert report["outcomes"]["not_evaluated"] == 1
    assert report["coverage"]["c99"]["lowest_observed_reserve_margin_mj"] is None
    assert trace == original
    with pytest.raises(ValueError, match="distinct"):
        sweep.sweep(trace, digest, lib, [0, 0], [100])


def test_cli_is_repeatable_and_reports_applied_axes():
    cmd = [
        sys.executable, str(replay.HERE / "sweep.py"),
        "--start-offsets", "0", "10", "--power-percent", "100",
    ]
    result = subprocess.check_output(cmd)
    assert result == subprocess.check_output(cmd)
    data = json.loads(result)
    assert data["axes"] == {"start_offset_permille": [0, 10], "incremental_power_percent": [100]}
    assert [r["outcome"] for r in data["cases"]] == ["neither", "reactive_only"]
