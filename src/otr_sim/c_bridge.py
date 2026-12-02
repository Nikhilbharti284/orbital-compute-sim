"""Python ctypes bridge to the compiled C99 flight scheduler (libotr.so v1.1.0)."""
from __future__ import annotations
import ctypes
from pathlib import Path
from typing import Sequence

OTR_SLOTS = 20
OTR_FRAME_BYTES = 24

MODE_BOOT = 0
MODE_NOMINAL = 1
MODE_ABFT_GUARDED = 2
MODE_THERMAL_THROTTLE = 3
MODE_SAA_DEFER = 4
MODE_SEFI_WARM_REBOOT = 5
MODE_SEL_POWER_ISOLATE = 6
MODE_SAFE_HOLD = 7

ACT_RUN_NOMINAL = 0
ACT_RUN_ABFT = 1
ACT_RUN_LOW_PREC = 2
ACT_THROTTLE_50 = 3
ACT_DEFER = 4

REQ_NONE = 0
REQ_WARM_RESET = 1
REQ_KEEP_OFF = 2

FLAG_READY = 1
FLAG_HEARTBEAT_LOST = 2
FLAG_SEL_TRIP = 4
FLAG_SEU = 8
FLAG_REARM = 16
FLAG_RESET_ACK = 32
FLAG_LOW_PREC_OK = 64
FLAG_THERMAL_TRIP = 128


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


def temp_c_to_deci_offset(temp_c: float) -> int:
    val = int(round(temp_c * 10.0)) + 500
    return max(0, min(1750, val))


def drift_c_per_slot_to_offset(drift_c: float) -> int:
    val = int(round(drift_c * 10.0)) + 100
    return max(0, min(200, val))


class FlightSchedulerC99:
    """Thin ctypes wrapper invoking the compiled libotr.so v1.1.0 binary."""

    def __init__(self, lib_path: str | Path | None = None):
        if lib_path is None:
            lib_path = Path(__file__).resolve().parents[2] / "c_flight" / "libotr.so"
        self._lib = ctypes.CDLL(str(lib_path))
        self._lib.otr_sched_init.argtypes = [ctypes.POINTER(OtrCtx)]
        self._lib.otr_sched_init.restype = ctypes.c_int
        self._lib.otr_sched_step.argtypes = [
            ctypes.POINTER(OtrCtx), ctypes.POINTER(OtrInput), ctypes.POINTER(OtrTlm)
        ]
        self._lib.otr_sched_step.restype = ctypes.c_int
        self._lib.otr_pack.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OtrFrame)]
        self._lib.otr_pack.restype = ctypes.c_int
        self._lib.otr_unpack.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OtrFrame)]
        self._lib.otr_unpack.restype = ctypes.c_int

        self.ctx = OtrCtx()
        rc = self._lib.otr_sched_init(ctypes.byref(self.ctx))
        if rc != 0:
            raise RuntimeError(f"otr_sched_init failed with rc={rc}")

    def step(
        self,
        temp_c: float,
        risk_forecast: Sequence[int],
        saa_forecast: Sequence[int],
        drift_c_forecast: Sequence[float],
        pcm_frac: float = 0.2,
        batt_soc: float = 0.8,
        flags: int = FLAG_READY | FLAG_LOW_PREC_OK,
        warn_c: float = 80.0,
        release_c: float = 76.0,
        rad_guard: int = 550,
        rearm_seq: int = 0,
        reset_timeout: int = 0,
        age_ms: int = 50,
        eph_age_s: int = 10,
        valid: int = 1,
    ) -> dict[str, int]:
        inp = OtrInput()
        inp.valid = valid
        inp.flags = flags
        inp.age_ms = age_ms
        inp.eph_age_s = eph_age_s
        inp.temp = temp_c_to_deci_offset(temp_c)
        inp.warn = temp_c_to_deci_offset(warn_c)
        inp.release = temp_c_to_deci_offset(release_c)
        inp.rad_guard = rad_guard
        inp.pcm_pct = max(0, min(1000, int(round(pcm_frac * 1000.0))))
        inp.batt_pct = max(0, min(1000, int(round(batt_soc * 1000.0))))
        inp.rearm_seq = rearm_seq
        inp.reset_timeout = reset_timeout
        for k in range(OTR_SLOTS):
            inp.risk[k] = max(0, min(1000, int(risk_forecast[k])))
            inp.saa[k] = 1 if int(saa_forecast[k]) else 0
            inp.drift[k] = drift_c_per_slot_to_offset(float(drift_c_forecast[k]))

        out = OtrTlm()
        rc = self._lib.otr_sched_step(ctypes.byref(self.ctx), ctypes.byref(inp), ctypes.byref(out))
        return {
            "rc": int(rc),
            "mode": int(out.mode),
            "action": int(out.action),
            "request": int(out.request),
            "attempts": int(out.attempts),
            "hot": int(out.hot),
            "last_rearm_seq": int(out.last_rearm_seq),
            "reset_pending": int(out.reset_pending),
        }

    def pack_frame(self, ftype: int, session: int, seq: int, value: int, detail: int) -> bytes:
        frame = OtrFrame(type=ftype, session=session, seq=seq, value=value, detail=detail)
        buf = ctypes.create_string_buffer(OTR_FRAME_BYTES)
        rc = self._lib.otr_pack(buf, OTR_FRAME_BYTES, ctypes.byref(frame))
        if rc != 0:
            raise ValueError(f"otr_pack rejected frame (rc={rc})")
        return buf.raw

    def unpack_frame(self, raw: bytes) -> dict[str, int]:
        frame = OtrFrame()
        rc = self._lib.otr_unpack(raw, len(raw), ctypes.byref(frame))
        if rc != 0:
            raise ValueError(f"otr_unpack rejected packet (rc={rc})")
        return {
            "type": int(frame.type),
            "session": int(frame.session),
            "seq": int(frame.seq),
            "value": int(frame.value),
            "detail": int(frame.detail),
        }
