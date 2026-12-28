"""Build a frame-exact, upright SDR source from independent local recordings."""

import hashlib
import json
import math
import re
import subprocess as sp
import tempfile
import unicodedata
from pathlib import Path

import cv2
import numpy as np

FPS = 30
RATE = 48000
SAMPLES = RATE // FPS
FORMATS = {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".m2ts", ".3gp", ".mpg", ".mpeg"}
FF = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-n"]
LOCAL = ["-protocol_whitelist", "file,pipe"]


def order_key(p):
    """Natural filename order, including Chinese names and zero-padded numbers."""
    plain = unicodedata.normalize("NFC", p.name).casefold()
    return tuple((1, int(x)) if x.isdecimal() else (0, x) for x in re.split(r"(\d+)", plain)), p.name


def inputs(names):
    media = []
    for name in names:
        path = Path(name).expanduser()
        if path.is_dir():
            if len(names) != 1:
                raise SystemExit("Give one folder or an ordered list of files.")
            media = sorted(
                (
                    p
                    for p in path.iterdir()
                    if not p.name.startswith(".")
                    and p.suffix.lower() in FORMATS
                    and p.is_file()
                    and not p.is_symlink()
                ),
                key=order_key,
            )
        elif not path.is_file() or path.suffix.lower() not in FORMATS:
            raise SystemExit(f"Missing or unsupported video: {path.name}")
        else:
            media.append(path)
    if not media:
        raise SystemExit("No video files. Pass files or a folder containing local video files.")
    return [p.absolute() for p in media]


def command(args, name):
    r = sp.run(args, capture_output=True, check=False)
    if r.returncode:
        raise SystemExit(f"Cannot process {name}: {r.stderr.decode(errors='replace').strip()[-650:]}")
    return r.stdout


def probe(p):
    return json.loads(
        command(
            ["ffprobe", "-v", "error", *LOCAL, "-show_streams", "-show_format", "-of", "json", str(p)],
            p.name,
        )
    )


def details(p):
    info = probe(p)
    v = next(
        (
            s
            for s in info["streams"]
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v or not a:
        raise SystemExit(f"{p.name}: expected both picture and speech audio.")
    start = float(info["format"].get("start_time", 0))

    def end(s):
        if "duration" in s:
            return float(s["duration"]) + float(s.get("start_time", start)) - start
        return float(info["format"].get("duration", 0))

    total = min(end(v), end(a))
    if not math.isfinite(total) or total < 0.2:
        raise SystemExit(f"{p.name}: need a finite recording of at least 0.2 seconds.")
    rotate = next((int(x["rotation"]) for x in v.get("side_data_list", []) if "rotation" in x), 0)
    if rotate % 90:
        raise SystemExit(f"{p.name}: unsupported rotation. Supply an upright clip.")
    sar = v.get("sample_aspect_ratio", "1:1")
    w, h = int(v["width"]), int(v["height"])
    if sar not in ("N/A", "0:1", "1:1"):
        num, den = map(int, sar.split(":"))
        w = 2 * round(w * num / den / 2)
    if rotate % 180:
        w, h = h, w
    if min(w, h) < 16:
        raise SystemExit(f"{p.name}: video dimensions too small.")
    with p.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        "name": p.name,
        "sha256": sha,
        "size": [w, h],
        "rotation": rotate,
        "hdr": v.get("color_transfer")
        if v.get("color_transfer") in ("smpte2084", "arib-std-b67")
        else None,
        "fps": v.get("avg_frame_rate"),
        "sample_rate": int(a["sample_rate"]),
        "frames": round(total * FPS),
        "video_stream": v["index"],
    }


def level(path):
    """Apply one bounded gain to each take, preserving dynamics and peak headroom."""
    r = sp.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-nostats",
            "-xerror",
            *LOCAL,
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-af",
            "aformat=channel_layouts=mono,ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        check=False,
    )
    log = r.stderr.decode(errors="replace").rsplit("Summary:", 1)[-1]
    if r.returncode or "Peak:" not in log:
        raise SystemExit(f"{path.name}: cannot measure speech audio.")
    peak = float(log.split("Peak:")[-1].split()[0])
    loud = float(log.split("I:")[-1].split()[0])
    if not math.isfinite(peak) or peak < -69:
        raise SystemExit(f"{path.name}: silent audio. No clip was silently skipped.")
    target = -20 - loud if loud > -69 else -6 - peak
    return round(min(-1.7 - peak, max(-18.0, min(18.0, target))), 3)


