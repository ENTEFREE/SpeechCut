"""Offline DSP regression. No footage or model downloads required."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/speechcut/engine/scripts"))
import pace


class Timing(unittest.TestCase):
    def setUp(self):
        t = np.arange(48000 * 4) / 48000
        self.x = 0.32 * np.sin(t * 2 * np.pi * 173)
        self.x[48000:72000] = 0
        self.words = [[i * 0.4, "a"] for i in range(10)]
        self.segments = [(0.0, 0.0, 4.0)]

    def test_retains_pitch_and_pause(self):
        with tempfile.TemporaryDirectory() as temp:
            wav = Path(temp) / "v.wav"
            clock = Path(temp) / "p.npy"
            sf.write(wav, self.x, 48000, subtype="FLOAT")
            pace.tune(wav, self.words, self.segments, [(2.0, 2.6)], [], 1.0, clock)
            y, sr = sf.read(wav)
            self.assertLess(len(y), len(self.x))
            f, g = pace.maps(clock)
            for t in np.arange(0.01, 3.99, 0.03):
                self.assertAlmostEqual(g(f(t)), t, places=6)
            self.assertAlmostEqual(f(2.6) - f(2), 0.6, places=5)
            self.assertAlmostEqual(f(1.5) - f(1), 0.5, places=5)
            a = y[int(0.1 * sr) : int(0.75 * sr)]
            freq = np.fft.rfftfreq(len(a), 1 / sr)[np.argmax(abs(np.fft.rfft(a)))]
            self.assertLess(abs(freq - 173), 1)

    def test_off(self):
        rates = pace.schedule(self.x, self.words, self.segments, [], [], 0)
        self.assertTrue(np.all(rates == 1))

    def test_bad_interval(self):
        with self.assertRaises(ValueError):
            pace.schedule(self.x, self.words, self.segments, [(2, 1)], [], 1)

    def test_silence(self):
        rates = pace.schedule(self.x * 0, self.words, self.segments, [], [(0, 4, 0.2)], 1)
        self.assertTrue(np.all(rates == 1))


if __name__ == "__main__":
    unittest.main()
