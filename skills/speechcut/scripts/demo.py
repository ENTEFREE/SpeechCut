"""Rebuild a controlled listening comparison from a public-domain spoken excerpt."""

import json
import shutil
import subprocess as sp
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
import soundfile as sf

SOURCE = "https://archive.org/download/call_to_arms_jl_librivox/calltoarms_09_lu.mp3"
CHECKSUM = "e797289ab9aa1872382e3322c2ba16a3030c4f918ac659ebe0089cf93e4176e1"
SCRIPT = Path(__file__).with_name("studio.py")
KEEP = [(0.32, 6.98)]
HOLD = [(1.86, 2.38), (4.17, 4.48), (5.33, 5.66)]
BOOST = [(0.51, 1.83, 0.17), (2.41, 4.10, 0.20), (4.71, 5.28, 0.14), (5.8, 6.68, 0.18)]
TEXT = "这正如地上的路其实地上本没有路走的人多了也便成了路"


def run(directory, *args):
    sp.run([sys.executable, "-B", "-I", str(SCRIPT), *args], cwd=directory, check=True)


def demo(folder, mp3):
    root = Path(folder).resolve()
    if root.exists():
        sys.exit("Use a new directory for the comparison.")
    root.mkdir(parents=True)
    if mp3 == "--download":
        path = root / "reading.mp3"
        sp.run(
            [
                "curl",
                "-fLsS",
                "--retry",
                "2",
                "--max-time",
                "180",
                "--max-filesize",
                "21000000",
                "-o",
                str(path),
                SOURCE,
            ],
            check=True,
        )
    else:
        path = Path(mp3).resolve()
    if not path.is_file() or sha256(path.read_bytes()).hexdigest() != CHECKSUM:
        sys.exit("Use the original Jing Li chapter 09 MP3 from " + SOURCE)
    sp.run(
        [
            "ffmpeg",
            "-nostdin",
            "-n",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x480:r=30:d=7.52",
            "-ss",
            "1203.27",
            "-t",
            "7.52",
            "-i",
            str(path),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map_metadata",
            "-1",
            "-ar",
            "48000",
            "-ac",
            "1",
            "-c:v",
            "libx264",
            "-c:a",
            "alac",
            "test.mov",
        ],
        check=True,
        cwd=root,
    )
    run(root, "start", "source", "test.mov")
    results = {}
    for name, pace in (("bypass", 0), ("default", 1), ("edited", 1.2)):
        project = root / name
        work = project / "work"
        work.mkdir(parents=True)
        for asset in ("source.mov", "plan.py", "score.py", "work/voice0.wav", "work/words.json"):
            shutil.copy2(root / "source" / asset, project / asset)
        with (project / "plan.py").open("a", encoding="utf-8") as f:
            print(f"\nKEEP={KEEP!r}\nPACE={pace!r}", file=f)
            if name == "edited":
                print(f"PROTECT={HOLD!r}\nBOOST={BOOST!r}", file=f)
        run(project, "cut")
        transcript = "".join(ch for _, ch in json.loads((work / "words_cut.json").read_text()))
        voice = work / "voice.wav"
        probe = sp.run(
            ["ffmpeg", "-hide_banner", "-i", str(voice), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True,
            text=True,
            check=True,
        )
        info = sf.info(voice)
        summary = probe.stderr.rsplit("Summary:", 1)[-1]
        results[name] = {
            "seconds": info.frames / info.samplerate,
            "text": transcript,
            "matches_text": transcript == TEXT,
            "LUFS": float(summary.split("I:")[1].split()[0]),
        }

    points = np.load(root / "edited/work/pace.npy", allow_pickle=False) / 48000
    mapped = np.interp(np.asarray(HOLD) - KEEP[0][0], np.arange(len(points)) / 30, points)
    delta = np.abs(np.diff(mapped) - np.diff(HOLD))
    results["protected_error_ms"] = float(delta.max() * 1000)
    (root / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    run(root, "blind", "bypass/work/voice.wav", "edited/work/voice.wav", "listen.html")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"Open {root / 'listen.html'} in a browser. Audio by Jing Li, LibriVox. Choices stay local.")
    if results["protected_error_ms"] > 0.05 or not all(
        results[k]["matches_text"] for k in ("bypass", "default", "edited")
    ):
        sys.exit("Review timing and transcript differences in results.json")
    if not results["edited"]["seconds"] < results["default"]["seconds"] <= results["bypass"]["seconds"]:
        sys.exit("Unexpected duration order in this fixture")
    if abs(results["edited"]["LUFS"] - results["bypass"]["LUFS"]) > 0.3:
        sys.exit("Check loudness before listening")
