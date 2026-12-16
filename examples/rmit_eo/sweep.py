"""Compare civilian EO scheduler constraints across a bounded what-if grid."""
import argparse
from collections import Counter
import hashlib
from itertools import product
import json
from pathlib import Path

if __package__:
    from . import replay
else:
    import replay

DEFAULT_OFFSETS = (-4, 0, 10)
DEFAULT_POWER_PCT = (75, 100, 125)
POLICIES = ("c99", "reactive")
OUTCOMES = ("both", "c99_only", "reactive_only", "neither", "not_evaluated")


def _check_axis(values, lo, hi, name):
    if (not 1 <= len(values) <= 9 or len(set(values)) != len(values)
            or any(type(x) is not int or not lo <= x <= hi for x in values)):
        raise ValueError(f"{name}: provide 1–9 distinct integers in [{lo}, {hi}]")


def scaled_case(trace, offset, scale):
    """Apply the same permille offset and rounded-up mW multipliers to every policy."""
    case = trace.copy()
    case["initial_battery_mj"] += trace["battery_capacity_mj"] * offset // 1000
    base = replay.action_power_mw(trace)
    case[replay.POWER_OVERRIDE] = {
        action: (base[i] * scale + 99) // 100
        for i, action in enumerate(replay.ACTION_NAMES)
    }
    return case


def sweep(trace, digest, lib, offsets=DEFAULT_OFFSETS,
          power_pct=DEFAULT_POWER_PCT, max_missed=0):
    replay.validate_trace(trace)
    if lib is None:
        raise ValueError("the compiled C99 scheduler is required")
    _check_axis(offsets, -1000, 1000, "start offsets (permille of full capacity)")
    _check_axis(power_pct, 1, 500, "incremental power percentages")
    if type(max_missed) is not int or not 0 <= max_missed <= len(trace["jobs"]):
        raise ValueError("max_missed must be between zero and the number of jobs")
    floor = trace["battery_reserve_mj"]
    rows = []
    valid = {policy: [] for policy in POLICIES}
    for offset, scale in product(offsets, power_pct):
        case = scaled_case(trace, offset, scale)
        row = {
            "start_offset_permille": offset,
            "incremental_power_percent": scale,
            "initial_battery_mj": case["initial_battery_mj"],
        }
        try:
            replay.validate_trace(case)
        except ValueError as error:
            row.update(outcome="not_evaluated", reason=str(error))
            rows.append(row)
            continue
        serialized = json.dumps(case, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        row["case_sha256"] = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        good = []
        for policy, scheduler in zip(POLICIES, (lib, None)):
            result = replay.run(case, scheduler)
            metrics = {
                "on_time_jobs": result["on_time_jobs"],
                "missed_jobs": result["missed_jobs"],
                "min_reserve_margin_mj": result["min_battery_mj"] - floor,
                "compute_energy_mj": result["compute_energy_mj"],
                "idle_energy_shortfall_mj": result["unserved_idle_energy_mj"],
            }
            violations = []
            if len(metrics["missed_jobs"]) > max_missed:
                violations.append("deadline_budget")
            if metrics["min_reserve_margin_mj"] < 0:
                violations.append("battery_reserve")
            if metrics["idle_energy_shortfall_mj"] > 0:
                violations.append("idle_energy_shortfall")
            metrics["violations"] = violations
            if not violations:
                good.append(policy)
            row[policy] = metrics
            valid[policy].append(metrics)
        row["outcome"] = "both" if len(good) == 2 else good[0] + "_only" if good else "neither"
        rows.append(row)

    counts = Counter(row["outcome"] for row in rows)
    evaluated = len(rows) - counts["not_evaluated"]
    return {
        "input_sha256": digest,
        "scenario": trace["scenario"],
        "battery_limits": replay.battery_limits(trace),
        "scope": "deterministic synthetic what-if grid; no probabilistic or flight inference",
        "axes": {"start_offset_permille": list(offsets), "incremental_power_percent": list(power_pct)},
        "criteria": {"max_missed_jobs": max_missed, "min_reserve_margin_mj": 0,
                     "max_idle_energy_shortfall_mj": 0},
        "evaluated_cases": evaluated,
        "outcomes": {key: counts[key] for key in OUTCOMES},
        "coverage": {
            policy: {
                "constraints_met_cases": sum(not m["violations"] for m in valid[policy]),
                "lowest_observed_reserve_margin_mj": min(
                    (m["min_reserve_margin_mj"] for m in valid[policy]), default=None
                ),
            } for policy in POLICIES
        },
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, default=replay.HERE / "trace.json")
    parser.add_argument("--start-offsets", type=int, nargs="+", default=DEFAULT_OFFSETS)
    parser.add_argument("--power-percent", type=int, nargs="+", default=DEFAULT_POWER_PCT)
    parser.add_argument("--max-missed-jobs", type=int, default=0)
    args = parser.parse_args()
    try:
        trace, digest = replay.load_trace(args.trace)
        report = sweep(trace, digest, replay.bind(), args.start_offsets,
                       args.power_percent, args.max_missed_jobs)
    except (OSError, ValueError, RecursionError) as err:
        parser.error(str(err))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
