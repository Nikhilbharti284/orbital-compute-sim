"""Synthetic payload-work replay; no hardware access or network use."""
import argparse
import ctypes as C
import hashlib
import importlib.util
import json
from collections import deque
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1] / "c_flight"
spec = importlib.util.spec_from_file_location("otr_reference", CORE / "replay.py")
abi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abi)

NOMINAL, ABFT, LOW_PREC, THROTTLE, DEFER = range(5)
SAFE_HOLD, KEEP_OFF = 7, 2
# Work quanta per slot from the core's action table; incremental power is synthetic.
WORK = (100, 88, 86, 50, 0)
POWER_MW = (4000, 5000, 2800, 2000, 0)
ACTION_NAMES = ("nominal", "abft", "low_precision", "throttle")
POWER_OVERRIDE = "incremental_action_power_mw"
MAX_TRACE_BYTES = 256 * 1024
TRACE_KEYS = {
    "scenario", "slot_s", "battery_capacity_mj", "initial_battery_mj",
    "battery_reserve_mj", "idle_mw", "sun_mw", "temperature_trace_deci_c",
    "sunlight", "warn_deci_c", "release_deci_c", "jobs",
}
JOB_KEYS = {"id", "arrival_s", "deadline_s", "work"}


def action_power_mw(t):
    if POWER_OVERRIDE not in t:
        return POWER_MW
    return tuple(t[POWER_OVERRIDE][name] for name in ACTION_NAMES) + (0,)


def validate_trace(t):
    """Reject invalid types, unsafe integer conversions and ambiguous trace shapes."""
    def integer(v, low, high):
        return type(v) is int and low <= v <= high

    if not isinstance(t, dict) or t.keys() - {POWER_OVERRIDE} != TRACE_KEYS:
        raise ValueError("trace fields must match the bundled trace schema")
    if not isinstance(t["scenario"], str) or not 1 <= len(t["scenario"].strip()) <= 160:
        raise ValueError("scenario must be non-empty text (up to 160 characters)")
    if not integer(t["slot_s"], 30, 30):
        raise ValueError("slot_s must be 30")
    for k in ("battery_capacity_mj", "initial_battery_mj", "battery_reserve_mj"):
        if not integer(t[k], 0, 10**12):
            raise ValueError(f"{k} must be a nonnegative integer up to 10^12 mJ")
    if not 0 <= t["battery_reserve_mj"] <= t["initial_battery_mj"] <= t["battery_capacity_mj"] or not t["battery_capacity_mj"]:
        raise ValueError("expected 0 <= reserve <= initial <= capacity, with positive capacity")
    for k in ("idle_mw", "sun_mw"):
        if not integer(t[k], 0, 1_000_000):
            raise ValueError(f"{k} must be a nonnegative integer up to 1,000,000 mW")
    if POWER_OVERRIDE in t:
        powers = t[POWER_OVERRIDE]
        if (not isinstance(powers, dict) or powers.keys() != set(ACTION_NAMES)
                or not all(integer(v, 0, 1_000_000) for v in powers.values())):
            raise ValueError("incremental_action_power_mw requires four named, nonnegative mW integers")
    if not integer(t["warn_deci_c"], 500, 840) or not integer(t["release_deci_c"], 400, t["warn_deci_c"] - 1):
        raise ValueError("invalid temperature limits: use C99 deci-C warning/release ranges")
    temp, sun = t["temperature_trace_deci_c"], t["sunlight"]
    if not isinstance(temp, list) or not isinstance(sun, list) or not 1 <= len(temp) == len(sun) <= 240:
        raise ValueError("temperature and sunlight arrays must match (1–240 slots)")
    if not all(integer(v, -500, 1250) for v in temp) or not all(type(v) is bool for v in sun):
        raise ValueError("invalid temperature deci-C or sunlight boolean entry")
    jobs = t["jobs"]
    if not isinstance(jobs, list) or not 1 <= len(jobs) <= 1200:
        raise ValueError("jobs must contain 1–1200 entries")
    seen = set()
    for j in jobs:
        if not isinstance(j, dict) or j.keys() != JOB_KEYS:
            raise ValueError("job fields must match the bundled trace schema")
        name = j["id"]
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 64 or name in seen:
            raise ValueError("job IDs must be unique, non-empty text (up to 64 characters)")
        seen.add(name)
        start, end = j["arrival_s"], j["deadline_s"]
        if (not integer(start, 0, len(sun) * 30) or not integer(end, 1, len(sun) * 30)
                or end <= start or start % 30 or end % 30 or not integer(j["work"], 1, 10**9)):
            raise ValueError("jobs require slot-aligned increasing times and positive integer work")


