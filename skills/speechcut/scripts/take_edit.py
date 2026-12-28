"""Conservative Mandarin editing in original take seconds. No text is executed."""

import itertools
import re
from difflib import SequenceMatcher

import numpy as np
import soundfile as sf


def text_of(words):
    text = ""
    for _, part in words:
        if text and text[-1].isascii() and not text.endswith("@@") and part[0].isascii():
            text += " "
        text += part.strip()
    text = text.replace("@@", "").strip()
    # Paraformer may spell one English acronym as several lower-case letter tokens.
    return re.sub(
        r"(?<![a-zA-Z])[a-zA-Z](?: [a-zA-Z]){1,6}(?![a-zA-Z])",
        lambda m: m.group().replace(" ", "").upper(),
        text,
    )


def supported_words(words, pcm, sr=16000):
    """Discard only dense ASR bursts with no audible support in the speech stream."""
    rejected = []
    keep = []
    i = 0
    while i < len(words):
        j = i + 1
        while j < len(words) and words[j][0] - words[j - 1][0] <= 0.071:
            j += 1
        a, b = words[i][0], words[j - 1][0]
        # A 60 ms token grid over digital zero is a known false trigger.
        # The audio itself is left intact, as are speech, breaths and short emphases.
        samples = pcm[max(0, round((a - 0.015) * sr)) : round((b + 0.085) * sr)]
        if (
            j - i >= 4
            and len(samples) > 0
            and np.max(np.abs(samples)) < 0.0007
            and np.sqrt(np.mean(samples**2)) < 0.00007
        ):
            rejected.append({"text": text_of(words[i:j]), "start": a, "end": b})
        else:
            keep.extend(words[i:j])
        i = j
    return keep, rejected


