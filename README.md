# SpeechCut

**SpeechCut is an open-source editing skill from Forecast Pictures for Codex and Claude Code.** Shorten a drawn-out vowel, keep the breath that follows, and move the video and both caption tracks with the voice.

[中文使用指南](docs/中文.md) · [Download the skill](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.0.0/SpeechCut-Skill-v1.0.0.zip) · [29-second comparison](docs/listen.mp4) · [Download the offline listening test](https://github.com/ENTEFREE/SpeechCut/releases/download/v1.0.0/SpeechCut-Listen.html) · [Reproduce the experiment](docs/testing.md)

[![Two measured speech waveforms. The original cut lasts 6.66 seconds and the hand-tuned edit lasts 6.15 seconds. Orange intervals retain their original speed.](docs/timing.svg)](docs/listen.mp4)

In the recording, Jing Li takes a breath after the word 路 (path). We marked that 0.52-second stretch and two other intervals to keep their timing. Then we tightened a few sustained sounds. All three edits yielded the same 25 Chinese characters in a second transcription. The default setting landed at 6.49 s. The 6.15 s take uses manual tuning. Listen before deciding which one you prefer.

## Start with one take

Install Python 3.12, FFmpeg with ffprobe, Git and a C++17 compiler. On Apple Silicon, install the Xcode Command Line Tools. On Ubuntu, see the [system packages](docs/testing.md#environment). Setup downloads dependencies, speech models, MODNet and isolated instrument samples. Allow several GB for installation and working media.

```bash
git clone https://github.com/ENTEFREE/SpeechCut.git
cd SpeechCut
bash skills/speechcut/setup.sh
mkdir -p "$HOME/.agents/skills"
cp -Rn skills/speechcut "$HOME/.agents/skills/"
```

For the standalone ZIP, extract `speechcut`, run `bash setup.sh` inside it, then copy the entire folder into your skills directory. For Claude Code use `$HOME/.claude/skills/` as the destination. Start a new session in a separate media folder. The copy command preserves an existing installation. For an upgrade, back up the old skill and copy the new directory into an empty destination.

> Use $speechcut to edit take.mov. Remove the false start, keep the pause before the last sentence, and tighten the slow vowels. Give me 9:16 and 16:9 cuts with Chinese and English captions, both SRT files and covers.

The agent chooses the cuts, corrects the transcript and writes the translation. The local engine transcribes Mandarin, denoises, retimes sound and picture together, lays out both subtitle tracks, and checks the exports. It also supports screenshot callouts, highlighted words, original scoring and portrait or text-only covers. The CLI works independently if you supply the editorial decisions.

## Try it on the public recording

```bash
bash skills/speechcut/run.sh demo ../speechcut-demo --download
```

This downloads one [LibriVox chapter](https://archive.org/details/call_to_arms_jl_librivox) and checks its SHA-256. Open `../speechcut-demo/listen.html`. It shuffles the two edits each time you open it. `results.json` records all three durations, transcripts, loudness and protected timing. Your listening choice stays on the page.

## Protect a breath

Forecast Pictures developed the speech retiming engine at the heart of SpeechCut. In the demo, `PROTECT = [(1.86, 2.38)]` would keep the first breath at its original speed. The full experiment protects two more intervals. Use `BOOST` on a sustained sound, or set `PACE = 0` to hear the same cuts at their original speed. [Editing controls](skills/speechcut/references.md) · [Skill instructions](skills/speechcut/SKILL.md)

Designed for one fairly stationary speaker. Tested on Apple Silicon and Ubuntu 24.04 ARM64. No native Windows support. Keep less than an hour of material per retimed project. Review pronunciation, translations, framing and timing before release.

## Privacy and licensing

Processing scripts run locally after setup. The optional demo fetches a public recording. Your AI client may send transcript text or previews to its provider. Keep project folders and listening tests containing private recordings out of public repositories. Only run trusted `plan.py` and `score.py` files. SpeechCut never posts media.

Original work is [MIT licensed](LICENSE). For code provenance, sample credits and dependencies, see [technical credits](skills/speechcut/NOTICE.md) and [third-party terms](skills/speechcut/engine/THIRD_PARTY.md). The optional portrait model is [MODNet](https://github.com/ZHKKKe/MODNet#license), Apache-2.0.
