"""Forecast Pictures · speech-only speed shaping, measured in source seconds."""

import ctypes as ct
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

RATE = 48000
HOP = 1600


def schedule(audio, words, segments, protect, boost, strength):
    """Measure energy and vocal periodicity on a 30 Hz clock. Keep attacks and pauses."""
    if not 0 <= strength <= 1.5:
        raise ValueError("PACE must be within [0, 1.5]")
    t = np.arange((len(audio) + HOP - 1) // HOP) / 30 + 1 / 60
    source = t.copy()
    for at, a, b in segments:
        source[t >= at] = t[t >= at] - at + a
    x = np.pad(audio, (0, len(t) * HOP - len(audio))).reshape(-1, HOP)[:, ::4].astype(float)
    x -= x.mean(axis=1, keepdims=True)
    energy = np.sqrt((x * x).mean(axis=1))
    periodic = np.zeros(len(t))
    for i in range(0, len(t), 1000):
        block = x[i : i + 1000]
        ac = np.fft.irfft(abs(np.fft.rfft(block, n=800)) ** 2)
        periodic[i : i + len(block)] = ac[:, 24:160].max(1) / (ac[:, 0] + 1e-10)
    active = (energy > max(0.002, np.percentile(energy, 90) * 0.075)) & (periodic > 0.28)
    times = np.array([w[0] for w in words])
    if not len(times) or not np.isfinite(times).all() or np.any(np.diff(times) < 0):
        raise ValueError("Check work/words.json")
    rate = np.zeros(len(t))
    for i, (a, word) in enumerate(words):
        b = min(a + 0.75, times[i + 1] if i + 1 < len(times) else a + 0.4)
        lo, hi = np.searchsorted(source, [a + 0.048, b - 0.012])
        if hi <= lo:
            continue
        voiced = active[lo:hi].sum() / 30
        density = np.diff(np.searchsorted(times, [a - 0.8, a + 0.8]))[0] / 1.6
        slow = np.clip((5.4 - density) / 3, 0, 1)
        rate[lo:hi] = slow * 0.055 + np.clip((voiced - 0.065) / 0.23, 0, 1) * 0.135
    for a, b, gain in boost:
        if not (0 <= a < b < float("inf")) or not 0 <= gain <= 0.25:
            raise ValueError("Expected (start, end, 0..0.25)")
        mask = (source >= a) & (source < b)
        rate[mask] = np.maximum(rate[mask], gain)
    rate = np.convolve(np.pad(rate * active, 2), [0.08, 0.24, 0.36, 0.24, 0.08], mode="valid")
    rate[~active] = 0
    for a, b in protect:
        if not (0 <= a < b < float("inf")):
            raise ValueError("Invalid PROTECT interval")
        rate[(source >= a - 1 / 30) & (source <= b + 1 / 30)] = 0
    for at, _, _ in segments:
        rate[abs(t - at) < 0.067] = 0
    return 1 + np.clip(rate * strength, 0, 0.23)


def tune(path, words, segments, protect, boost, strength, clockfile):
    x, sr = sf.read(path, dtype="float32")
    if sr != RATE or x.ndim != 1 or not 4800 <= len(x) < RATE * 3600:
        raise ValueError("Expected mono 48 kHz, 0.1 s to <1 h")
    speed = schedule(x, words, segments, protect, boost, strength)
    ticks = np.rint(np.r_[0, np.cumsum(HOP / speed)]).astype("int64")
    n = len(speed) * HOP
    stereo = np.repeat(np.pad(x, (0, n - len(x)))[:, None], 2, axis=1)
    y = np.empty((ticks[-1], 2), "f")
    meta = np.empty(((len(y) + 647) // 648, 6), "d")
    with tempfile.TemporaryDirectory() as folder:
        lib = Path(folder) / "adapt.so"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O3",
                "-shared",
                "-fPIC",
                str(Path(__file__).with_name("syllable.cpp")),
                "-o",
                lib,
            ],
            check=True,
        )
        fn = ct.CDLL(str(lib)).adapt
        fn.argtypes = [ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_void_p]
        rows = fn(
            stereo.ctypes.data,
            len(speed),
            ticks.ctypes.data,
            y.ctypes.data,
            meta.ctypes.data,
        )
    if rows != len(meta) or not np.isfinite(y).all():
        raise RuntimeError("Invalid tempo output")
    size = round(ticks[-1] - (n - len(x)) / speed[-1])
    report = {
        "input_seconds": len(x) / RATE,
        "output_seconds": size / RATE,
        "peak_speed": float(speed.max()),
        "adjusted_frames": int((speed > 1).sum()),
        "alignment_ms": float(abs(meta[:, 4]).max() / 48),
    }
    if report["alignment_ms"] > 16:
        raise RuntimeError(report)
    sf.write(path, y[:size, 0], RATE, subtype="FLOAT")
    np.save(clockfile, ticks)
    clockfile.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print(report)


def maps(path):
    ticks = np.load(path, allow_pickle=False) / RATE
    if (
        ticks.ndim != 1
        or len(ticks) < 2
        or ticks[0] != 0
        or not np.isfinite(ticks).all()
        or not np.all(np.diff(ticks) > 0)
    ):
        raise ValueError("Invalid timing map. Rerun cut.")
    raw = np.arange(len(ticks)) / 30
    return lambda t: float(np.interp(t, raw, ticks)), lambda t: float(np.interp(t, ticks, raw))
