"""听：抽声音、降噪、听写、找空档。"""

import json
from pathlib import Path

import numpy as np
import onnxruntime
import soundfile as sf
from common import MODELS, WORK, clock, run

VAD = MODELS / "silero_vad.onnx"
PARAFORMER = MODELS / "sherpa-onnx-paraformer-zh-2023-09-14"
SENSEVOICE = MODELS / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
FILLERS = set("呃嗯啊哎哦唉")  # 口气词。光有口气词、没说字的地方，算空档


def _pad_for_delay(raw, dest):
    """Feed the denoiser its 30 ms lookahead without shifting or shortening the take."""
    with sf.SoundFile(raw) as src:
        if src.samplerate != 48000 or src.channels != 1 or src.subtype != "PCM_16":
            raise SystemExit("Expected mono 48 kHz PCM16 input for noise reduction")
        with sf.SoundFile(dest, "w", samplerate=48000, channels=1, subtype="PCM_16") as padded:
            for block in src.blocks(blocksize=48000, dtype="int16"):
                padded.write(block)
            padded.write(np.zeros(1440, dtype="int16"))
        return src.frames


def extract(source):
    """抽出人声并降噪。work/voice0.wav 给后面拼人声用，work/voice0_16k.wav 给听写用。"""
    WORK.mkdir(exist_ok=True)
    raw, clean = WORK / "raw.wav", WORK / "denoised"
    # 有的手机录出来，声音和画面不是同时开始的。从第 0 秒起补齐，不然口型会差出去
    # AAC decoders and downmixes can exceed nominal full scale. Measure before
    # conversion to integer PCM and leave already-safe recordings untouched.
    import tempfile

    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        probe = Path(tmp) / "input.wav"
        ins = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(source), "-map", "0:a:0"]
        chain = "aresample=async=1:first_pts=0:osf=flt:ochl=mono:rematrix_maxval=1.0:osr=48000"
        run([*ins, "-af", chain, "-c:a", "pcm_f32le", str(probe)])
        peak = max(
            (float(np.max(np.abs(x))) for x in sf.blocks(probe, blocksize=48000, dtype="float32")), default=0
        )
        if not np.isfinite(peak) or peak < 1e-7:
            raise SystemExit("No usable audio in first track")
        gain = min(1.0, 0.97 / peak)
        if gain < 1.0:
            run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(probe),
                    "-af",
                    f"volume={gain:.10f}",
                    "-c:a",
                    "pcm_s16le",
                    str(raw),
                ]
            )
        else:
            run([*ins, "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "48000", str(raw)])
        (WORK / "headroom.json").write_text(json.dumps({"decoded_peak": peak, "gain": gain}))
        # -D removes 1440 samples of processing delay. Flush those samples at the end.
        padded = Path(tmp) / "padded.wav"
        expected = _pad_for_delay(raw, padded)
        run([str(MODELS / "deep-filter"), "-D", "-o", str(clean), str(padded)])
        out = clean / "padded.wav"
        if sf.info(out).frames != expected or sf.info(out).samplerate != 48000:
            raise SystemExit("Denoiser changed the source length. Check model version and audio.")
        out.replace(WORK / "voice0.wav")
    to_16k(WORK / "voice0.wav", WORK / "voice0_16k.wav")


def to_16k(source, target):
    run(["ffmpeg", "-y", "-v", "error", "-i", str(source), "-ac", "1", "-ar", "16000", str(target)])


def recognizer_for(engine="paraformer"):
    """Load one recognizer per job, also reusable across independent takes."""
    import sherpa_onnx

    folder = SENSEVOICE if engine == "sensevoice" else PARAFORMER
    if not folder.exists():
        hint = " --sensevoice" if engine == "sensevoice" else ""
        raise SystemExit(f"没找到听写模型 {folder.name}。先跑 setup.sh{hint}。")
    shared = {"tokens": str(folder / "tokens.txt"), "num_threads": 2}
    model = str(folder / "model.int8.onnx")
    if engine == "sensevoice":
        recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(model=model, use_itn=True, **shared)
    else:
        recognizer = sherpa_onnx.OfflineRecognizer.from_paraformer(paraformer=model, **shared)

    return recognizer


def transcribe(wav, words_path, engine="paraformer"):
    """听写。words_path 存 [[秒, 字], ...]；返回一句一句的 (起, 止, 文字)。"""
    recognizer = recognizer_for(engine)
    sound, sr = sf.read(wav, dtype="float32")
    if sr != 16000 or sound.ndim != 1:
        raise SystemExit("Expected mono 16 kHz speech.")
    words, lines = decode_speech(sound, recognizer)
    with open(words_path, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    return lines


def decode_speech(sound, recognizer):
    """Keep VAD context inside the current recording at a file boundary."""
    import sherpa_onnx

    config = sherpa_onnx.VadModelConfig()
    config.sample_rate = 16000
    config.silero_vad.model = str(VAD)
    config.silero_vad.threshold = 0.35
    config.silero_vad.min_silence_duration = 0.35
    config.silero_vad.min_speech_duration = 0.1
    config.silero_vad.max_speech_duration = 18
    vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=len(sound) / 16000 + 60)
    for i in range(0, len(sound), 512):
        block = sound[i : i + 512]
        if len(block) < 512:
            block = np.pad(block, (0, 512 - len(block)))
        vad.accept_waveform(block)
    vad.flush()

    words, lines = [], []
    while not vad.empty():
        piece = vad.front
        start, end = max(0, piece.start - 1600), piece.start + len(piece.samples) + 1600  # 前后各多带 0.1 秒
        vad.pop()
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, sound[start:end])
        recognizer.decode_stream(stream)
        result = stream.result
        words += [[round(start / 16000 + t, 3), token] for t, token in zip(result.timestamps, result.tokens)]
        lines.append((start / 16000, end / 16000, result.text))
    return words, lines


def _speaking(sound):
    """每 10 毫秒一格，这一格是不是在说话。错开三遍取平均，边界能准到 10 毫秒。"""
    onnxruntime.disable_telemetry_events()
    session = onnxruntime.InferenceSession(str(VAD), providers=["CPUExecutionProvider"])
    n = len(sound) // 160
    passes = []
    for shift in (0, 170, 341):
        h = c = np.zeros((2, 1, 64), np.float32)
        padded = np.concatenate([np.zeros(shift, np.float32), sound, np.zeros(1024, np.float32)])
        scores = []
        for i in range(0, len(padded) - 512, 512):
            out, h, c = session.run(None, {"x": padded[None, i : i + 512], "h": h, "c": c})
            scores.append(out[0, 0])
        at = (np.arange(len(scores)) * 512 + 256 - shift) / 16000
        passes.append(np.interp((np.arange(n) + 0.5) * 0.01, at, scores))
    return np.mean(passes, 0) > 0.45


def find_gaps(wav, words, over=1.0, burst=0.5):
    """找空档：按「有没有在说字」判断，不按「有没有声音」。

    吸鼻子、清嗓子、咂嘴这类短响，夹在两段安静中间、又没听出字来的，不当成又开口了，
    前后连起来量总长。返回 [(起, 止, 中间夹着多少秒杂声), ...]。
    """
    sound, _ = sf.read(wav, dtype="float32")
    talking = _speaking(sound)
    runs, i = [], 0
    while i < len(talking):
        j = i
        while j < len(talking) and talking[j] == talking[i]:
            j += 1
        runs.append((bool(talking[i]), i / 100, j / 100))
        i = j

    gaps, current = [], None
    for k, (is_talk, start, end) in enumerate(runs):
        if not is_talk:
            if end - start >= 0.12:
                current = [start, end, 0.0] if current is None else [current[0], end, current[2]]
            continue
        spoken = any(start - 0.15 <= t < end + 0.05 and ch not in FILLERS for t, ch in words)
        if current and end - start < burst and not spoken and k + 1 < len(runs):
            current[2] += end - start
            continue
        if current:
            gaps.append(current)
            current = None
    if current:
        gaps.append(current)
    return [tuple(g) for g in gaps if g[1] - g[0] >= over]


def describe_gap(start, end, noise):
    text = f"{clock(start)} 到 {clock(end)}  没说话 {end - start:.2f} 秒"
    return text + (f"，中间夹着 {noise:.2f} 秒杂声" if noise else "")
