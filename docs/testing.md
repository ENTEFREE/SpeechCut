# What was tested

## Multiple takes in 1.1.0

The public comparison below measures speech timing on a single reading. The folder tests measured a different task, combining recordings into one upload file. We tested the new workflow on an Apple Silicon Mac. The offline suite now contains 55 tests.

[Download three sample clips and both exports](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut_Multi_TryIt.zip) or [view the reviewed MP4](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Three-Takes.mp4). To run the commands below, extract the sample and place its `Takes` folder beside the repository. The three files come from a Forecast Pictures animation with Jing Li’s LibriVox reading, credited below. The README illustration depicts the workflow. The sample ZIP contains the actual files.

```bash
# Run once from the 1.1.0 source tree. Use a new project path for each trial.
bash skills/speechcut/setup.sh --no-music
bash skills/speechcut/run.sh auto ../cut ../Takes
# Or ask the editing agent to review joins and supply English in the same request.
bash skills/speechcut/run.sh auto ../reviewed --prepare ../Takes
```

Use the [workflow guide](../skills/speechcut/takes.md) to finish the reviewed pass. The CLI and the agent share the cut, timing, renderer and delivery checks. Agent review adds a listening and translation step, which is especially important for names, fragments and literary language.

| Test | Observed result |
| --- | --- |
| Three mixed-format files | The same cleared animated reading was divided into 4:3, square and 9:16 files. Inputs used 30, 29.97 and 25 fps, two sample rates, different gains, a false start and file numbers 1, 2 and 10. Both paths produced one 238-frame MP4 (7.93 seconds including the ending), a feed cover and two complete SRTs. All three sources contributed speech in order. |
| Five inputs with repeats | One byte-identical file, a superseded opening and a restart within a take were removed. Three distinct passages remained. A separate test with `--keep-repeats` kept two identical inputs. |
| Two paths in explicit order | Rotated phone-style video followed the preceding clip as supplied, including a path with spaces and an apostrophe. The second path was treated as material. |
| Twelve ordered files | Twelve distinct excerpts from a continuous private recording, renumbered and re-encoded at four frame rates, totalled 90.87 seconds after normalization. All twelve contributed to one 67.8-second MP4. At each of the 11 file transitions, we checked one frame on either side against the expected render and aligned the encoded voice with the mix by cross-correlation. Across the 13 cuts, including two inside clips, no added audio lag was detected at 48 kHz. The tested edit kept 29 Chinese and 28 English cues. |
| Three original recordings | A separate local stress test with three tagged HLG phone recordings and Mandarin-only captions reduced 767.60 s to 687.13 s (20,614 frames). The first run had kept a single abandoned syllable. The corrected pass started with the complete sentence and passed the audio and picture checks. The final caption wrapping and vertical offset were subsequently tested on the shorter jobs. |
| Input and export protection | An empty folder, missing file, invalid container, silent audio, missing audio, mixed folder and file arguments, invalid title and existing project were rejected. An intentional repeat, a quiet emphasis and ordinary breaths have separate checks. |
| Delivery | Checked exact stream count, Rec.709, 1080 × 1920 at 30 fps, H.264 with 8-bit 4:2:0, AAC at 48 kHz, frame and sample counts, language coverage, decoding, black frames, freezes and peak levels. Tested the standalone ZIP from a path with spaces, reusing checksum-verified models. |

The example tests do not show that twelve unrelated videos can be turned into a story. Some of the automatic English was overly literal. On the longer speech, the recognizer confused similar-sounding words and pronouns. The agent corrected these by ear for the reviewed edit. A timing check cannot judge meaning. The private files and their transcripts are excluded from both archives.

## Listen before reading the labels

[Download the offline A/B page](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Listen.html) and open it in a browser. Each refresh shuffles the labels. The [short film](listen.mp4) uses a fixed order and reveals the edit at the end. Neither collects votes.

