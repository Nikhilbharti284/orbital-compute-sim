import importlib.util
import json
from pathlib import Path


path = Path(__file__).resolve().parents[1] / "examples/rmit_eo/replay.py"
spec = importlib.util.spec_from_file_location("civilian_eo_replay", path)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def one_slot(work=100, battery=17700000, sun=True):
    return {
        "scenario": "one-slot test", "slot_s": 30, "battery_capacity_mj": 86400000,
        "initial_battery_mj": battery, "battery_reserve_mj": 17280000,
        "idle_mw": 5000, "sun_mw": 14000,
        "temperature_trace_deci_c": [430], "sunlight": [sun],
        "warn_deci_c": 720, "release_deci_c": 700,
        "jobs": [{"id": "tile", "arrival_s": 0, "deadline_s": 30, "work": work}],
    }


def test_exact_deadline_and_energy_units_for_both_policies():
    for lib in (None, replay.bind()):
        result = replay.run(one_slot(), lib)
        assert result["on_time_jobs"] == ["tile"] and result["missed_jobs"] == []
        assert result["work_quanta"] == 100
        assert result["compute_energy_mj"] == 4000 * 30
        assert result["idle_energy_mj"] == 5000 * 30
        assert result["final_battery_mj"] == 17700000 + (14000 - 5000 - 4000) * 30


def test_reserve_rejects_compute_but_preserves_explicit_idle_accounting():
    for lib in (None, replay.bind()):
        result = replay.run(one_slot(battery=17300000, sun=False), lib)
        assert result["missed_jobs"] == ["tile"] and result["work_quanta"] == 0
        assert result["compute_energy_mj"] == 0
        assert result["reserve_pressure_slots"] == 1
        assert result["final_battery_mj"] == 17300000 - 5000 * 30


def test_partial_work_is_not_promoted_to_completion():
    for lib in (None, replay.bind()):
        result = replay.run(one_slot(work=101), lib)
        assert result["work_quanta"] == 100
        assert result["on_time_jobs"] == [] and result["missed_jobs"] == ["tile"]


def test_snapshot_matches_and_does_not_overcredit_work():
    trace = json.loads((path.parent / "trace.json").read_text())
    want = json.loads((path.parent / "expected.json").read_text())
    for key, lib in (("reactive", None), ("c99", replay.bind())):
        got = replay.run(trace, lib)
        assert got == want[key]
        assert got["work_quanta"] <= sum(job["work"] for job in trace["jobs"])
        assert len(set(got["on_time_jobs"] + got["missed_jobs"])) == len(trace["jobs"])


def test_context_recovers_any_single_flip_and_withholds_rail_on_quorum_loss():
    assert replay.check_quorum(replay.bind()) == {"single_bit_cases": 768, "no_quorum_pairs": 3}


def test_custom_trace_cli_keeps_fixture_immutable_and_reports_margin(tmp_path):
    import hashlib
    import subprocess
    import sys

    source = tmp_path / "researcher-trace.json"
    case = one_slot()
    payload = json.dumps(case).encode()
    source.write_bytes(payload)
    golden = path.parent / "expected.json"
    before = golden.read_bytes()
    cmd = [sys.executable, str(path), "--trace", str(source)]
    first = subprocess.check_output(cmd)
    assert first == subprocess.check_output(cmd)
    report = json.loads(first)
    assert report["input_sha256"] == hashlib.sha256(payload).hexdigest()
    for policy in ("c99", "reactive"):
        assert report["decision_metrics"][policy] == {
            "deadline_misses": 0, "minimum_reserve_margin_mj": 420000, "idle_energy_shortfall_mj": 0,
        }
    assert golden.read_bytes() == before


def test_custom_trace_rejects_duplicate_json_keys(tmp_path):
    import subprocess
    import sys

    source = tmp_path / "broken.json"
    source.write_text('{"slot_s": 30, "slot_s": 10}')
    res = subprocess.run([sys.executable, str(path), "--trace", str(source)], capture_output=True)
    assert res.returncode == 2 and res.stdout == b"" and b"duplicate JSON key" in res.stderr


def test_invalid_trace_rejects_bad_units_shape_and_job_time():
    import pytest

    for key, value in (
        ("idle_mw", -1), ("sunlight", [1]), ("temperature_trace_deci_c", [1300]),
        ("slot_s", 10), ("battery_capacity_mj", False), ("release_deci_c", "700"),
        ("jobs", [{"id": "late", "arrival_s": 0, "deadline_s": 60, "work": 100}]),
    ):
        case = one_slot()
        case[key] = value
        with pytest.raises(ValueError):
            replay.validate_trace(case)


def test_optional_payload_power_values_drive_both_energy_ledgers():
    case = one_slot()
    case["incremental_action_power_mw"] = {
        "nominal": 8000, "abft": 9000, "low_precision": 5000, "throttle": 3000,
    }
    for lib in (None, replay.bind()):
        result = replay.run(case, lib)
        assert result["on_time_jobs"] == ["tile"]
        assert result["compute_energy_mj"] == 8000 * 30
        assert result["final_battery_mj"] == 17700000 + (14000 - 5000 - 8000) * 30


def test_start_gate_rounding_and_custom_reserve_are_independent():
    cap = one_slot()["battery_capacity_mj"]
    threshold = cap * 201 // 1000
    for charge in (cap * 199 // 1000, cap // 5, threshold - 1, threshold):
        case = one_slot(battery=charge)
        case["battery_reserve_mj"] = cap // 10
        for lib in (None, replay.bind()):
            result = replay.run(case, lib)
            assert len(result["on_time_jobs"]) == int(charge >= threshold)
    case = one_slot()
    case["battery_reserve_mj"] = case["initial_battery_mj"]
    limits = replay.battery_limits(case)
    assert limits["effective_battery_floor_mj"] == case["battery_reserve_mj"]
    assert limits["warnings"] == []


def test_custom_reserve_warning_preserves_requested_limit(tmp_path):
    import subprocess
    import sys

    case = one_slot(battery=17_280_000)
    case["battery_reserve_mj"] = 8_640_000
    source = tmp_path / "below-gate.json"
    source.write_text(json.dumps(case))
    proc = subprocess.run([sys.executable, str(path), "--trace", str(source)],
                          capture_output=True, text=True, check=True)
    report = json.loads(proc.stdout)
    limits = report["battery_limits"]
    assert limits["warnings"][0] in proc.stderr
    assert limits["battery_reserve_mj"] == 8_640_000
    assert limits["effective_battery_floor_mj"] == 17_280_000
    assert limits["minimum_start_charge_mj"] == 17_366_400
    for key in ("c99", "reactive"):
        assert report[key]["compute_energy_mj"] == 0
        assert report["decision_metrics"][key]["minimum_reserve_margin_mj"] == 8_640_000
