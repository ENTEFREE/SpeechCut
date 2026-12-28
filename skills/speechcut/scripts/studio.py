"""SpeechCut · orchestrate fresh project creation, bilingual output and review."""

import itertools
import json
import os
import statistics
import subprocess as sp
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine/scripts"


def run(*args):
    status = sp.run([sys.executable, "-B", str(ENGINE / "koubou.py"), *args], check=False).returncode
    if status:
        raise SystemExit(status)


def read(name):
    return json.loads(Path("work", name + ".json").read_text())


def face(source):
    cap = cv2.VideoCapture(str(source))
    model = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = []
    for f in [0.08, 0.26, 0.45, 0.67, 0.83]:
        cap.set(1, int(cap.get(7) * f))
        ok, img = cap.read()
        if not ok:
            continue
        k = min(1, 720 / max(img.shape[:2]))
        small = cv2.resize(img, None, fx=k, fy=k)
        boxes = model.detectMultiScale(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), 1.1, 5, minSize=(34, 34))
        if len(boxes):
            x, y, w, h = max(boxes, key=lambda box: box[2])
            faces.append([(x + w / 2) / k, (y + h / 2) / k, w / k])
    cap.release()
    if len(faces) >= 2:
        return tuple(map(int, np.median(faces, axis=0)))


def start(folder, source, *reference):
    if len(reference) > 1:
        sys.exit("start FOLDER VIDEO [REFERENCE]")
    ref = Path(reference[0]).resolve() if reference else None
    if ref and not ref.is_file():
        sys.exit("Reference does not exist. Pass a local media file or omit it.")
    run("new", folder, source)

    os.chdir(folder)
    run("listen")
    sys.path.insert(0, str(ENGINE))
    from common import WORK, plan
    from listen import find_gaps, transcribe

    words = read("words")
    if not words:
        sys.exit("No speech detected")
    keep = []
    cursor = 0
    for a, b, _ in find_gaps(WORK / "voice0_16k.wav", words, over=1.5):
        if a > 0.1 and b < plan.KEEP[-1][1] - 0.1:
            keep.append((cursor, round(a + 0.23, 3)))
            cursor = round(b - 0.23, 3)
    keep.append((cursor, plan.KEEP[-1][1]))
    text = "".join(w for t, w in words)
    repeat = [
        (words[i][0], words[j][0], "".join(w for t, w in words[i:j]))
        for i in range(len(words))
        for j in range(i + 3, min(i + 15, (len(words) + i) // 2 + 1))
        if [w for t, w in words[i:j]] == [w for t, w in words[j : 2 * j - i]]
    ]
    box = face(plan.SOURCE)
    advice = {"face": box, "review_keep": keep, "possible_retakes": repeat, "transcript": text}
    chosen = 1.0
    if ref:
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-n",
                "-i",
                str(ref),
                "-map",
                "0:a:0",
                "-map_metadata",
                "-1",
                "-ac",
                "1",
                "-ar",
                "16000",
                "work/ref.wav",
            ],
            check=True,
        )
        transcribe(WORK / "ref.wav", WORK / "ref.json")

        def typical(rows):
            intervals = [b[0] - a[0] for a, b in itertools.pairwise(rows) if 0.065 <= b[0] - a[0] <= 0.48]
            return statistics.median(intervals) if len(intervals) >= 10 else None

        current, target = typical(words), typical(read("ref"))
        if current is None or target is None:
            advice["calibration_warning"] = "Too few syllables to calibrate. PACE stays at 1.0."
            print(advice["calibration_warning"], file=sys.stderr)
        else:
            chosen = round(float(np.clip((current / target - 1) * 6, 0, 1.35)), 2)
        advice.update(source_median=current, reference_median=target, pace=chosen)
    p = Path("plan.py")
    config = p.read_text().replace("PACE = 1.0", f"PACE = {chosen}")
    if box:
        config = config.replace("FACE = None", f"FACE = {box}")
    p.write_text(config)
    Path("review.json").write_text(json.dumps(advice, indent=2, ensure_ascii=False))
    print("Review review.json before applying cuts. Check FACE, KEEP, BOOST, PROTECT and COVER in plan.py.")


def finish(*formats):
    formats = formats or ("V",)
    if len(set(formats)) != len(formats) or not set(formats) <= {"V", "H"}:
        sys.exit("finish V [H]")
    if not Path("second.txt").is_file():
        sys.exit("Bilingual delivery needs second.txt. For mono use individual commands.")
    for fmt in formats:
        if Path(f"{fmt}.mp4").exists():
            sys.exit("Choose a new revision folder before replacing an export")
    run("align")
    translation = read("second")
    if not translation:
        sys.exit("Empty translation")
    for a, b, _ in read("subs"):
        if not any(c <= a and d >= b for c, d, _ in translation):
            sys.exit(f"Missing translation at {a:.2f}s")
    for fmt in formats:
        run("cover", fmt)
    run("sound")
    for fmt in formats:
        run("render", fmt, fmt + ".mp4")
        run("check", fmt, fmt + ".mp4")
        audit(fmt)


