#!/usr/bin/env python3
"""Deterministic golden-vector replay for libotr.so v1.1.0 (includes multi-tick FDIR safety checks)."""
import ctypes
import sys

OTR_SLOTS = 20
OTR_FRAME_BYTES = 24

READY = 1
HEARTBEAT_LOST = 2
SEL_TRIP = 4
SEU = 8
REARM = 16
RESET_ACK = 32
LOW_PREC_OK = 64
THERMAL_TRIP = 128


class OtrInput(ctypes.Structure):
    _fields_ = [
        ("valid", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("age_ms", ctypes.c_uint32),
        ("eph_age_s", ctypes.c_uint32),
        ("temp", ctypes.c_uint32),
        ("warn", ctypes.c_uint32),
        ("release", ctypes.c_uint32),
        ("rad_guard", ctypes.c_uint32),
        ("pcm_pct", ctypes.c_uint32),
        ("batt_pct", ctypes.c_uint32),
        ("rearm_seq", ctypes.c_uint32),
        ("reset_timeout", ctypes.c_uint32),
        ("risk", ctypes.c_uint32 * OTR_SLOTS),
        ("saa", ctypes.c_uint32 * OTR_SLOTS),
        ("drift", ctypes.c_uint32 * OTR_SLOTS),
    ]


class OtrTlm(ctypes.Structure):
    _fields_ = [
        ("mode", ctypes.c_uint32),
        ("action", ctypes.c_uint32),
        ("request", ctypes.c_uint32),
        ("attempts", ctypes.c_uint32),
        ("hot", ctypes.c_uint32),
        ("last_rearm_seq", ctypes.c_uint32),
        ("reset_pending", ctypes.c_uint32),
    ]


class OtrCopy(ctypes.Structure):
    _fields_ = [("data", OtrTlm), ("crc", ctypes.c_uint32)]


class OtrCtx(ctypes.Structure):
    _fields_ = [("copy", OtrCopy * 3)]


class OtrFrame(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("session", ctypes.c_uint32),
        ("seq", ctypes.c_uint32),
        ("value", ctypes.c_uint32),
        ("detail", ctypes.c_uint32),
    ]


def make_input(**kw):
    inp = OtrInput()
    inp.valid = kw.get("valid", 1)
    inp.flags = kw.get("flags", READY)
    inp.age_ms = kw.get("age_ms", 0)
    inp.eph_age_s = kw.get("eph_age_s", 0)
    inp.temp = kw.get("temp", 1000)
    inp.warn = kw.get("warn", 1300)
    inp.release = kw.get("release", 1280)
    inp.rad_guard = kw.get("rad_guard", 600)
    inp.pcm_pct = kw.get("pcm_pct", 200)
    inp.batt_pct = kw.get("batt_pct", 800)
    inp.rearm_seq = kw.get("rearm_seq", 0)
    inp.reset_timeout = kw.get("reset_timeout", 0)
    drift_val = kw.get("drift", 96)
    risk_val = kw.get("risk", 0)
    saa_val = kw.get("saa", 0)
    for k in range(OTR_SLOTS):
        inp.drift[k] = drift_val[k] if isinstance(drift_val, (list, tuple)) else drift_val
        inp.risk[k] = risk_val[k] if isinstance(risk_val, (list, tuple)) else risk_val
        inp.saa[k] = saa_val[k] if isinstance(saa_val, (list, tuple)) else saa_val
    return inp


def main():
    lib_path = sys.argv[1] if len(sys.argv) > 1 else "./libotr.so"
    lib = ctypes.CDLL(lib_path)
    lib.otr_sched_init.argtypes = [ctypes.POINTER(OtrCtx)]
    lib.otr_sched_init.restype = ctypes.c_int
    lib.otr_sched_step.argtypes = [ctypes.POINTER(OtrCtx), ctypes.POINTER(OtrInput), ctypes.POINTER(OtrTlm)]
    lib.otr_sched_step.restype = ctypes.c_int
    lib.otr_pack.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OtrFrame)]
    lib.otr_pack.restype = ctypes.c_int

    ctx = OtrCtx()
    out = OtrTlm()
    assert lib.otr_sched_init(ctypes.byref(ctx)) == 0

    def emit(label, inp):
        rc = lib.otr_sched_step(ctypes.byref(ctx), ctypes.byref(inp), ctypes.byref(out))
        print(f"{label},{rc},{out.mode},{out.action},{out.request},{out.attempts},{out.hot},{out.reset_pending}")

    emit("nominal", make_input(temp=1000))
    emit("corrected upset", make_input(flags=READY | SEU, temp=1000))
    emit("hot and guarded", make_input(flags=READY | SEU, temp=1310))
    emit("throttle", make_input(temp=1290))
    emit("SAA", make_input(temp=1290, saa=1))
    # Idempotent reset check: pending reset MUST NOT burn attempt 2 before timeout
    emit("reset one", make_input(flags=READY | HEARTBEAT_LOST, temp=1290))
    emit("reset pending idempotent", make_input(flags=READY | HEARTBEAT_LOST, temp=1290, reset_timeout=0))
    emit("reset ack", make_input(flags=READY | RESET_ACK, temp=1290))
    emit("reset two", make_input(flags=READY | HEARTBEAT_LOST, temp=1290))
    emit("reset two timeout escalates", make_input(flags=READY | HEARTBEAT_LOST, temp=1290, reset_timeout=1))
    # SEL rail trip + unsafe rearm with HEARTBEAT_LOST MUST stay isolated
    emit("rail trip", make_input(flags=READY | SEL_TRIP, temp=1000))
    emit("rearm blocked by hb lost", make_input(flags=REARM | HEARTBEAT_LOST, temp=1000, rearm_seq=1))
    emit("rearm blocked by missing ready", make_input(flags=REARM, temp=1000, rearm_seq=1))
    emit("authorized release seq 1", make_input(flags=READY | REARM, temp=1000, rearm_seq=1))
    # Stale held rearm_seq=1 MUST NOT release a subsequent trip
    emit("85 C inclusive", make_input(temp=1350))
    emit("held rearm seq 1 blocked", make_input(flags=READY | REARM, temp=1000, rearm_seq=1))
    emit("fresh rearm seq 2", make_input(flags=READY | REARM, temp=1000, rearm_seq=2))
    # TMR quorum checks
    ctx.copy[0].data.mode = 99
    emit("one corrupt copy", make_input(temp=1000))
    ctx.copy[0].data.mode = 99
    ctx.copy[1].data.mode = 88
    emit("no quorum", make_input(temp=1000))
    emit("fresh rearm seq 3", make_input(flags=READY | REARM, temp=1000, rearm_seq=3))
    # Lookahead + PCM headroom differentiation (identical temp=1160, different pcm_pct)
    emit("pcm healthy lookahead", make_input(flags=READY | LOW_PREC_OK, temp=1160, drift=98, pcm_pct=200))
    emit("pcm depleted lookahead", make_input(flags=READY | LOW_PREC_OK, temp=1160, drift=98, pcm_pct=900))
    # Low battery reserve enforces DEFER
    emit("low battery defer", make_input(flags=READY | LOW_PREC_OK, temp=1000, batt_pct=150))

    frame = OtrFrame(type=1, session=1, seq=1, value=900, detail=14)
    buf = ctypes.create_string_buffer(OTR_FRAME_BYTES)
    assert lib.otr_pack(buf, OTR_FRAME_BYTES, ctypes.byref(frame)) == 0
    print(f"wire,{buf.raw.hex()}")


if __name__ == "__main__":
    main()
