"""MODNet portrait matte. No training assets or weights are bundled."""

from functools import lru_cache

import cv2
import numpy as np


class NoPortrait(Exception):
    """No usable subject. Auto mode can fall back to a title card."""


@lru_cache(maxsize=1)
def session(model):
    import onnxruntime as ort

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    return ort.InferenceSession(str(model), sess_options=opts, providers=["CPUExecutionProvider"])


def portrait(rgb, model, face):
    if not model.is_file():
        raise SystemExit("MODNet missing. Run setup.sh without --no-cover.")
    h, w = rgb.shape[:2]
    # Preserve aspect ratio and supply whole multiples of the encoder stride.
    scale = min(960 / max(h, w), 544 / min(h, w))
    target = tuple(max(32, round(n * scale / 32) * 32) for n in (w, h))
    x = cv2.resize(rgb, target, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    feed = np.ascontiguousarray(((x.astype("float32") / 127.5) - 1).transpose(2, 0, 1)[None])
    net = session(model)
    out = net.run(None, {net.get_inputs()[0].name: feed})[0][0, 0]
    if not np.isfinite(out).all():
        raise SystemExit("Invalid matte")
    mask = cv2.resize(out, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)
    # Prefer the component containing the chosen face, even with a larger bystander.
    n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0.45).astype("uint8"))
    if n < 2:
        raise NoPortrait("No person found at the selected time")
    x, y, width = map(round, face)
    r = max(2, width // 4)
    region = labels[max(0, y - r) : min(y + r, h), max(0, x - r) : min(x + r, w)]
    counts = np.bincount(region.ravel(), minlength=n)
    if not region.size or counts[1:].sum() < 0.12 * region.size:
        raise NoPortrait("No usable subject at FACE")
    idx = 1 + np.argmax(counts[1:])
    if stats[idx, 4] < 0.004 * w * h:
        raise NoPortrait("Portrait area too small. Confirm FACE and time")
    pad = max(3, round(min(h, w) * 0.016)) * 2 + 1
    keep = cv2.dilate((labels == idx).astype("uint8"), np.ones((pad, pad), np.uint8))
    return (mask * keep).astype("float32")