def audit(fmt, video=None):
    if fmt not in ("V", "H"):
        sys.exit("audit V or audit H")
    if video is None:
        video = fmt + ".mp4"
        if not Path(video).is_file() and Path("Exports", video).is_file():
            video = str(Path("Exports", video))
    info = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", video]))
    streams = info["streams"]
    if sorted(s["codec_type"] for s in streams) != ["audio", "video"]:
        sys.exit("Expected exactly one video and one audio stream")
    v = next(s for s in streams if s["codec_type"] == "video")
    expected = (1080, 1920) if fmt == "V" else (1920, 1080)
    if (v["width"], v["height"]) != expected or v["avg_frame_rate"] != "30/1":
        sys.exit(f"Expected {expected} at 30 fps")
    if any(v.get(key) != "bt709" for key in ("color_space", "color_primaries", "color_transfer")):
        sys.exit("Expected a fully tagged Rec.709 video")
    if v.get("pix_fmt") != "yuv420p" or v.get("codec_name") != "h264":
        sys.exit("Expected H.264 with 8-bit 4:2:0 video")
    a = next(s for s in streams if s["codec_type"] == "audio")
    if a.get("codec_name") != "aac" or int(a["sample_rate"]) != 48000:
        sys.exit("Expected 48 kHz AAC audio")
    durations = {s["codec_type"]: float(s["duration"]) for s in streams}
    delta = abs(durations["audio"] - durations["video"])
    if delta > 1 / 30:
        sys.exit(f"A/V duration difference {delta:.3f}s")
    if not read("subs"):
        sys.exit("No caption rows")
    for name in ("subs", "second"):
        last = 0
        for a, b, text in read(name):
            if not (last <= a < b <= durations["video"] and text.strip()):
                sys.exit(f"Check {text}")
            last = b
    cap = cv2.VideoCapture(video)
    frames = []
    for a, b, _ in read("subs"):
        cap.set(cv2.CAP_PROP_POS_MSEC, (a + b) * 500)
        ok, img = cap.read()
        if not ok:
            sys.exit("Preview decode failed")
        w, h = (270, 480) if fmt == "V" else (480, 270)
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        if fmt == "V":
            for ratio in [874 / 402, 20 / 9]:
                crop = int((w - h / ratio) / 2)
                cv2.rectangle(img, (crop, 0), (w - crop - 1, h - 1), (255, 190, 60), 1)
            cv2.rectangle(img, (41, 48), (229, 408), (150, 240, 50), 1)
        frames.append(img)
        if len(frames) == 4:
            yield_sheet(frames, fmt, a)
            frames = []
    if frames:
        yield_sheet(frames, fmt, a)
    cap.release()
    print(f"{video}: A/V duration delta {delta * 1000:.1f} ms. Review work/{fmt}-*.jpg")


def yield_sheet(frames, fmt, a):
    if not cv2.imwrite(f"work/{fmt}-{a:08.2f}.jpg", np.hstack(frames)):
        raise OSError("preview failed")


def main():
    cmd, *args = sys.argv[1:] or ["help"]
    if cmd in {"help", "-h", "--help"}:
        cmd = "help"
    if cmd == "blind" and len(args) != 3:
        sys.exit("blind BASE.wav TUNED.wav NEW.html")
    if cmd == "start" and len(args) not in (2, 3):
        sys.exit("start FOLDER VIDEO [REFERENCE]")
    if cmd == "audit" and len(args) != 1:
        sys.exit("audit V or audit H")
    if cmd in ("auto", "deliver"):
        sys.path.insert(0, str(Path(__file__).parent))
        from takes import auto, deliver

        if cmd == "auto":
            auto(args, run, audit)
        elif args:
            sys.exit("Run deliver from the project directory.")
        else:
            deliver(run, audit)
    elif cmd == "demo":
        if len(args) != 2:
            sys.exit("demo NEW_FOLDER (--download | ORIGINAL_CHAPTER_09.mp3)")
        sys.path.insert(0, str(Path(__file__).parent))
        from demo import demo

        demo(*args)
    elif cmd == "blind":
        sys.path.insert(0, str(Path(__file__).parent))
        from blind import blind

        blind(*args)
    elif cmd == "start":
        start(*args)
    elif cmd == "finish":
        finish(*args)
    elif cmd == "audit":
        audit(*args)
    elif cmd == "help":
        print("auto NEW_PROJECT (FOLDER | TAKE1 TAKE2 ...) → Exports/V.mp4, cover, Chinese + English SRT. "
              "auto --help for options. To review first: auto --prepare, then deliver in the project.")
        print(
            "start FOLDER VIDEO [REFERENCE] → review → cut → write lines.txt + second.txt → finish V H. blind BASE.wav TUNED.wav NEW.html. demo NEW_FOLDER (--download | ORIGINAL_CHAPTER_09.mp3). Other commands: new listen frames grid align still sound cover render check audit"
        )
    else:
        run(cmd, *args)


if __name__ == "__main__":
    main()
