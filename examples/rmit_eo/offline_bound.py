"""Perfect-information completion bound for the short synthetic EO experiment."""
from functools import lru_cache
import json

if __package__:
    from . import replay, sweep
else:
    import replay
    import sweep

ACTIONS = (*replay.ACTION_NAMES, "defer")


def energy_budget(trace):
    """Upper limit before any loss from charge saturation or slot timing."""
    slots = tuple(replay.slots(trace))
    margin = trace["initial_battery_mj"] - trace["battery_reserve_mj"]
    solar = sum(s.solar_mj for s in slots)
    idle = sum(s.idle_mj for s in slots)
    return {"initial_margin_mj": margin, "solar_mj": solar, "idle_mj": idle,
            "available_compute_mj": margin + solar - idle}


def solve(trace, *, allow_low_precision=True):
    """Minimise misses, then compute energy, then action IDs for stable ties.

    Only short traces are supported. Temperature and arrivals are prescribed,
    so the slot index, battery and unfinished FIFO completely specify the state.
    None means even keeping the bus powered within reserve was impossible.
    """
    replay.validate_trace(trace)
    if len(trace["sunlight"]) > 10:
        raise ValueError("offline search is limited to 10 slots")
    slots = tuple(replay.slots(trace))
    cost = replay.action_costs(trace)
    actions = tuple(a for a in range(len(ACTIONS)) if allow_low_precision or a != replay.LOW_PREC)

    @lru_cache(maxsize=None)
    def search(i, battery, pending):
        if i == len(slots):
            return 0, 0, ()
        slot = slots[i]
        queue = pending + slot.arrivals
        best = None
        for a in actions if queue else (replay.DEFER,):
            if not replay.permitted(trace, slot, battery, cost, a):
                continue
            remaining, later, _, missed, idle, _ = replay.advance(trace, slot, battery, queue, cost, a)
            if remaining < trace["battery_reserve_mj"] or idle < slot.idle_mj:
                continue
            tail = search(i + 1, remaining, later)
            if tail is None:
                continue
            candidate = (len(missed) + tail[0], cost[a] + tail[1], (a,) + tail[2])
            if best is None or candidate < best:
                best = candidate
        return best

    best = search(0, trace["initial_battery_mj"], ())
    search.cache_clear()
    if best is None:
        return None
    misses, energy, sequence = best
    # Score the selected sequence with exactly the same replay as both online policies.
    result = replay.run(trace, schedule=sequence)
    margin = result["min_battery_mj"] - trace["battery_reserve_mj"]
    if (len(result["missed_jobs"]) != misses or result["compute_energy_mj"] != energy
            or margin < 0 or result["unserved_idle_energy_mj"]):
        raise RuntimeError("offline solution disagrees with replay")
    return {**result, "actions": [ACTIONS[a] for a in sequence],
            "min_reserve_margin_mj": margin, "strict_pass": misses == 0}


def minimum_without_low_precision(trace):
    """Give the solver enough initial energy to isolate the all-deadlines cost.

    Verify even worst-case spending without sunlight cannot bind either gate.
    The nominal constrained search is reported separately.
    """
    full = {**trace, "initial_battery_mj": trace["battery_capacity_mj"]}
    limits = replay.battery_limits(full)
    max_slot_cost = full["slot_s"] * full["idle_mw"] + max(replay.action_costs(full))
    worst_bill = len(full["sunlight"]) * max_slot_cost
    if full["initial_battery_mj"] - worst_bill < max(limits["minimum_start_charge_mj"],
                                                     full["battery_reserve_mj"]):
        raise ValueError("cannot isolate energy requirements with this battery capacity")
    result = solve(full, allow_low_precision=False)
    return result["compute_energy_mj"] if result and result["strict_pass"] else None


def report():
    trace, digest = replay.load_trace(replay.HERE / "trace.json")
    grid = sweep.sweep(trace, digest, replay.bind())
    passed = {name: row["constraints_met_cases"] for name, row in grid["coverage"].items()}
    passed["offline"] = 0
    rows = []
    for row in grid["cases"]:
        offset, scale = row["start_offset_permille"], row["incremental_power_percent"]
        case = sweep.scaled_case(trace, offset, scale)
        solution = solve(case)
        passed["offline"] += int(solution is not None and solution["strict_pass"])
        rows.append({"start_offset_permille": offset, "incremental_power_percent": scale,
                     "case_sha256": row["case_sha256"], "c99": row["c99"],
                     "reactive": row["reactive"], "offline": solution})
    nominal = next(r for r in rows if r["start_offset_permille"] == 0
                   and r["incremental_power_percent"] == 100)
    return {
        "scope": "Synthetic perfect-information bound. No inference accuracy or robustness guarantee.",
        "input_sha256": digest, "criteria": grid["criteria"], "strict_passes": passed,
        "evaluated_cases": len(rows), "nominal_budget": energy_budget(trace),
        "nominal": nominal, "cases": rows,
        "without_low_precision": {
            "nominal_constrained": solve(trace, allow_low_precision=False),
            "minimum_compute_mj_for_all_deadlines_with_ample_charge": minimum_without_low_precision(trace),
        },
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
