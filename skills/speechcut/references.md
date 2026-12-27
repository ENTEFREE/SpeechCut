# Timing controls

In plan.py, use original seconds even after cuts.

```python
KEEP = [(0.35, 4.65), (6.0, 9.9)]
PACE = 1.0
PROTECT = [(7.94, 8.70)]
BOOST = [(6.35, 7.80, 0.15)]
```

PACE scales the effect from 0 to 1.5. Zero bypasses DSP. BOOST sets a local minimum requested gain before smoothing and speech gating. A 0.15 gain requests up to 15% extra speed at strength 1. Final speed never exceeds 1.23×. PROTECT cancels speed changes around a source interval. It cannot restore a deletion from KEEP.

The engine measures periodic energy and local word density on a 30 Hz clock. It protects attacks, ignores weak or unvoiced frames and uses pitch-synchronous overlaps at native sample rate. The video, captions, cards and music cues use the same nonlinear clock. work/pace.json reports internal alignment, not a lip-sync measurement. A reference estimates typical spacing and cannot clone a performance or slow down fast speech.

For a second export without timing edits, copy the project into a new directory, set PACE=0, rerun cut and export under a new filename. Ignore old pace.json in bypass mode. Scratch files contain the source, transcript and personal information.

## Caption timing

Use `CAPTION_STARTS = {2: 4.85, 9: 24.1}` to override the starts of specific one-based `lines.txt` entries. Values are original source seconds inside `KEEP`. Run `align` again and inspect the paired subtitles. A translation may span several Chinese lines. Missing coverage blocks `finish`.

## Cover modes

`COVER["mode"] = "auto"` uses the chosen face when the model finds it and falls back to typography when unavailable. `"portrait"` requires a usable matte. `"type"` draws only the supplied titles and band, without a video frame. A cover choice never conceals the body of the video.