def framing(path, item):
    """A stable crop for each speaker. Reject isolated false positives."""
    w, h = item["size"]
    face = None
    if abs(w / h - 9 / 16) > 0.002:
        model = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        cap = cv2.VideoCapture(str(path))
        found = []
        try:
            for frac in (0.1, 0.28, 0.5, 0.68, 0.86):
                cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * item["frames"] / FPS * frac)
                ok, im = cap.read()
                if not ok:
                    continue
                scale = min(1, 720 / max(im.shape[:2]))
                small = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                boxes = model.detectMultiScale(
                    cv2.cvtColor(small, cv2.COLOR_BGR2GRAY),
                    scaleFactor=1.1,
                    minNeighbors=6,
                    minSize=(35, 35),
                )
                if len(boxes):
                    x, y, size, _ = max(boxes, key=lambda b: b[2])
                    found.append(
                        [
                            (x + size / 2) / small.shape[1],
                            (y + size / 2) / small.shape[0],
                            size / small.shape[1],
                        ]
                    )
        finally:
            cap.release()
        if len(found) >= 3:
            median = np.median(found, axis=0)
            if sum(np.linalg.norm(row[:2] - median[:2]) < 0.09 for row in found) >= 3:
                face = [round(float(n), 5) for n in median]
    x, y, fw = face or [0.5, 0.4, 0]
    cw, ch = 2 * int(min(w, h * 9 / 16) // 2), 2 * int(min(h, w * 16 / 9) // 2)
    left = 2 * round(np.clip((x * w - cw / 2) / 2, 0, (w - cw) // 2))
    top = 2 * round(np.clip((y * h - 0.40 * ch) / 2, 0, (h - ch) // 2))
    fit = fw * w > cw * 0.77
    item.update(
        face=face,
        crop=[int(n) for n in (cw, ch, left, top)],
        framing="fit" if fit else "face" if face else "center",
    )


def filters(item):
    w, h = item["size"]
    frames = item["frames"]
    cw, ch, left, top = item["crop"]
    vf = f"fps={FPS}:start_time=0,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={frames},setpts=N/({FPS}*TB),"
    if item["hdr"]:
        npl = 225 if item["hdr"] == "arib-std-b67" else 160
        vf += (
            f"zscale=t=linear:npl={npl},format=gbrpf32le,zscale=p=bt709,"
            f"tonemap=tonemap=mobius:param=0.30:desat=1.5:peak={1000 / npl:.4f},"
            "zscale=t=bt709:m=bt709:r=tv:d=ordered,format=yuv420p,"
        )
    vf += f"scale={w}:{h}:out_color_matrix=bt709:out_range=tv,setsar=1,"
    if item["framing"] == "fit":
        vf += (
            "split[bg][fg];[bg]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
            "gblur=sigma=16,eq=brightness=-.1,scale=1080:1920[b];[fg]scale=1080:1920:"
            "force_original_aspect_ratio=decrease:force_divisible_by=2[f];[b][f]overlay=(W-w)/2:(H-h)*0.40,"
        )
    else:
        vf += f"crop={cw}:{ch}:{left}:{top},scale=1080:1920:flags=lanczos,"
    vf += "setsar=1,format=yuv420p,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
    samples = frames * SAMPLES
    af = (
        "aresample=async=1:first_pts=0:osf=flt:ochl=mono:rematrix_maxval=1.0:osr=48000,"
        f"volume={item['gain_db']}dB,apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB"
    )
    return vf, af


def check_clock(p, frames):
    v, a = probe(p)["streams"]
    if (
        (v["width"], v["height"]) != (1080, 1920)
        or v["avg_frame_rate"] != "30/1"
        or int(v["nb_frames"]) != frames
        or int(a["sample_rate"]) != RATE
        or abs(float(a["duration"]) * RATE - frames * SAMPLES) > 1
        or any(abs(float(x.get("start_time", 0))) > 1 / RATE for x in (v, a))
    ):
        raise SystemExit(f"Normalization lost sync at {p.name}. No finished cut was produced.")


def normalize(p, item, out):
    item["gain_db"] = level(p)
    framing(p, item)
    vf, af = filters(item)
    command(
        [
            *FF,
            *LOCAL,
            "-i",
            str(p),
            "-map",
            f"0:{item['video_stream']}",
            "-map",
            "0:a:0",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-vf",
            vf,
            "-af",
            af,
            "-video_track_timescale",
            "90000",
            "-crf",
            "15",
            "-preset",
            "veryfast",
            "-c:v",
            "libx264",
            "-bf",
            "0",
            "-g",
            "60",
            "-c:a",
            "pcm_s24le",
            str(out),
        ],
        item["name"],
    )
    check_clock(out, item["frames"])


def assemble(paths, directory, keep_repeats=False):
    clips, skipped, seen = [], [], {}
    total = 0
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        root = Path(temp)
        lines = ["ffconcat version 1.0"]
        for i, p in enumerate(paths, 1):
            item = details(p)
            digest = item["sha256"]
            if not keep_repeats and digest in seen:
                skipped.append({"index": i, "name": p.name, "duplicate_of": seen[digest]})
                continue
            seen[digest] = i
            item.update(index=i, frame0=total)
            total += item["frames"]
            if total >= FPS * 3600:
                raise SystemExit("Use less than one hour of source footage per automatic edit.")
            print(f"Preparing {i}/{len(paths)}: {p.name}", flush=True)
            segment = root / f"part{i:06d}.mov"
            normalize(p, item, segment)
            clips.append(item)
            # Only generated, portable names ever enter the concat script.
            lines.append(f"file {segment.name}")
        playlist = root / "inputs.ffconcat"
        playlist.write_text("\n".join(lines) + "\n", encoding="ascii")
        out = directory / "source.mov"
        command(
            [
                *FF,
                "-f",
                "concat",
                "-safe",
                "1",
                "-i",
                str(playlist),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c",
                "copy",
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-video_track_timescale",
                "90000",
                str(out),
            ],
            "combined source",
        )
        check_clock(out, total)
    return clips, skipped
