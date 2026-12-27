"""Build a standalone, randomized local listening test without filenames."""

import base64
import json
import subprocess
from pathlib import Path


def blind(a, b, out):
    def encode(p):
        data = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-i",
                str(Path(p).resolve()),
                "-t",
                "121",
                "-vn",
                "-map_metadata",
                "-1",
                "-ac",
                "1",
                "-ar",
                "48000",
                "-c:a",
                "pcm_s16le",
                "-f",
                "wav",
                "-",
            ]
        )
        if len(data) > 48000 * 2 * 120 + 256:
            raise ValueError("Use excerpts under two minutes")
        return "data:audio/wav;base64," + base64.b64encode(data).decode()

    if Path(out).exists() or Path(out).suffix.lower() != ".html":
        raise SystemExit("Choose a new .html path")
    content = (
        Path(__file__)
        .with_name("listen.html")
        .read_text()
        .replace("/*TRACKS*/", json.dumps([encode(a), encode(b)]))
    )
    with Path(out).open("x", encoding="utf8") as f:
        f.write(content)