We used **one reading**, Jing Li reading 鲁迅《故乡》 in [LibriVox’s Call to Arms, chapter 09](https://archive.org/details/call_to_arms_jl_librivox). The excerpt begins 1,203.27 seconds into the original MP3 and lasts 7.52 seconds. We retained seconds 0.32–6.98 of that excerpt. The animated waveform is drawn from the two voice tracks. The film adds titles and replays. Durations below exclude those additions.

| Processing | Voice duration | Integrated loudness | Characters in a second ASR pass |
| --- | ---: | ---: | ---: |
| [Reference cut · koubou-video-edit](https://github.com/lishanglong90/koubou-video-edit/tree/b62cc1a6594522e7d8ec23d82d0753d6178ed836) | 6.660 s | −15.3 LUFS | 25/25 |
| SpeechCut bypass, `PACE = 0` | 6.660 s | −15.3 LUFS | 25/25 |
| SpeechCut default, `PACE = 1` | 6.494 s | −15.3 LUFS | 25/25 |
| SpeechCut hand-tuned | 6.146 s | −15.3 LUFS | 25/25 |

The reference audio command ran unchanged. On this fixture the shared denoised samples matched exactly. SpeechCut flushes the final 30 ms of denoiser delay outside this cut. We verified byte-for-byte equality of the finished voice track between upstream and bypass. The edited cut reduced the duration by 0.514 s (7.7%). All three protected spans retained their mapped durations, 0.52 s, 0.31 s and 0.33 s. The first includes a breath. This example measures timing and recognized text. It does not establish listener preference or general transcription accuracy.

## Rebuild the test

After setup, run these commands from the repository root.

```bash
bash skills/speechcut/run.sh demo ../speechcut-demo --download
"${SPEECHCUT_HOME:-$HOME/.cache/forecast-speechcut/v1}/venv/bin/python" -B -m unittest discover -v -s tests
```

The [demo](../skills/speechcut/scripts/demo.py) verifies the MP3 hash, generates a moving test pattern with the excerpt, transcribes it once and runs bypass, default and edited cuts. It uses the local bypass as the control. It does not download or run upstream code. The spoken text is “这正如地上的路，其实地上本没有路，走的人多了，也便成了路。” You can substitute the path of the original chapter MP3 for `--download`.

```python
KEEP = [(0.32, 6.98)]
PACE = 1.2
PROTECT = [(1.86, 2.38), (4.17, 4.48), (5.33, 5.66)]
BOOST = [(0.51, 1.83, 0.17), (2.41, 4.10, 0.20), (4.71, 5.28, 0.14), (5.80, 6.68, 0.18)]
```

To compare directly with the pinned upstream version, use a separate copy of the `bypass` project, point `KOUBOU_HOME` at `$SPEECHCUT_HOME/models-cache` and run the unmodified upstream `skills/koubou-video-edit/scripts/koubou.py cut` with the same virtual environment and FFmpeg. Compare the resulting `work/voice.wav` with `bypass/work/voice.wav`. Model, codec and platform differences can change measurements.

## Coverage

| Check | Result on the tested Mac |
| --- | --- |
| Retiming | A 173 Hz test tone stayed within 1 Hz. Silence, end-of-take padding, interval validation, clock inversion and a cut boundary passed. |
| Editing | Checked retakes and gaps, denoising, reviewed cuts, two recognizers, optional reference calibration, screenshot highlighting, instrument ducking, revised subtitles and stale project rejection. |
| Media | Tested rotated video, a variable frame rate, tagged PQ input, HLG phone footage, missing audio, a silent track and broken media. The PQ fixture tests the conversion path, not color accuracy. |
| Long export | A six-minute single-speaker recording produced vertical and horizontal 30 fps exports, 146 Chinese cues and 113 English cues. Both versions passed decode, black-frame and freeze checks. Six sampled frames and three audio windows per format matched the expected timeline. Stream length difference was under one frame. |
| Caption review | Corrected a homophone by listening. Five manual anchors reduced the largest start difference from 396 to 181 ms against an independently edited subtitle timeline mapped through the speed curve. The comparison is editorial, not phoneme-level ground truth. |
| Covers | Inspected six real portrait frames, including face coverings. Checked text-only fallback on a moving pattern. Portrait quality depends on scene and framing. |
| Packaging | Model hashes, separate installation path containing spaces, bilingual and monolingual subtitle paths, repeated-run output protection and offline test page. |

Timing checks compare encoded output to the planned render. They cannot certify the source recording, framing on every phone, perceived naturalness or accuracy of every translation. The long recording and its transcript are excluded.

## Environment

Tested on an Apple Silicon Mac with Python 3.12.13, FFmpeg 9.0, ffprobe 8.1.2 and C++17. The [dependency notes](../skills/speechcut/engine/THIRD_PARTY.md) list tested packages. The installer accepts Python 3.12–3.14 where binary wheels exist. Mac uses system PingFang. Linux needs matching Noto CJK fonts. On Ubuntu 24.04 a typical prerequisite list is

```bash
sudo apt-get install python3-venv ffmpeg git curl bzip2 fontconfig fonts-noto-cjk fonts-noto-cjk-extra g++
```

For the earlier single-source 1.0 release, we also tested a clean Ubuntu 24.04.5 ARM64 virtual machine with Python 3.12.3 and FFmpeg 6.1.1. Both systems installed the public skill in a fresh environment and passed all 23 automated tests. On Ubuntu, the downloaded demo reproduced the three durations and 25-character transcripts. Both short 1080p orientations, two SRTs and the text-only cover fallback passed. The six-minute phone test and real portrait checks ran on the Mac.

We did not test Intel Mac, x86 Linux, Windows, a physical phone display or a multi-speaker panel. We have no independent blind preference votes.
