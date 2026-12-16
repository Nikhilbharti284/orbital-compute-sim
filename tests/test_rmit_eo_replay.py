import importlib.util
import json
from pathlib import Path


path = Path(__file__).resolve().parents[1] / "examples/rmit_eo/replay.py"
spec = importlib.util.spec_from_file_location("civilian_eo_replay", path)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def one_slot(work=100, battery=17700000, sun=True):
    return {
        "slot_s": 30, "battery_capacity_mj": 86400000,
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
