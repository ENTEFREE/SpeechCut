"""SpeechCut multi-take job. Only Exports/ is intended for delivery."""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import soundfile as sf
from take_edit import (
    captions,
    check_wording,
    contextual_reading,
    digital_padding,
    edit,
    headline,
    quiet_spans,
    restore_silence,
    supported_words,
    take_data,
    text_of,
)
from take_media import FPS, assemble, inputs

ENGINE = Path(__file__).resolve().parents[1] / "engine" / "scripts"
WORK = Path("work")
REPORT = Path("review.json")
OUT = Path("Exports")


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


def plan_file(values):
    # Values are literals only. Do not interpolate transcripts into Python source.
    Path("plan.py").write_text("".join(f"{k} = {v!r}\n" for k, v in values.items()), encoding="utf-8")


def analyze(clips):
    sys.path.insert(0, str(ENGINE))
    from listen import decode_speech, extract, recognizer_for, to_16k

    extract("source.mov")
    silences = restore_silence(WORK / "raw.wav", WORK / "voice0.wav")
    if silences:
        to_16k(WORK / "voice0.wav", WORK / "voice0_16k.wav")
        print(f"Protected {silences} digital silence intervals after noise reduction.", flush=True)
    recognizer = recognizer_for()
    tracks, all_words = [], []
    with sf.SoundFile(WORK / "voice0_16k.wav") as sound, sf.SoundFile(WORK / "raw.wav") as raw:
        for c in clips:
            start = c["frame0"] / FPS
            a, b = (round(t * sound.samplerate / FPS) for t in (c["frame0"], c["frame0"] + c["frames"]))
            sound.seek(a)
            pcm = sound.read(b - a, dtype="float32")
            words, _ = decode_speech(pcm, recognizer)
            # Paraformer may repeat an anchor in overlapping VAD windows.
            words.sort(key=lambda row: row[0])
            words, c["unsupported_asr"] = supported_words(words, pcm)
            if not any(any(char.isalnum() for char in tok) for _, tok in words):
                raise SystemExit(f"{c['name']}: no recognizable speech. No clip was silently skipped.")
            tracks.append(take_data(c, words, quiet_spans(pcm)))
            first = c["frame0"] * 1600
            size = c["frames"] * 1600
            span = min(48000, size)
            raw.seek(first)
            head = digital_padding(raw.read(span, dtype="float32"))[0]
            raw.seek(first + size - span)
            tail = digital_padding(raw.read(span, dtype="float32"))[1]
            tracks[-1]["padding"] = (head, tail)
            all_words.extend([[round(start + t, 6), w] for t, w in words])
    save(WORK / "words.json", all_words)
    save(WORK / "stamps.json", {})
    return tracks


def translation_units(cues):
    """Let a tiny orphaned phrase share a cue, without crossing long gaps."""
    units = []
    for i, (a, b, text) in enumerate(cues, 1):
        if units:
            u = units[-1]
            if (
                a - u[3] < 0.23
                and b - u[2] <= 4.2
                and (b - a < 1.08 or u[3] - u[2] < 1.08)
                and i - u[0] < 3
                and len(u[-1]) + len(text) <= 16
            ):
                u[1] = i
                u[3] = b
                u[-1] += text
                continue
        units.append([i, i, a, b, text])
    return units


def automatic_english(translator):
    units = translation_units(load(WORK / "subs.json"))
    rows = translator.translate([u[-1] for u in units])
    translated = []
    for (first, last, _, _, _), row in zip(units, rows, strict=True):
        label = str(first) if first == last else f"{first}-{last}"
        translated.append(f"{label} {row}")
    Path("second.txt").write_text("\n".join(translated) + "\n", encoding="utf-8")


def planned_timeline(segments):
    path = WORK / "pace.npy"
    if path.is_file():
        from pace import maps

        forward, _ = maps(path)
    else:
        forward = float
    timeline, cursor = [], 0.0
    for part in segments:
        a, b = part["source"]
        end = cursor + b - a
        timeline.append(
            {
                "clip": part["clip"],
                "source": [a, b],
                "output": [round(forward(t), 6) for t in (cursor, end)],
                "speech": text_of(part["words"]),
            }
        )
        cursor = end
    return timeline


def parser():
    p = argparse.ArgumentParser(
        prog="speechcut auto", description="One Mandarin speaker, one story, one 9:16 cut."
    )
    p.add_argument("project", help="new private project directory")
    p.add_argument(
        "media", nargs="+", help="one folder in natural filename order, or files in edit order"
    )
    p.add_argument(
        "--pace", type=float, default=1.0, help="speech smoothing strength, 0 to 1.5, default 1"
    )
    p.add_argument("--keep-repeats", action="store_true", help="keep duplicates and spoken restarts")
    p.add_argument(
        "--keep-pauses", action="store_true", help="preserve long pauses inside each recording"
    )
    p.add_argument("--title", help="three cover rows separated by |")
    p.add_argument(
        "--prepare",
        action="store_true",
        help="stop before translation and rendering for editorial review",
    )
    p.add_argument("--zh-only", action="store_true", help="export only Chinese captions")
    return p


