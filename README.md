# SpeechCut

**Record your story in pieces. Get one finished vertical video.**

Put your Mandarin clips in a folder in the order you want them heard. SpeechCut automatically cuts them together, trims false starts and dead air, and gives you **one 9:16 MP4 with Chinese and English captions**. A cover and both subtitle files come with it.

[**Download v1.1.0**](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Skill-v1.1.0.zip) · [Try three clips](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut_Multi_TryIt.zip) · [See the finished video (MP4)](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Three-Takes.mp4) · [中文使用指南](docs/中文.md)

[![SpeechCut by Forecast Pictures. Three recordings become one captioned vertical video. Download the actual edit.](docs/many-clips.jpg)](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Three-Takes.mp4)

## Give it the folder

SpeechCut is a free, open-source editing skill by **Forecast Pictures** for Codex and Claude Code. After [setup](#install-speechcut-110), put the clips for one story in `Takes`, number them in order, and ask once.

```text
$speechcut Turn the clips in Takes into one vertical video. Cut the false starts, keep the natural pauses, and add Chinese and English captions and a cover.
```

Open `Exports/V.mp4` to watch the cut. You'll also get `cover_vertical.png`, `中文.srt` and `English.srt`. There's no timeline to assemble or transcript to prepare.

**Try it without filming anything.** The [sample folder](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut_Multi_TryIt.zip) contains three files from one animated reading. The first starts twice, the second is quieter, and each has a different shape. Hear how they join in [the 7.93-second edit](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Three-Takes.mp4). The ZIP includes the untouched automatic export in `Direct` and the assistant-reviewed version in `Skill`, with the same cuts.

**12 clips in, one video out.** In a separate test, all 12 parts of a Mandarin recording made it into one 67.8-second video. The inputs totaled 90.87 seconds. [See the results for all 11 transitions](docs/testing.md#multiple-takes-in-110).

## Install SpeechCut 1.1.0

Install Python 3.12, FFmpeg with ffprobe, Git and a C++17 compiler. On Apple Silicon, install the Xcode Command Line Tools. On Ubuntu, see the [system packages](docs/testing.md#environment). Setup downloads dependencies, speech models, MODNet, instrument samples and the local English model (2.50 GB). For a lean editing-agent install, add `--no-translation --no-cover --no-music`. Allow extra space for intermediate video. Use this version of the source or the 1.1.0 skill ZIP. The earlier v1.0.0 ZIP only handles a single source.

```bash
git clone --branch v1.1.0 --depth 1 https://github.com/ENTEFREE/SpeechCut.git
cd SpeechCut
bash skills/speechcut/setup.sh
mkdir -p "$HOME/.agents/skills"
cp -Rn skills/speechcut "$HOME/.agents/skills/"
```

For the [standalone ZIP](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Skill-v1.1.0.zip), extract `speechcut`, run `bash setup.sh` inside it, then copy the entire folder into your skills directory. For Claude Code use `$HOME/.claude/skills/` as the destination. Start a new session in a separate media folder. The copy command preserves an existing installation. For an upgrade, back up the old skill and copy the new directory into an empty destination.

## Run it locally from the command line

Place `Takes` beside the repository. From the repository root, choose a new output directory and run

```bash
bash skills/speechcut/run.sh auto ../my-cut ../Takes
```

The folder uses natural filename order, so 2 precedes 10. For a specific order, replace `../Takes` with individual quoted file paths. The local pipeline adjusts orientation, frame rates, levels and timing, trims dead air, checks for repeated takes, translates and renders. Open **`../my-cut/Exports/V.mp4`**. The two SRTs and a 3:4 cover are in the same directory. Check joins, captions and framing before posting. There is no automatic upload.

Use `--zh-only` to omit translation, `--keep-repeats` for intentional repetition, or `--prepare` for agent review and English editing before `deliver`. The CLI uses Qwen3 locally for automatic English. [Options, limitations and output files](skills/speechcut/takes.md)

## Single take with custom layouts

> Use $speechcut to edit take.mov. Remove the false start, keep the pause before the last sentence, and tighten the slow vowels. Give me 9:16 and 16:9 cuts with Chinese and English captions, both SRT files and covers.

The agent chooses the cuts, corrects the transcript and writes the translation. The local engine transcribes Mandarin, denoises, retimes sound and picture together, lays out both subtitle tracks, and checks the exports. It also supports screenshot callouts, highlighted words, original scoring and portrait or text-only covers. Use `start` for a single take and an optional pacing reference. Use `auto` to combine files.

## Hear what we keep

[29-second comparison](docs/listen.mp4) · [Offline listening test](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.1.0/SpeechCut-Listen.html) · [Reproduce the experiment](docs/testing.md)

[![Two measured speech waveforms. The original cut lasts 6.66 seconds and the hand-tuned edit lasts 6.15 seconds. Orange intervals retain their original speed.](docs/timing.svg)](docs/listen.mp4)

In the recording, Jing Li takes a breath after the word 路 (path). We marked that 0.52-second stretch and two other intervals to keep their timing. Then we tightened a few sustained sounds. All three edits yielded the same 25 Chinese characters in a second transcription. The default setting landed at 6.49 s. The 6.15 s take uses manual tuning. Listen before deciding which one you prefer.

### Rebuild the listening test

```bash
bash skills/speechcut/run.sh demo ../speechcut-demo --download
```

This downloads one [LibriVox chapter](https://archive.org/details/call_to_arms_jl_librivox) and checks its SHA-256. Open `../speechcut-demo/listen.html`. It shuffles the two edits each time you open it. `results.json` records all three durations, transcripts, loudness and protected timing. Your listening choice stays on the page.

### Protect a breath

Forecast Pictures developed the speech retiming engine at the heart of SpeechCut. In the demo, `PROTECT = [(1.86, 2.38)]` would keep the first breath at its original speed. The full experiment protects two more intervals. Use `BOOST` on a sustained sound, or set `PACE = 0` to hear the same cuts at their original speed. [Editing controls](skills/speechcut/references.md) · [Skill instructions](skills/speechcut/SKILL.md)

Designed for one fairly stationary speaker telling a single story. Multi-take editing was tested on Apple Silicon. The single-source 1.0 workflow was also tested on Ubuntu 24.04 ARM64. No native Windows support. Keep less than an hour of material per retimed project. Review pronunciation, translations, framing and timing before release.

## Privacy and licensing

Processing scripts run locally after setup. The optional demo fetches a public recording. Your AI client may send transcript text or previews to its provider. Keep project folders and listening tests containing private recordings out of public repositories. Only run trusted `plan.py` and `score.py` files. SpeechCut never posts media.

Original work is [MIT licensed](LICENSE). For code provenance, sample credits and dependencies, see [technical credits](skills/speechcut/NOTICE.md) and [third-party terms](skills/speechcut/engine/THIRD_PARTY.md). The optional portrait model is [MODNet](https://github.com/ZHKKKe/MODNet#license), Apache-2.0.