def _reject_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


def load_trace(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_TRACE_BYTES + 1)
    if len(raw) > MAX_TRACE_BYTES:
        raise ValueError("trace exceeds 256 KiB")
    trace = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
    validate_trace(trace)
    return trace, hashlib.sha256(raw).hexdigest()


def bind():
    lib = C.CDLL(str(CORE / "libotr.so"))
    lib.otr_sched_init.argtypes = [C.POINTER(abi.OtrCtx)]
    lib.otr_sched_step.argtypes = [
        C.POINTER(abi.OtrCtx), C.POINTER(abi.OtrInput), C.POINTER(abi.OtrTlm)
    ]
    lib.otr_sched_get_telemetry.argtypes = [C.POINTER(abi.OtrCtx), C.POINTER(abi.OtrTlm)]
    for fn in (lib.otr_sched_init, lib.otr_sched_step, lib.otr_sched_get_telemetry):
        fn.restype = C.c_int
    return lib


def run(trace, lib=None):
    """lib=None uses the reactive reference. Both policies share the same plant."""
    validate_trace(trace)
    power = action_power_mw(trace)
    dt = trace["slot_s"]
    cap, reserve = trace["battery_capacity_mj"], trace["battery_reserve_mj"]
    battery = trace["initial_battery_mj"]
    temperatures = trace["temperature_trace_deci_c"]
    sunlight = trace["sunlight"]
    jobs = trace["jobs"]
    queue = deque()
    completed, missed = [], []
    delivered = idle_energy = extra_energy = unserved = 0
    minimum = battery
    deferred = reserve_slots = 0
    hot = False
    if lib:
        ctx, tlm = abi.OtrCtx(), abi.OtrTlm()
        if lib.otr_sched_init(C.byref(ctx)) != 0:
            raise RuntimeError("scheduler init failed")

    for slot, (temperature, sun) in enumerate(zip(temperatures, sunlight)):
        start = slot * dt
        for job in jobs:
            if job["arrival_s"] == start:
                queue.append((job, job["work"]))
        available = battery + dt * (trace["sun_mw"] if sun else 0)
        idle = dt * trace["idle_mw"]
        below_reserve = available - idle < reserve
        reserve_slots += below_reserve
        if temperature >= trace["warn_deci_c"]:
            hot = True
        elif temperature <= trace["release_deci_c"]:
            hot = False
        # Shared supervisor: no active work above the hard limit or below reserve.
        # The fixture prescribes temperature; it models no thermal feedback.
        def permitted(action):
            return action == DEFER or (
                temperature < 850 and (not hot or action == THROTTLE)
                and available - idle - dt * power[action] >= reserve
                and battery * 1000 // cap > 200
            )

        if lib:
            # Use hold-last environmental drift, not future measured temperatures.
            drift = 0 if slot == 0 else temperature - temperatures[slot - 1]
            inp = abi.make_input(
                flags=abi.READY | abi.LOW_PREC_OK, temp=500 + temperature,
                warn=500 + trace["warn_deci_c"], release=500 + trace["release_deci_c"],
                batt_pct=battery * 1000 // cap, drift=100 + max(-100, min(100, drift)),
                risk=0, saa=0,
            )
            rc = lib.otr_sched_step(C.byref(ctx), C.byref(inp), C.byref(tlm))
            if rc != 0 or tlm.action >= len(WORK):
                raise RuntimeError(f"unexpected scheduler result at slot {slot}: {rc}")
            action = tlm.action if permitted(tlm.action) else DEFER
        else:
            action = next(a for a in (NOMINAL, ABFT, LOW_PREC, THROTTLE, DEFER) if permitted(a))

        if not queue:
            action = DEFER
        elif action == DEFER:
            deferred += 1
        served_idle = min(available, idle)
        unserved += idle - served_idle
        idle_energy += served_idle
        active = dt * power[action]
        extra_energy += active
        battery = min(cap, available - served_idle - active)
        minimum = min(minimum, battery)

        capacity = WORK[action]
        while queue and capacity:
            job, residual = queue.popleft()
            work = min(residual, capacity)
            delivered += work
            capacity -= work
            if residual == work:
                completed.append(job["id"])
            else:
                queue.appendleft((job, residual - work))
        # Work ends at the slot boundary. A completion exactly at deadline counts.
        still_pending = deque()
        for job, residual in queue:
            if job["deadline_s"] <= start + dt:
                missed.append(job["id"])
            else:
                still_pending.append((job, residual))
        queue = still_pending

    if queue or len(completed) + len(missed) != len(jobs):
        raise RuntimeError("job accounting failed")
    return {
        "on_time_jobs": completed, "missed_jobs": missed, "work_quanta": delivered,
        "idle_energy_mj": idle_energy, "compute_energy_mj": extra_energy,
        "min_battery_mj": minimum, "final_battery_mj": battery,
        "deferred_busy_slots": deferred, "reserve_pressure_slots": reserve_slots,
        "unserved_idle_energy_mj": unserved,
    }


