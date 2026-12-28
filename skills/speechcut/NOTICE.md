# Credits and terms

SpeechCut is an editing skill by Forecast Pictures. Its new code and documentation use the [MIT License](LICENSE). The engine adapts [koubou-video-edit at b62cc1a](https://github.com/lishanglong90/koubou-video-edit/tree/b62cc1a6594522e7d8ec23d82d0753d6178ed836), copyright 2026 koubou-video-edit contributors, under the original [MIT notice](engine/LICENSE). Neither the original project nor the reader endorses this release.

Upstream supplied the transcription workflow, cut assembly, dual-language layouts, screenshot cards, scoring, portrait layout, render pipeline and output checks. Forecast Pictures developed the multi-take workflow, per-recording normalization and crop selection, restart detection, contextual subtitle checks, local translation integration, the retiming kernel, speech analysis and shared nonlinear timeline, reviewed cut suggestions, Mac support, HDR conversion, input headroom checks, MODNet matting, title-only fallback, bilingual validation, caption anchors, preview sheets and offline listening comparison.

See [third-party terms](engine/THIRD_PARTY.md) for dependencies. The installer downloads model files and runtimes separately. The standalone skill contains no recordings, models, fonts or FFmpeg binaries.

## Public listening example

The full repository's `docs/listen.html` and `docs/listen.mp4` include short edited excerpts from [Lu Xun, Call to Arms, chapter 09, 故乡](https://archive.org/details/call_to_arms_jl_librivox), read in Mandarin by Jing Li for LibriVox in 2012. The recording is marked [Public Domain](https://creativecommons.org/publicdomain/mark/1.0/) and is subject to [LibriVox’s US public-domain statement](https://librivox.org/pages/public-domain/). Check local rules when redistributing outside the US. The recording retains its own status. English captions are a new translation for the demonstration. Visuals and editing by Forecast Pictures with AI assistance.
