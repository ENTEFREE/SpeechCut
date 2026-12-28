"""Local regression suite. No personal media, network access or ML weights."""

import json
import os
import subprocess as sp
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

SKILL = Path(__file__).resolve().parents[1] / "skills" / "speechcut"
ENGINE = SKILL / "engine" / "scripts"
sys.path.insert(0, str(ENGINE))
import pace


class Project(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="speechcut test ")
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)
        (self.path / "work").mkdir()
        self.write("source.mp4", "placeholder")
        self.write("plan.py", 'SOURCE="source.mp4"\nSIZE=(360,640)\nKEEP=[(0,2.5)]\nPACE=0\n')
        self.write(
            "work/words.json",
            json.dumps([[0.2 * i + 0.05, ch] for i, ch in enumerate("二零二六年到了吗")]),
        )
        self.write("lines.txt", "2026 年，\n到了吗？\n")
        self.write("second.txt", "1-2 Is it 2026?\n")

    def write(self, name, s):
        (self.path / name).write_text(s, encoding="utf-8")

    def add(self, s):
        with (self.path / "plan.py").open("a", encoding="utf-8") as f:
            print(s, file=f)

    def execute(self, code, success=True, message=""):
        init = f"import sys; sys.path.insert(0,{str(ENGINE)!r});"
        result = sp.run(
            [sys.executable, "-I", "-B", "-c", init + code],
            cwd=self.path,
            check=False,
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "ORT_DISABLE_TELEMETRY": "1"},
        )
        self.assertEqual(result.returncode == 0, success, result.stderr + result.stdout)
        self.assertIn(message, result.stderr + result.stdout)
        return result.stdout

    def test_numbers_and_punctuation(self):
        self.execute("import subtitles; assert not subtitles.align()")
        self.assertIn("2026 年，", (self.path / "中文.srt").read_text())
        self.assertIn("Is it 2026?", (self.path / "English.srt").read_text())
        self.assertIn("00:00:00,010", (self.path / "中文.srt").read_text())

    def test_optional_caption_anchor(self):
        self.add("CAPTION_STARTS={2:1.2}")
        self.execute("import subtitles; subtitles.align()")
        self.assertIn("00:00:01,200", (self.path / "中文.srt").read_text())
        self.add("CAPTION_STARTS={2:3}")
        self.execute("import subtitles; subtitles.align()", False, "Bad CAPTION_STARTS")

    def test_wrap_at_a_chinese_clause(self):
        self.execute(
            "import subtitles as s; font=type('Font',(),{'getlength':staticmethod(len)})();"
            "assert s.wrap('这就结束了，大家都回家去吧。',font,10)==['这就结束了，','大家都回家去吧。'];"
            "assert all(not r.startswith('。') for r in s.wrap('我们学会使用 AI 创作。',font,9));"
            "assert s.wrap('We keep walking',font,10)==['We keep','walking']"
        )

    def test_both_tracks_move_together_inside_the_safe_area(self):
        self.add("CAPTION_SHIFT=56")
        self.execute(
            "import subtitles as s; s.align();p=s.build_ass('V');"
            "text=open(p,encoding='utf-8').read();"
            "assert 'pos(540,1511)' in text and 'pos(540,1518)' in text"
        )
        self.add("CAPTION_SHIFT=61")
        self.execute("import subtitles as s; s.build_ass('V')", False, "CAPTION_SHIFT")

    def test_short_cues_survive_render(self):
        self.execute(
            "import subtitles as s; rows=[(0.1,0.32,'好')]; assert list(s._outside_big(rows,[(1,2)]))==rows"
        )

    def test_untranslated_title_keeps_english(self):
        self.add('BIG=[dict(start=.02,end=2.3,lines=["到了吗"])]')
        self.execute("import subtitles as s; s.align(); s.build_ass('V')")
        ass = (self.path / "work/V.ass").read_text()
        self.assertIn("Is it 2026?", ass)
        self.assertIn(",Big,", ass)
        self.add('BIG[0]["second"]="Here yet?"')
        self.execute("import subtitles as s; s.build_ass('V')")
        ass = (self.path / "work/V.ass").read_text()
        self.assertIn("Here yet?", ass)
        self.assertNotIn("Is it 2026?", ass)

    def test_reject_overlapping_titles(self):
        self.add('BIG=[dict(start=.02,end=1.8,lines=["先"]),dict(start=1,end=2,lines=["后"])]')
        self.execute("import subtitles as s; s.align(); s.build_ass('H')", False, "BIG timing")

    def test_title_only_cover_without_video(self):
        self.add("FACE=None")
        self.add(
            'COVER=dict(mode="type",vertical=[("这一句",91),("如何",93),("换气",166)],vertical_band=("口播剪辑",60))'
        )
        self.execute("import koubou; koubou.cover('V')")
        from PIL import Image

        with Image.open(self.path / "cover_vertical.png") as im:
            self.assertEqual(im.size, (1080, 1440))

    def test_missing_translation_is_flagged(self):
        self.write("second.txt", "2 Is it here?\n")
        self.execute("import subtitles; print(subtitles.align())", message="没有译文的行")

    def test_reject_ranges(self):
        for s in (
            "1-2 One\n2 Two",
            "2 Two\n1 One",
            "0 One",
            "1-3 Three",
            "1-2-3 Bad",
            "2-1 Bad",
            "1-2 ",
        ):
            with self.subTest(s=s):
                self.write("second.txt", s)
                self.execute("import subtitles; subtitles.align()", False)

    def test_mono(self):
        (self.path / "second.txt").rename(self.path / "notes.txt")
        self.execute("import subtitles; subtitles.align()")
        self.assertTrue((self.path / "中文.srt").is_file())
        self.assertFalse((self.path / "English.srt").exists())

    def test_unsafe_caption_override(self):
        self.execute(r'from subtitles import _plain; assert _plain(r"{\pos(0,0)}") == "｛＼pos(0,0)｝"')

    def test_reject_bad_keep_ranges(self):
        for keep in ([], [(0, 0)], [(0, 0.015)], [(0, 1), (0.5, 2)], [(-1, 1)]):
            with self.subTest(keep=keep):
                self.add("KEEP=" + repr(keep))
                self.execute("import common", False, "KEEP")

    def test_freshness(self):
        self.execute("import common as c; [c.mark_done(s) for s in ('cut','align','sound')]")
        self.execute("import common as c; c.need_fresh('cut','align','sound')")
        self.write("second.txt", "1-2 Has 2026 arrived?\n")
        self.execute("import common as c; c.need_fresh('align')", False, "align")
        self.execute("import common as c; c.need_fresh('cut','sound')")
        self.write("score.py", "# revision")
        self.execute("import common as c; c.need_fresh('sound')", False, "sound")
        self.add("PROTECT=[(0.1,0.6)]")
        self.execute("import common as c; c.need_fresh('cut')", False, "cut")

    def test_avoid_overwrite(self):
        self.execute("import common as c; [c.mark_done(s) for s in ('cut','align','sound')]")
        self.add("FACE=(180,290,150)")
        self.write("export.mp4", "original")
        self.execute('import koubou; koubou.render("V","export.mp4")', False, "Existing files")
        self.assertEqual((self.path / "export.mp4").read_text(), "original")

    def test_nonlinear_clock_across_cut(self):
        self.add("KEEP=[(0.,1.),(2.,3.)]\nPACE=1.")
        np.save(self.path / "work/pace.npy", np.arange(61) * 1440)
        self.execute(
            "import common as c; assert abs(c.to_output(2.5)-1.35)<1e-7; assert abs(c.to_source(1.35)-2.5)<1e-7; assert abs(c.to_output(1.5)-.9)<1e-7"
        )

    def test_reject_broken_clock(self):
        for x in ([0, 1, 1], [0, -1], [1, 2], [0, np.nan]):
            with self.subTest(values=x):
                np.save(self.path / "work/broken.npy", x)
                with self.assertRaises(ValueError):
                    pace.maps(self.path / "work/broken.npy")

    def test_refuse_invalid_tempos(self):
        for protect, boost, strength in (
            ([(-1, 0.4)], [], 1),
            ([], [(0, 1, 0.5)], 1),
            ([], [(0, np.nan, 0.1)], 1),
            ([], [], 1.6),
        ):
            with self.assertRaises(ValueError):
                pace.schedule(np.zeros(8000), [[0.01, "x"]], [(0, 0, 0.15)], protect, boost, strength)

    def test_denoiser_delay_padding(self):
        # Non-frame-aligned input with real speech energy right up to the last sample.
        raw = np.arange(96139, dtype=np.int16)
        sf.write(self.path / "raw.wav", raw, 48000, subtype="PCM_16")
        self.execute("import listen; assert listen._pad_for_delay('raw.wav','pad.wav')==96139")
        padded, sr = sf.read(self.path / "pad.wav", dtype="int16")
        self.assertEqual(sr, 48000)
        np.testing.assert_array_equal(padded[: len(raw)], raw)
        np.testing.assert_array_equal(padded[len(raw) :], np.zeros(1440, dtype=np.int16))
        self.assertEqual(sf.info(self.path / "raw.wav").frames, len(raw))

    def test_splice_bounds(self):
        sf.write(self.path / "work/voice0.wav", np.zeros(48000), 48000)
        self.execute("import voice; voice.splice()", False, "KEEP")

    def test_missing_audio_or_invalid_input(self):
        self.execute('import koubou; koubou.new("project","source.mp4")', False, "读不到视频画面")
        self.assertFalse((self.path / "project").exists())
        self.execute('import koubou; koubou.new("work","source.mp4")', False, "换个文件夹名")


if __name__ == "__main__":
    unittest.main()