def check_quorum(lib):
    """Flip each bit of each replica in a nominal state, then check lost quorum."""
    original, expected = abi.OtrCtx(), abi.OtrTlm()
    inp = abi.make_input()
    assert lib.otr_sched_init(C.byref(original)) == 0
    assert lib.otr_sched_step(C.byref(original), C.byref(inp), C.byref(expected)) == 0
    seeded = bytes(original)
    clean = abi.OtrCtx.from_buffer_copy(seeded)
    assert lib.otr_sched_step(C.byref(clean), C.byref(inp), C.byref(expected)) == 0
    copy_size = C.sizeof(abi.OtrCopy)
    for byte_index in range(len(seeded)):
        for bit in range(8):
            mutated = bytearray(seeded)
            mutated[byte_index] ^= 1 << bit
            trial = abi.OtrCtx.from_buffer_copy(mutated)
            output = abi.OtrTlm()
            assert lib.otr_sched_step(C.byref(trial), C.byref(inp), C.byref(output)) == 0
            assert bytes(output) == bytes(expected) and bytes(trial) == bytes(clean)
    for a, b in ((0, 1), (0, 2), (1, 2)):
        failed = abi.OtrCtx.from_buffer_copy(seeded)
        assert copy_size * 3 == C.sizeof(failed)
        failed.copy[a].crc ^= 1
        failed.copy[b].crc ^= 1
        output = abi.OtrTlm()
        assert lib.otr_sched_step(C.byref(failed), C.byref(inp), C.byref(output)) == 1
        assert (output.mode, output.action, output.request) == (SAFE_HOLD, DEFER, KEEP_OFF)
        assert lib.otr_sched_step(C.byref(failed), C.byref(inp), C.byref(output)) == 0
        assert (output.mode, output.action, output.request) == (SAFE_HOLD, DEFER, KEEP_OFF)
    return {"single_bit_cases": len(seeded) * 8, "no_quorum_pairs": 3}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trace", type=Path, help="evaluate a new public or synthetic JSON trace")
    mode.add_argument("--record-local", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run without python -O so fault-test assertions are enabled")
    try:
        trace, digest = load_trace(args.trace or HERE / "trace.json")
    except (OSError, ValueError, RecursionError) as error:
        parser.error(f"invalid trace: {error}")
    lib = bind()
    report = {
        "scenario": trace["scenario"], "released_work_quanta": sum(j["work"] for j in trace["jobs"]),
        "c99": run(trace, lib), "reactive": run(trace), "quorum": check_quorum(lib),
    }
    if args.trace:
        report["input_sha256"] = digest
        report["incremental_action_power_mw"] = dict(zip((*ACTION_NAMES, "defer"), action_power_mw(trace)))
        report["model_scope"] = "host-only replay; prescribed temperature and assumed action power"
        report["decision_metrics"] = {
            key: {
                "deadline_misses": len(report[key]["missed_jobs"]),
                "minimum_reserve_margin_mj": report[key]["min_battery_mj"] - trace["battery_reserve_mj"],
                "idle_energy_shortfall_mj": report[key]["unserved_idle_energy_mj"],
            } for key in ("c99", "reactive")
        }
    formatted = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if not args.trace and not args.record_local and formatted != (HERE / "expected.json").read_text():
        print(formatted, end="")
        raise SystemExit("Replay differs from expected.json")
    print(formatted, end="")


if __name__ == "__main__":
    main()
