"""Offline tests for multi-take edits, private projects and local captions."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/speechcut/scripts"))
import take_edit as ed
import take_media as media
import takes
import translate_local as mt


def take(text, i=1, pause=0, duration=0.72, seconds=5):
    words = [
        (round(0.24 + j * 0.18 + (duration if pause and j >= pause else 0), 4), ch)
        for j, ch in enumerate(text)
    ]
    gaps = [(words[pause - 1][0] + 0.13, words[pause][0] - 0.06)] if pause else []
    return ed.take_data(
        {"index": i, "frame0": (i - 1) * 150, "frames": seconds * 30, "name": f"{i}.mov"}, words, gaps
    )


def transcript(segments):
    return "".join(ed.text_of(s["words"]) for s in segments)


class Inputs(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="SpeechCut test ")
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)
        self.names = ["1 Intro.MOV", "2 John's take.mp4", "10 尾声.mkv"]
        self.a, self.b, self.c = [self.path / n for n in self.names]
        for name in self.names + ["ignore.txt", ".other.mov"]:
            (self.path / name).write_text("demo", encoding="utf-8")
        (self.path / "more").mkdir()
        (self.path / "more" / "hidden.mp4").touch()
        (self.path / "link.mov").symlink_to(self.a)

    def test_select_folder(self):
        self.assertEqual(media.inputs([self.path]), [self.a, self.b, self.c])

    def test_list_preserves_order(self):
        self.assertEqual(media.inputs([self.b, self.c, self.a]), [self.b, self.c, self.a])

    def test_mixed_input_or_missing(self):
        for names in (
            [self.path, self.a],
            [self.a, self.path / "missing.mov"],
            [self.path / "ignore.txt"],
            [],
        ):
            with self.assertRaises(SystemExit):
                media.inputs(names)

    def test_new_project_only(self):
        with self.assertRaisesRegex(SystemExit, "new project"):
            takes.auto([str(self.path), str(self.a)], Mock(), Mock())
        self.assertEqual(self.a.read_text(), "demo")

    def test_flags_between_paths(self):
        args = takes.parser().parse_intermixed_args(
            ["out", "1.mov", "--pace", "0", "2.mov", "--zh-only"]
        )
        self.assertEqual(args.media, ["1.mov", "2.mov"])
        self.assertEqual(args.pace, 0)
        self.assertTrue(args.zh_only)

    def test_require_valid_pace_and_title(self):
        for flags in (["--pace", "nan"], ["--pace", "-1"], ["--title", "two|rows"]):
            with self.assertRaises(SystemExit):
                takes.auto([str(self.path / "new"), str(self.a)] + flags, Mock(), Mock())
            self.assertFalse((self.path / "new").exists())

    def test_identical_files_and_override(self):
        def info(p):
            return {"name": p.name, "sha256": "same", "frames": 31}

        for allow, count in ((False, 1), (True, 3)):
            with (
                patch.object(media, "details", info),
                patch.object(media, "normalize") as normal,
                patch.object(media, "command"),
                patch.object(media, "check_clock") as check,
            ):
                clips, skipped = media.assemble([self.a, self.b, self.c], self.path, allow)
            self.assertEqual([c["frame0"] for c in clips], [i * 31 for i in range(count)])
            self.assertEqual(len(skipped), 3 - count)
            self.assertEqual(normal.call_count, count)
            check.assert_called_once_with(self.path / "source.mov", count * 31)
            if not allow:
                self.assertEqual([s["duplicate_of"] for s in skipped], [1, 1])

    def test_rotation_pixel_aspect_and_stream(self):
        streams = [
            {"codec_type": "video", "index": 0, "disposition": {"attached_pic": 1}},
            {
                "codec_type": "video",
                "index": 1,
                "start_time": 0,
                "width": 720,
                "height": 540,
                "sample_aspect_ratio": "4:3",
                "avg_frame_rate": "25/1",
                "duration": 2.2,
                "side_data_list": [{"rotation": -90}],
                "color_transfer": "arib-std-b67",
            },
            {"codec_type": "audio", "index": 2, "duration": 2.1, "sample_rate": "44100"},
        ]
        with patch.object(media, "probe", return_value={"streams": streams, "format": {}}):
            row = media.details(self.a)
        self.assertEqual(row["size"], [540, 960])
        self.assertEqual(row["frames"], 63)
        self.assertEqual(row["video_stream"], 1)
        self.assertEqual(row["sample_rate"], 44100)
        self.assertEqual(row["hdr"], "arib-std-b67")

    def test_no_audio(self):
        with (
            patch.object(media, "probe", return_value={"streams": [{"codec_type": "video"}]}),
            self.assertRaisesRegex(SystemExit, "speech audio"),
        ):
            media.details(self.a)

    def test_refuse_drift(self):
        rows = [
            {"width": 1080, "height": 1920, "avg_frame_rate": "30/1", "nb_frames": 30},
            {"sample_rate": 48000, "duration": 1},
        ]
        with patch.object(media, "probe", return_value={"streams": rows}):
            media.check_clock(self.a, 30)
            rows[1]["duration"] = 0.995
            with self.assertRaisesRegex(SystemExit, "lost sync"):
                media.check_clock(self.a, 30)


class Editing(unittest.TestCase):
    def test_restart_within_take(self):
        a = take("还有三个还有三个原因", pause=4)
        self.assertEqual(transcript(ed.edit([a])), "还有三个原因")
        self.assertEqual(a["decisions"][0]["text"], "还有三个")

    def test_whole_fragment_then_complete_take(self):
        a, b = take("再看这个"), take("再看这个例子", 2)
        parts = ed.edit([a, b])
        self.assertEqual(transcript(parts), "再看这个例子")
        self.assertEqual(parts[0]["source"][0], 5.0)
        self.assertEqual(a["keep"], [])

    def test_only_overlapping_clause(self):
        a, b = take("大家好来看这个例子", pause=3), take("来看这个例子就懂了", 2)
        parts = ed.edit([a, b])
        self.assertEqual(transcript(parts), "大家好来看这个例子就懂了")
        self.assertEqual([s["clip"] for s in parts], [1, 2])
        self.assertEqual(a["decisions"][0]["reason"], "restarted in next take")

    def test_isolated_abandoned_opening(self):
        words = [(1.1, "当")] + [(3.9 + i * 0.2, c) for i, c in enumerate("当车轮转过来的时候")]
        a = ed.take_data(
            {"index": 1, "frame0": 0, "frames": 180, "name": "intro.mov"},
            words,
            [(0, 0.3), (0.32, 1.1), (1.5, 3.86)],
        )
        self.assertAlmostEqual(a["lo"], 0.91)
        self.assertEqual(transcript(ed.edit([a])), "当车轮转过来的时候")
        self.assertEqual(a["decisions"][0]["text"], "当")

    def test_keep_repeats(self):
        a, b = take("还有三个还有三个原因", pause=4), take("还有三个原因", 2)
        self.assertEqual(transcript(ed.edit([a, b], True)), "还有三个还有三个原因还有三个原因")

    def test_keep_emphasis_and_noisy_overlap(self):
        self.assertEqual(transcript(ed.edit([take("重要重要非常重要", pause=2)])), "重要重要非常重要")
        a, b = take("大家好我们来了"), take("我们来了这里", 2)
        self.assertEqual(transcript(ed.edit([a, b])), "大家好我们来了我们来了这里")
        self.assertTrue(a["warnings"])

    def test_long_gaps_and_override(self):
        for keep in [False, True]:
            a = take("认真听最后一句话", pause=3, duration=2.5)
            parts = ed.edit([a], keep_pauses=keep)
            self.assertEqual(len(parts), 1 if keep else 2)
            self.assertEqual(transcript(parts), "认真听最后一句话")

    def test_no_hallucinated_speech_in_a_quiet_gap(self):
        pcm = np.zeros(32000, dtype="float32")
        words = [(0.2 + 0.06 * i, c) for i, c in enumerate("这其实没说")]
        words += [(1.3, "真"), (1.5, "的")]
        kept, excluded = ed.supported_words(words, pcm)
        self.assertEqual(ed.text_of(kept), "真的")
        self.assertEqual(len(excluded), 1)
        pcm[5400:5600] = 0.002
        self.assertEqual(ed.supported_words(words, pcm), (words, []))

    def test_caption_breaks_keep_acronyms_and_all_tokens(self):
        tokens = "如果现在用a g i可以做得更好我们会怎么办".replace(" ", "")
        words = [(0.18 * i, c) for i, c in enumerate(tokens)]
        groups = ed.split_lines(words)
        self.assertTrue(any("AGI" in ed.text_of(group) for group in groups))
        self.assertEqual([w for group in groups for w in group], words)
        self.assertTrue(all(len(ed.text_of(group)) <= 15 for group in groups))

    def test_reject_invalid_recognition(self):
        for words in ([], [(-1, "甲")], [(1, "a"), (0.5, "b")], [(1, " ")]):
            with self.assertRaises(SystemExit):
                ed.take_data({"frames": 30, "name": "take.mov"}, words, [])

    def test_padding_does_not_cut_through_words(self):
        pcm = np.r_[np.zeros(9600), np.ones(28000) * 0.07, np.zeros(4800)]
        self.assertEqual(ed.digital_padding(pcm), (0.2, 0.1))
        self.assertEqual(ed.digital_padding(np.ones(48000) * 0.004), (0.0, 0.0))
        a, b = take("人", 1), take("来", 2)
        a["padding"] = (0.0, 0.1)
        b["padding"] = (0.15, 0.0)
        ed.bridge_edges(a, b)
        self.assertEqual((a["hi"], b["lo"]), (5.0, 0.0))

    def test_denoising_cannot_add_pre_echo_to_silence(self):
        with tempfile.TemporaryDirectory() as d:
            raw, clean = (Path(d) / name for name in ["raw.wav", "clean.wav"])
            x = np.full(160000, 4, dtype=np.int16)
            x[1700:2100] = 0
            x[43400:96800] = 0
            x[148000:] = 0
            y = np.full(len(x), 3400, dtype=np.int16)
            sf.write(raw, x, 48000)
            sf.write(clean, y, 48000)
            self.assertEqual(list(ed.zero_spans(raw)), [(43400, 96800), (148000, 160000)])
            self.assertEqual(ed.restore_silence(raw, clean), 2)
            out, _ = sf.read(clean, dtype="int16")
            self.assertEqual(out.shape, x.shape)
            np.testing.assert_array_equal(out[x != 0], y[x != 0])
            self.assertTrue(np.all(out[1700:2100] == 3400))
            self.assertEqual(np.max(out[43600:96600]), 0)
            self.assertEqual(np.max(out[148200:-150]), 0)
            self.assertLess(np.max(np.abs(np.diff(out[43400:43560]))), 45)

    def test_quiet_and_anchor(self):
        pcm = np.r_[np.ones(16000) * 0.1, np.zeros(32000), np.ones(16000) * 0.1]
        self.assertEqual(ed.quiet_spans(pcm), [(1.0, 3.0)])
        a, b = take("清晨出门"), take("晚上回家", 2)
        lines, starts = ed.captions(ed.edit([a, b]))
        self.assertEqual(lines, ["清晨出门", "晚上回家"])
        self.assertEqual(starts, {1: 0.17, 2: 5.17})

    def test_title_and_quotes(self):
        self.assertEqual([r[0] for r in ed.headline([], "甲|乙|丙")["vertical"]], ["甲", "乙", "丙"])
        self.assertEqual(len(ed.headline(["还有一个好消息"])["vertical"]), 3)
        for wrong in ["甲||丙", "甲乙丙", "甲|乙|\n", "甲|乙|丙|丁", "x" * 13 + "|a|b"]:
            with self.assertRaises(SystemExit):
                ed.headline([], wrong)

    def test_guard_homophones_identifiers_and_numbers(self):
        cases = [
            ("我今天在回来", "我今天再回来", True),
            ("你还记得他吗请说", "你还记得她吗请说", False),
            ("我们二人到了", "我们三人到了", False),
            ("我叫林平安", "我叫邻平安", False),
            ("听了这么多", "听了那么多", False),
        ]
        for a, b, accept in cases:
            changes = {
                "similarity": 0.96,
                "differences": [
                    {"before": x, "after": y, "position": i}
                    for i, (x, y) in enumerate(zip(a, b))
                    if x != y
                ],
            }
            rows, used = ed.contextual_reading([a[:2], a[2:]], changes)
            self.assertEqual("".join(rows), b if accept else a)
            self.assertEqual(bool(used), accept)

    def test_large_transcript_difference(self):
        changes = ed.check_wording(ed.edit([take("好好想一想")]), [(0, "再"), (1, "见")])
        self.assertLess(changes["similarity"], 0.9)
        self.assertEqual(ed.contextual_reading(["好好想一想"], changes), (["好好想一想"], []))


class Captions(unittest.TestCase):
    def test_structured_local_translation(self):
        self.assertEqual(mt.parse(' ["One.", "Two!"] [end of text]', 2), ["One.", "Two!"])
        for raw in ([], [""], ["一"], [{}], ["Two\nThree"], ["x" * 60], ["ok", "extra"]):
            with self.assertRaises(ValueError):
                mt.parse(json.dumps(raw), 1)
        with self.assertRaises(ValueError):
            mt.parse("Bad JSON", 1)
        with self.assertRaises(ValueError):
            mt.grammar(11)

    def test_orphan_cue_merges_only_when_adjacent(self):
        groups = takes.translation_units(
            [(0, 0.55, "直到"), (0.56, 2.0, "我回到家"), (2.4, 2.88, "才知道")]
        )
        self.assertEqual(groups, [[1, 2, 0, 2.0, "直到我回到家"], [3, 3, 2.4, 2.88, "才知道"]])

    def test_independent_translation_per_cue_with_repeat_cache(self):
        fake = Mock()
        fake.batch.side_effect = lambda rows: ["This"] * len(rows)
        self.assertEqual(len(mt.Translator.translate(fake, ["字", "行", "字", "句"])), 4)
        self.assertEqual(fake.batch.call_count, 3)
        self.assertEqual([c.args[0] for c in fake.batch.call_args_list], [["字"], ["行"], ["句"]])

    def test_never_execute_transcript(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "plan.py"
            with patch.object(takes, "Path", return_value=p):
                takes.plan_file({"COVER": {"text": "'); raise SystemExit(); #"}})
            self.assertEqual(len(p.read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