def quiet_spans(sound, sr=16000):
    """Find low energy BETWEEN words, with headroom for quiet breaths."""
    hop = sr // 100
    rows = sound[: len(sound) // hop * hop].reshape(-1, hop)
    rms = np.sqrt((rows**2).mean(axis=1))
    threshold = np.clip(np.percentile(rms, 96) * 0.035, 0.00045, 0.005)
    transitions = np.diff(np.r_[False, rms < threshold, False].astype(int))
    return [
        (int(a) / 100, int(b) / 100)
        for a, b in zip(np.where(transitions == 1)[0], np.where(transitions == -1)[0])
        if b - a >= 6
    ]


def gap_before(take, j, min_gap=0.09):
    """Return a safe interval ending before word j, never guessing inside continuous speech."""
    words = take["words"]
    prev, cur = words[j - 1][0], words[j][0]
    options = [
        (max(a, prev + 0.075), min(b, cur - 0.02))
        for a, b in take["quiet"]
        if prev + 0.075 <= b and a <= cur - 0.02 and b >= cur - 0.45
    ]
    return max((g for g in options if g[1] - g[0] >= min_gap), key=lambda g: g[1] - g[0], default=None)


def zero_spans(raw, minimum=2400):
    """Yield sample offsets of exact digital silence, including runs split across blocks."""
    offset = 0
    start = None
    for block in sf.blocks(raw, blocksize=48000, dtype="int16"):
        zero = block == 0
        transitions = np.diff(np.r_[False, zero, False].astype(np.int8))
        spans = zip(np.flatnonzero(transitions == 1), np.flatnonzero(transitions == -1), strict=True)
        if start is not None and not zero[0]:
            if offset - start >= minimum:
                yield start, offset
            start = None
        for a, b in spans:
            if start is None:
                start = offset + int(a)
            if b < len(block):
                if offset + b - start >= minimum:
                    yield start, offset + int(b)
                start = None
        offset += len(block)
    if start is not None and offset - start >= minimum:
        yield start, offset


def restore_silence(raw, clean):
    """Remove denoiser pre-echo inside true 50+ ms digital gaps only, never a quiet breath."""
    spans = list(zero_spans(raw))
    if not spans:
        return 0
    with sf.SoundFile(clean, mode="r+") as f:
        if (
            f.channels != 1
            or f.samplerate != 48000
            or f.subtype != "PCM_16"
            or len(f) != sf.info(raw).frames
        ):
            raise SystemExit("Cannot validate denoised PCM timing.")
        ramp = np.sin(np.linspace(0, np.pi / 2, 144)) ** 2
        silence = np.zeros(48000, dtype=np.int16)
        for a, b in spans:
            # All smoothing stays inside the zero run. No speech sample is gated.
            f.seek(a)
            head = f.read(len(ramp), dtype="int16")
            f.seek(b - len(ramp))
            tail = f.read(len(ramp), dtype="int16")
            f.seek(a)
            f.write(np.rint(head * ramp[::-1]).astype(np.int16))
            remaining = b - a - 2 * len(ramp)
            while remaining:
                n = min(len(silence), remaining)
                f.write(silence[:n])
                remaining -= n
            f.write(np.rint(tail * ramp).astype(np.int16))
    return len(spans)


def digital_padding(samples, rate=48000):
    """Measure only near-zero blocks at the two file edges, never interior speech."""

    def edge(x):
        step = rate // 500
        n = min(len(x) // step, 500)
        if n < 2:
            return 0.0
        blocks = x[: n * step].reshape(n, step)
        nonzero = np.flatnonzero(np.abs(blocks).max(1) > 0.00018)
        if not len(nonzero) or nonzero[0] < 8:
            return 0.0
        return float(nonzero[0]) / 500

    return edge(samples), edge(samples[::-1])


def bridge_edges(left, right):
    """Join a split breath when both recorders padded it with digital silence."""
    lpad = left.get("padding", (0, 0))[1]
    rpad = right.get("padding", (0, 0))[0]
    if not lpad or not rpad or lpad + rpad > 1.0:
        return
    lo = left["clip"]["frames"] / 30 - lpad
    hi = rpad
    # Keep a little room for the denoiser and 12 ms equal-power splice.
    if lo - left["words"][-1][0] < 0.23 or right["words"][0][0] - hi < 0.14:
        return
    if left["hi"] < lo or right["lo"] > hi:
        return
    left["hi"] = min(left["hi"], lo + 0.008)
    right["lo"] = max(right["lo"], hi - 0.008)
    left["clip"]["bridged_padding_s"] = [lpad, rpad]


def take_data(clip, words, quiet):
    stop = clip["frames"] / 30
    if not words:
        raise SystemExit(f"{clip['name']}: no recognizable speech. Inspect this clip before assembling.")
    if any(not (0 <= w[0] < stop and w[1].strip()) for w in words) or any(
        b[0] < a[0] for a, b in itertools.pairwise(words)
    ):
        raise SystemExit(f"{clip['name']}: invalid recognition timestamps.")
    start, end = 0.0, stop
    # A few milliseconds of handling noise can split several seconds of
    # leading room tone. Bridge such clicks only OUTSIDE the spoken interval.
    head, tail = 0.0, stop
    for a, b in quiet:
        if a > head + 0.035 or a > words[0][0]:
            break
        head = b
    for a, b in reversed(quiet):
        if b < tail - 0.035 or b < words[-1][0] + 0.15:
            break
        tail = a
    start = max(0, min(words[0][0] - 0.19, head - 0.09))
    end = min(stop, max(words[-1][0] + 0.25, tail + 0.12))
    return {
        "clip": clip,
        "words": words,
        "quiet": quiet,
        "first": 0,
        "last": len(words),
        "lo": start,
        "hi": end,
        "remove": [],
        "decisions": [],
        "warnings": [],
    }


def drop(take, a, b, reason):
    take["decisions"].append({"reason": reason, "text": text_of(take["words"][a:b]), "words": [a, b]})


def shared_take(left, right):
    """Prefer a complete restart at a file boundary. Keep both versions when unsure."""
    a = left["words"][left["first"] : left["last"]]
    b = right["words"][right["first"] : right["last"]]
    aa, bb = [w for _, w in a], [w for _, w in b]
    # Only replace whole matching token sequences. A common intro is not a retake.
    for size in range(min(len(a), len(b)), 3, -1):
        if aa[-size:] != bb[:size]:
            continue
        if len(a) == size:
            if size == len(b) and size < 6:
                left["warnings"].append("Short repeated phrase kept. Check for emphasis.")
                return
            drop(left, left["first"], left["last"], "superseded by next take")
            left["first"] = left["last"]
        else:
            j = left["last"] - size
            pause = gap_before(left, j)
            if pause:
                left["hi"] = min(pause[0] + 0.11, sum(pause) / 2)
                left["last"] = j
                drop(left, j, j + size, "restarted in next take")
            elif size < len(b) and (pause := gap_before(right, right["first"] + size)):
                right["lo"] = max(pause[1] - 0.10, sum(pause) / 2)
                drop(right, right["first"], right["first"] + size, "overlap with previous take")
                right["first"] += size
            else:
                left["warnings"].append("Repeated boundary with no clear breath. Both takes kept.")
        return


def remove_restarts(take):
    """An isolated abandoned opening or four matching tokens across a real pause."""
    words = take["words"]
    tokens = [w for _, w in words]
    beg, end = take["first"], take["last"]
    # A single abandoned syllable followed by a fresh take can leave seconds
    # of dead air at the very start. Protect short emphasis everywhere else.
    for j in range(1, min(4, end // 2)):
        if (
            end >= 2 * j + 4
            and words[0][0] >= 0.6
            and tokens[:j] == tokens[j : j * 2]
            and all(re.fullmatch("[一-鿿]", v) for v in tokens[:j])
            and (pause := gap_before(take, j, min_gap=1.8))
        ):
            take["lo"] = pause[1] - 0.15
            drop(take, 0, j, "isolated abandoned opening")
            take["first"] = beg = j
            break
    for j in range(beg + 4, end - 4):
        if words[j][0] - words[j - 1][0] < 0.49:
            continue
        pause = gap_before(take, j, min_gap=0.16)
        if not pause:
            continue
        for size in range(min(j - beg, end - j - 1, 42), 3, -1):
            i = j - size
            if tokens[i:j] != tokens[j : j + size]:
                continue
            before = gap_before(take, i) if i > beg else None
            if i != beg and not before:
                continue
            after = max(sum(pause) / 2, pause[1] - 0.118)
            if i == beg:
                take["lo"] = after
                take["first"] = j
            else:
                take["remove"].append((min(sum(before) / 2, before[0] + 0.115), after))
            drop(take, i, j, "in-take restart")
            beg = j
            break


def edit(takes, keep_repeats=False, keep_pauses=False):
    for left, right in itertools.pairwise(takes):
        bridge_edges(left, right)
    if not keep_repeats:
        for take in takes:
            remove_restarts(take)
        for left, right in itertools.pairwise(takes):
            shared_take(left, right)
    segments = []
    for take in takes:
        clip = take["clip"]
        offset = clip["frame0"] / 30
        take["keep"] = []
        if take["first"] >= take["last"]:
            continue
        words = take["words"]
        trims = list(take["remove"])
        for a, b in take["quiet"]:
            if keep_pauses or a <= take["lo"] or b >= take["hi"] or b - a < 1.55:
                continue
            if not any(a + 0.05 < t < b - 0.05 for t, _ in words):
                trims.append((a + 0.23, b - 0.23))
        cursor = take["lo"]
        parts = []
        for a, b in sorted(trims):
            if b <= cursor or a >= take["hi"]:
                continue
            if a - cursor > 0.04:
                parts.append((cursor, a))
            cursor = max(cursor, b)
        if take["hi"] - cursor > 0.04:
            parts.append((cursor, take["hi"]))
        for a, b in parts:
            retained = [(round(offset + t, 6), w) for t, w in words if a <= t < b]
            if not retained:
                continue
            lo, hi = round(offset + a, 6), round(offset + b, 6)
            segments.append({"clip": clip["index"], "source": [lo, hi], "words": retained})
            take["keep"].append([round(a, 6), round(b, 6)])
        if not take["keep"]:
            raise SystemExit(f"{clip['name']}: automatic trim left no speech. Inspect before export.")
    if not segments:
        raise SystemExit("No usable speech after editing.")
    return segments


BREAKS = (
    "但是",
    "所以",
    "其实",
    "如果",
    "因为",
    "然后",
    "可是",
    "不过",
    "只是",
    "而且",
    "还有",
    "然而",
    "我们",
    "大家",
    "今天",
    "我想",
    "于是",
    "这就",
    "也就",
    "也便",
)


def split_lines(words):
    """Balance the full run, so a greedy break cannot strand a final word."""
    from pypinyin.phrases_dict import phrases_dict

    n = len(words)
    scores = [float("-inf")] * n + [0.0]
    stops = [0] * n
    for i in range(n - 1, -1, -1):
        for j in range(i + 1, min(n, i + 18) + 1):
            chunk = text_of(words[i:j])
            span = words[j - 1][0] - words[i][0] + 0.22
            if j > i + 1 and (len(chunk) > 15 or span > 3.95):
                break
            score = scores[j] - 1.5 - ((len(chunk) - 11) / 6) ** 2 - max(0, 1.0 - span) * 4
            if j < n:
                gap = words[j][0] - words[j - 1][0]
                following = text_of(words[j : j + 4])
                score += min(5.0, max(0, gap - 0.22) * 6)
                if following.startswith(
                    BREAKS
                    + (
                        "即使",
                        "反而",
                        "更好",
                        "还是",
                        "而是",
                        "或者",
                        "但",
                        "并没有",
                        "一个",
                        "AI",
                        "我还",
                        "我很",
                    )
                ):
                    score += 1.55
                if chunk.endswith(
                    (
                        "的",
                        "把",
                        "和",
                        "在",
                        "这",
                        "为",
                        "到",
                        "比",
                        "很",
                        "他",
                        "她",
                        "并",
                        "但",
                        "去",
                        "才",
                        "也",
                        "是",
                        "可以",
                        "一个",
                        "一些",
                    )
                ):
                    score -= 2.3
                if words[j - 1][1].endswith("@@") or (
                    re.fullmatch("[A-Za-z]", words[j - 1][1]) and re.fullmatch("[A-Za-z]", words[j][1])
                ):
                    score -= 10
                if chunk[-1:] + following[:1] in phrases_dict or chunk[-1:] + following[:1] in {
                    "我们",
                    "人类",
                    "一个",
                    "愿意",
                    "普通",
                    "以后",
                    "之后",
                    "问题",
                    "可能",
                    "重要",
                    "已经",
                    "尤其",
                }:
                    score -= 1.8
                if chunk.endswith(("之后", "以前", "的时候", "对吧", "呢", "吗", "啊")):
                    score += 1.5
            if score > scores[i]:
                scores[i], stops[i] = score, j
            if j < n and gap > 1.25:
                break
    out = []
    i = 0
    while i < n:
        j = stops[i]
        out.append(words[i:j])
        i = j
    return out


def check_wording(segments, second_pass):
    expected = "".join(text_of(s["words"]) for s in segments)
    actual = text_of(second_pass)
    a, b = (re.sub(r"\s+", "", t).casefold() for t in (expected, actual))
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    changes = [
        {"before": a[i:j], "after": b[k:l], "position": i}
        for op, i, j, k, l in matcher.get_opcodes()
        if op != "equal"
    ]
    return {"similarity": round(matcher.ratio(), 4), "differences": changes}


def contextual_reading(rows, check):
    """Use the continuous hearing only for isolated homophones in matching context."""
    if not check["differences"] or check["similarity"] < 0.9:
        return rows, []
    from pypinyin import Style, pinyin

    source = "".join(rows)
    chars = list(source)
    indices = [i for i, c in enumerate(source) if not c.isspace()]
    protected = set("零一二三四五六七八九十百千万亿两幺他她它您你我不没无非年月日元分秒")
    decisions = []
    diffs = check["differences"]
    for i, d in enumerate(diffs):
        a, b, pos = d["before"], d["after"], d["position"]
        if not all(re.fullmatch("[一-鿿]", c) and c not in protected for c in (a, b)):
            continue
        if pos < 2 or pos >= len(indices) - 2 or source[indices[pos]] != a:
            continue
        if (i and pos - diffs[i - 1]["position"] - len(diffs[i - 1]["before"]) < 2) or (
            i + 1 < len(diffs) and diffs[i + 1]["position"] - pos < 3
        ):
            continue
        if any(
            s in source[max(0, indices[pos] - 5) : indices[pos] + 1]
            for s in ("名叫", "我叫", "姓名", "姓", "先生", "女士")
        ):
            continue
        first, second = (set(pinyin(c, style=Style.TONE3, heteronym=True)[0]) for c in (a, b))
        if first & second:
            chars[indices[pos]] = b
            decisions.append(d)
    result = []
    cursor = 0
    for row in rows:
        result.append("".join(chars[cursor : cursor + len(row)]))
        cursor += len(row)
    return result, decisions


def captions(segments):
    lines, starts = [], {}
    for s in segments:
        for words in split_lines(s["words"]):
            starts[len(lines) + 1] = round(max(s["source"][0], words[0][0] - 0.07), 6)
            lines.append(text_of(words))
    if not lines or not all(any(c.isalnum() for c in row) for row in lines):
        raise SystemExit("Check Mandarin captions before export.")
    return lines, starts


def headline(lines, title=None):
    """Use a quote from the actual speech, with an optional editorial title."""
    if title is not None:
        rows = [v.strip() for v in title.split("|")]
        if len(rows) != 3 or not all(1 <= len(v) <= 12 and v.isprintable() for v in rows):
            raise SystemExit("Use --title 'first|second|third' with 1–12 characters per row.")
    else:
        rows = list(lines[:3])
        if len(rows) == 1 and len(rows[0]) >= 6:
            text = rows[0]
            pivot = round(len(text) / 3)
            rows = [text[:pivot], text[pivot : pivot * 2], text[pivot * 2 :]]
        elif len(rows) < 3:
            rows = (["口播", "摘录"] if len(rows) == 1 else ["口播摘录"]) + rows
    return {
        "mode": "type",
        "vertical": list(zip(rows, [144, 148, 164])),
        "vertical_band": ("中文原声   /   MANDARIN", 54),
    }