def auto(argv, run, audit):
    args = parser().parse_intermixed_args(argv)
    if not 0 <= args.pace <= 1.5:
        raise SystemExit("Use --pace 0 through 1.5.")
    root = Path(args.project).expanduser().absolute()
    if root.exists() or root.is_symlink():
        raise SystemExit("Use a new project directory. Existing projects will not be overwritten.")
    paths = inputs(args.media)
    if args.title is not None:
        headline([], args.title)
    mt = None
    if not args.zh_only and not args.prepare:
        from translate_local import Translator

        mt = Translator()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.chdir(root)
    clips, skipped = assemble(paths, root, args.keep_repeats)
    total = sum(c["frames"] for c in clips) / FPS
    settings = {
        "SOURCE": "source.mov",
        "SIZE": (1080, 1920),
        "FACE": (540, 740, 440),
        "KEEP": [(0.0, total)],
        "PACE": args.pace,
        "VIDEO_DENOISE": "",
        "CAPTION_SHIFT": 56,
    }
    (root / "mat").mkdir()
    plan_file(settings)
    shutil.copyfile(ENGINE.parent / "templates/score.py", "score.py")
    takes = analyze(clips)
    segments = edit(takes, args.keep_repeats, args.keep_pauses)
    lines, starts = captions(segments)
    settings.update(
        KEEP=[tuple(s["source"]) for s in segments],
        CAPTION_STARTS=starts,
        COVER=headline(lines, args.title),
    )
    plan_file(settings)
    Path("lines.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for t in takes:
        t["clip"].update(
            kept_local_seconds=t["keep"],
            heard=text_of(t["words"]),
            removals=t["decisions"],
            warnings=t["warnings"],
        )
    report = {
        "kind": "speechcut-auto-v1",
        "input_count": len(paths),
        "clips": clips,
        "skipped_identical": skipped,
        "zh_only": args.zh_only,
        "stage": "planned",
        "total_source_seconds": total,
        "settings": {
            "pace": args.pace,
            "keep_repeats": args.keep_repeats,
            "keep_pauses": args.keep_pauses,
        },
    }
    save(REPORT, report)
    run("cut")
    report.update(
        stage="prepared",
        timeline=planned_timeline(segments),
        transcript_check=check_wording(segments, load(WORK / "words_cut.json")),
    )
    lines, report["context_edits"] = contextual_reading(lines, report["transcript_check"])
    if report["context_edits"]:
        Path("lines.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        settings["COVER"] = headline(lines, args.title)
        plan_file(settings)
    save(REPORT, report)
    if report["transcript_check"]["differences"]:
        print("Compare the two recognition passes in review.json before posting.", file=sys.stderr)
    if args.prepare:
        print(
            "Review review.json, lines.txt and plan.py. Supply second.txt for edited English. "
            "Then run deliver inside the project."
        )
        return
    deliver(run, audit, mt)


def check_captions(bilingual):
    zh, en = load(WORK / "subs.json"), load(WORK / "second.json")
    if not zh or not Path("中文.srt").is_file():
        raise SystemExit("No Mandarin captions. Check lines.txt.")
    if bilingual:
        if not en or any(not any(x <= a and y >= b for x, y, _ in en) for a, b, _ in zh):
            raise SystemExit("Check second.txt: every Mandarin line needs an English translation.")
        if not Path("English.srt").is_file():
            raise SystemExit("Expected English.srt.")
    elif en:
        raise SystemExit("Chinese-only job contains second.txt. Move that file outside this job.")


def deliver(run, audit, translator=None):
    """Re-use the same exact pipeline for reviewed captions and one-command jobs."""
    if not REPORT.is_file() or (report := load(REPORT)).get("kind") != "speechcut-auto-v1":
        raise SystemExit("Enter a trusted project created with auto --prepare.")
    if OUT.exists() or OUT.is_symlink() or Path("V.mp4").exists() or report["stage"] == "delivered":
        raise SystemExit("Existing export protected. Use a fresh project.")
    if report["stage"] != "prepared":
        raise SystemExit("Incomplete project. Finish preparation before delivery.")
    bilingual = not report["zh_only"]
    if bilingual and not Path("second.txt").exists():
        if translator is None:
            from translate_local import Translator

            translator = Translator()
        print("Timing Mandarin first. Local English translation follows.", flush=True)
        run("align")
        automatic_english(translator)
        report["translation"] = "Qwen3-4B-Instruct-2507 (local)"
    else:
        report["translation"] = "supplied" if bilingual else None
    run("align")
    check_captions(bilingual)
    run("cover", "V")
    run("sound")
    names = ["V.mp4", "cover_vertical.png", "中文.srt"] + (["English.srt"] if bilingual else [])
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        target = Path(tmp) / "V.mp4"
        run("render", "V", str(target))
        run("check", "V", str(target))
        audit("V", str(target))
        for name in names[1:]:
            shutil.copyfile(name, Path(tmp) / name)
        if OUT.exists() or OUT.is_symlink():
            raise SystemExit("Unexpected Exports directory. Output protected.")
        Path(tmp).rename(OUT)
    report.update(
        stage="delivered",
        exports=names,
        warnings=[
            {"row": i, "reason": "Fast English cue"}
            for i, (a, b, text) in enumerate(load(WORK / "second.json"), 1)
            if len(text) / (b - a) > 21
        ],
    )
    save(REPORT, report)
    print(
        f"Created one vertical video from {report['input_count']} inputs. Open Exports/V.mp4. "
        "Check the joins, framing and wording. Nothing was posted."
    )
