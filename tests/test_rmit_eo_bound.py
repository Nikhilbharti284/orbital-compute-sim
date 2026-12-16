"""Small synthetic cases and end-to-end checks for the offline completion bound."""
from collections import Counter
from itertools import product
import json
import subprocess
import sys

import pytest

from examples.rmit_eo import offline_bound, replay


@pytest.fixture
def trace():
    return replay.load_trace(replay.HERE / "trace.json")[0]


def test_nominal_energy_and_strict_grid():
    report = offline_bound.report()
    assert report["nominal_budget"] == {
        "initial_margin_mj": 420_000, "solar_mj": 1_680_000,
        "idle_mj": 1_500_000, "available_compute_mj": 600_000,
    }
    assert report["strict_passes"] == {"c99": 0, "reactive": 4, "offline": 5}
    assert len({row["case_sha256"] for row in report["cases"]}) == report["evaluated_cases"] == 9
    nominal = report["nominal"]
    best = nominal["offline"]
    assert best["strict_pass"] and len(best["on_time_jobs"]) == 5
    assert best["compute_energy_mj"] == 600_000 and best["min_reserve_margin_mj"] == 0
    assert Counter(best["actions"]) == {"low_precision": 5, "throttle": 3, "defer": 2}
    assert nominal["c99"]["min_reserve_margin_mj"] == 252_000
    assert nominal["reactive"]["min_reserve_margin_mj"] == -144_000
    for row in report["cases"]:
        assert row["offline"]["unserved_idle_energy_mj"] == 0
        assert row["offline"]["min_reserve_margin_mj"] >= 0
        if not row["reactive"]["violations"] or not row["c99"]["violations"]:
            assert row["offline"]["strict_pass"]


def test_without_low_precision_requires_more_than_nominal_budget(trace):
    result = offline_bound.solve(trace, allow_low_precision=False)
    assert not result["strict_pass"] and len(result["missed_jobs"]) == 1
    assert "low_precision" not in result["actions"]
    assert offline_bound.minimum_without_low_precision(trace) == 720_000


def test_bound_matches_exhaustive_replay_with_nonstandard_costs(trace):
    case = {**trace, "sunlight": [True, False, False], "temperature_trace_deci_c": [710, 725, 700],
            "jobs": trace["jobs"][:2], "incremental_action_power_mw": {
                "nominal": 4000, "abft": 2000, "low_precision": 3000, "throttle": 1500}}
    case["jobs"][1].update(work=65, deadline_s=90)
    scores = []
    for actions in product(range(len(replay.WORK)), repeat=3):
        try:
            result = replay.run(case, schedule=actions)
        except ValueError as exc:
            assert "inadmissible scheduled action" in str(exc)
            continue
        if result["min_battery_mj"] >= case["battery_reserve_mj"] and not result["unserved_idle_energy_mj"]:
            scores.append((len(result["missed_jobs"]), result["compute_energy_mj"], actions))
    best = offline_bound.solve(case)
    assert (len(best["missed_jobs"]), best["compute_energy_mj"],
            tuple(offline_bound.ACTIONS.index(a) for a in best["actions"])) == min(scores)


def test_idle_alone_can_make_reserve_impossible(trace):
    trace.update(sunlight=[False] * 10, initial_battery_mj=trace["battery_reserve_mj"])
    assert offline_bound.solve(trace) is None


def test_forecast_drift_changes_deferrals_without_changing_external_temperature(trace, monkeypatch):
    lib = replay.bind()
    original = replay.abi.make_input
    assert replay.run(trace, lib)["missed_jobs"] == ["tile-a", "tile-b"]
    # 100 encodes zero environmental drift. Same temperatures, power, jobs and battery.
    monkeypatch.setattr(replay.abi, "make_input", lambda **kw: original(**{**kw, "drift": 100}))
    flat = replay.run(trace, lib)
    assert flat["missed_jobs"] == [] and flat["deferred_busy_slots"] == 0
    assert flat["min_battery_mj"] - trace["battery_reserve_mj"] == -36_000


def test_bound_cli_is_deterministic():
    cmd = [sys.executable, str(replay.HERE / "offline_bound.py")]
    output = subprocess.check_output(cmd)
    assert output == subprocess.check_output(cmd)
    assert json.loads(output) == offline_bound.report()
