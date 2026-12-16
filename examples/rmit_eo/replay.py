"""Synthetic payload-work replay; no hardware access or network use."""
import ctypes as C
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
    dt = trace["slot_s"]
    cap, reserve = trace["battery_capacity_mj"], trace["battery_reserve_mj"]
    battery = trace["initial_battery_mj"]
    temperatures = trace["temperature_trace_deci_c"]
    sunlight = trace["sunlight"]
    jobs = trace["jobs"]
    if dt != 30 or len(temperatures) != len(sunlight) or not temperatures:
        raise ValueError("the core requires matched telemetry arrays and 30 s slots")
    if not 0 <= reserve <= battery <= cap or cap <= 0:
        raise ValueError("invalid battery bounds")
    ids = [job["id"] for job in jobs]
    if len(ids) != len(set(ids)) or any(
        not 0 <= j["arrival_s"] < j["deadline_s"] <= dt * len(sunlight)
        or j["arrival_s"] % dt or j["deadline_s"] % dt or j["work"] <= 0 for j in jobs
    ):
        raise ValueError("jobs must have unique IDs and valid slot-aligned times")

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
                and available - idle - dt * POWER_MW[action] >= reserve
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
        active = dt * POWER_MW[action]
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
    if not __debug__:
        raise SystemExit("Run without python -O so fault-test assertions are enabled")
    trace = json.loads((HERE / "trace.json").read_text())
    lib = bind()
    report = {
        "scenario": trace["scenario"], "released_work_quanta": sum(j["work"] for j in trace["jobs"]),
        "c99": run(trace, lib), "reactive": run(trace), "quorum": check_quorum(lib),
    }
    formatted = json.dumps(report, indent=2, sort_keys=True) + "\n"
    golden = HERE / "expected.json"
    if len(sys.argv) == 2 and sys.argv[1] == "--record-local":
        print(formatted, end="")
        return
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python3 examples/rmit_eo/replay.py")
    if formatted != golden.read_text():
        print(formatted, end="")
        raise SystemExit("Replay differs from expected.json")
    print(formatted, end="")


if __name__ == "__main__":
    main()
