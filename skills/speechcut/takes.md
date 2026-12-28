# Multi-take vertical editing

Use a folder of ordered takes of one Mandarin monologue. SpeechCut can join a story that was recorded in pieces. Supply the story order. It does not invent a narrative from unrelated footage or select one winner from many completely different performances.

## Standalone

From a folder containing the skill and your media, after setup

```bash
S="$PWD/speechcut"
bash "$S/run.sh" auto first-cut ./Takes
bash "$S/run.sh" auto another-cut "opening.mov" "middle.mp4" "last take.mov"
```

Each example creates a **new** project. A folder is scanned one level deep, using natural numeric filename order (1, 2, 10). Hidden files, symlinks, unrelated files and subfolders are ignored. A list preserves the order you supplied. Quote each path separately. Use MOV, MP4, M4V, MKV, AVI, WebM, MTS, M2TS, 3GP, MPG or MPEG with decodable video and Mandarin speech in the first audio stream. Keep the combined source **under one hour** after skipping byte-identical copies. Reserve several times the size of the source for intermediate media.

- `--zh-only` omits English and needs no translation model.
- `--keep-repeats` keeps duplicate files and repeated speech. `--keep-pauses` retains long pauses within recordings. These controls do not disable trimming of quiet outer edges.
- `--pace 0` bypasses speed adjustment. Default 1, range 0–1.5.
- `--title '第一行|第二行|第三行'` sets three short title rows, up to 12 characters apiece. A text cover otherwise quotes the opening.
- `--prepare` stops after the local cut and transcript comparison. With this option the editing agent can correct words, review joins and supply natural English without a local English model.

`Exports/V.mp4` is the single 1080 × 1920, 30 fps Rec.709 H.264/AAC upload file with burned captions. `Exports/cover_vertical.png` is a separate 1080 × 1440 feed cover. Chinese and optional English SRTs are sidecars. The MP4 includes the renderer's 1.5-second ending. Failed checks leave an unfinished project for diagnosis without an Exports folder. Existing projects and finished exports are protected. No social platform is contacted.

## Processing and review

Tagged PQ and HLG footage is mapped to SDR. SpeechCut measures levels and normalizes orientation, resolution, frame rate and audio timing independently per file. It chooses a stable face crop where possible, fits a large detected face over a soft background, or centers the crop if unsure. This is not continuous tracking. Inspect each new angle. The normalized `source.mov` and all reports are private.

The editor removes byte-identical copies, narrowly defined restarts with quiet boundaries, and empty waits of 1.55 seconds or longer. It preserves short emphasis except for an isolated matching abandoned start after a long break. It prefers to retain ambiguous dialogue. It cannot reliably recognize a retake that rephrases the line. Choose `--keep-repeats` if the repetition is meaningful. Fast or overlapping speech, noisy audio, moving subjects, names, dialects and English terms need review.

`review.json` records the original clip order, SHA-256, gain, framing, source spans, skipped copies, recognized text and cut timeline. `source` and subtitle anchors use seconds in the combined normalized source. `output` uses the retimed edit. The initial clip-by-clip recognition and second continuous pass can disagree. Isolated matching-context homophones may use the continuous reading. Review `context_edits` and `transcript_check` by ear. Automatic English is generated locally. Check short cues flagged in `warnings`, translated numbers and names. Model agreement is not a correctness score.

## Revisions

```bash
bash "$S/run.sh" auto reviewed --prepare ./Takes
cd reviewed
# The editor reviews lines.txt and writes second.txt here.
bash "$S/run.sh" align
bash "$S/run.sh" still V 1
bash "$S/run.sh" deliver
```

Keep corrected lines in place to retain numbered anchors. In `second.txt`, write a one-based number and space before each translation. A range such as `2-3 Give me a moment.` covers both source lines. Leave no gaps or overlaps. For Chinese only, pass `--zh-only` at preparation and leave out this file. For standalone local translation, omit the intermediate align and still commands and let deliver supply the translation.

If handling editorial changes to `KEEP`, `PACE`, `PROTECT` or `BOOST`, update the trusted `plan.py` according to [timing controls](references.md), run `cut` again and correct the text, row numbering and `CAPTION_STARTS` to match before alignment. The original decision log describes the automatic pass. Vertical auto edits use `CAPTION_SHIFT = 56` for chin clearance. Move both caption tracks together by changing this pixel offset in `plan.py` (−160 through 60) before preview and delivery. For a different order or a new finished version, start a fresh project. Keep `work`, source media, plans and reports out of shared archives.
