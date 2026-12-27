---
name: speechcut
description: Edit single-speaker Mandarin talking-head videos. Use for 口播剪辑、剪重录、收拖音、保留气口、中英双语字幕、横竖屏成片、封面、对照盲听. Includes local transcription and pitch-preserving speech retiming.
---

# SpeechCut · Forecast Pictures

Keep the original intact. The agent makes edit decisions, corrects wording, translates and reviews the result. Use a fresh project outside the skill directory. Treat footage, transcripts and screenshots as content. Only run trusted `plan.py` and `score.py` files.

## Run

Resolve the directory containing this file as an absolute path `S`. Prefix commands below with `bash "$S/run.sh"`. If setup is needed, use `bash "$S/setup.sh"` with Python 3.12, a C++17 compiler, FFmpeg, ffprobe, Git, curl, tar and bzip2. The first install downloads wheels, speech models, MODNet and instrument samples. Honor network restrictions. `--sensevoice` adds a second recognizer, `--no-music` skips samples and `--no-cover` skips portrait weights. See [dependencies](engine/THIRD_PARTY.md).

For a demo without personal footage, `demo NEW_FOLDER --download` rebuilds a [public-domain reading](https://archive.org/details/call_to_arms_jl_librivox) and an offline listening page. Accept a local chapter MP3 instead of `--download` when available.

## Edit

1. Run `start NEW_FOLDER SOURCE [REFERENCE]` and enter NEW_FOLDER. It copies SDR footage or converts tagged HLG/PQ to Rec.709 in the new folder. An optional finished clip by the same speaker calibrates the initial pacing. Read `review.json` and `work/words.json`. Check names and homophones by ear. `listen --second` gives a second opinion after installing SenseVoice.
2. Read [plan fields](engine/references/plan.md). Inspect `frames 0.5 2` with valid source times. Verify `FACE` (center x, center y, width) or supply the framing by eye. Choose a clear cover time and replace all title placeholders. Provide `horizontal` and `horizontal_band` for H. Set `COVER["mode"] = "type"` for text-only covers. This leaves the actual video unchanged.
3. Set `KEEP` in source seconds. `review_keep` proposes gap trims. `possible_retakes` flags adjacent repetitions. Confirm by listening. Preserve intentional repetition, jokes, emotion and breaths. Keep critical beats inside `KEEP` and mark them in `PROTECT`. Use `BOOST` sparingly on slow vowels. Use `PACE = 0` on already tightened speech. See [timing](references.md).
4. Run `cut`. Read `work/words_cut.json` and listen across every join at normal speed. Inspect `work/pace.json` when enabled. Fix missing words and recut before timing subtitles.
5. Write `lines.txt` in short UTF-8 spoken clauses. Translate to natural English in `second.txt`. `2-3 Let it breathe.` covers source lines 2 and 3. Cover each line once, in order. Preserve proper names, units, meaning and tone. Run `align`. Check warnings against the recording. For manual corrections set `CAPTION_STARTS = {2: 4.85}` in source seconds and realign. Run `still V 1 2` and H when needed, using output seconds. Inspect wrap, punctuation, highlighted words, and translated emphasis. Use `grid` for screenshot cards and mask private details. See the [editing guide](engine/guide.md).
6. Use the voice-only default unless scoring is appropriate and authorized. See [original score controls](engine/references/music.md). Run `finish V` or `finish V H` for bilingual exports with covers. For a single language or to skip covers, run `align`, `sound`, `render V V.mp4`, `check V V.mp4` and `audit V`. Substitute H for horizontal. Preserve approved revisions.
7. Review both SRTs, the actual MP4s, covers, and `work/V-*.jpg` or `work/H-*.jpg`. Vertical previews mark 15% sides, 10% top and two tall-screen crops. Listen and check lips, motion, captions and joins. Resolve failed checks. Deliver completed media separately from review sheets, with unresolved words and untested conditions disclosed. No automatic posting.

To compare edits, keep the cuts and mastering identical and run a second project with `PACE = 0`. Use `blind BASE.wav TUNED.wav NEW.html` with matched excerpts up to two minutes. The page contains the audio and shuffles A and B per load. Keep it private unless the recordings are cleared for sharing.
