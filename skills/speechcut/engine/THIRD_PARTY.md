# SpeechCut 第三方依赖

Forecast Pictures 新增代码见 [MIT 许可](../LICENSE)，改编的上游代码保留[原许可](LICENSE)。独立 Skill 不含第三方权重、可执行程序、录音或字体。完整仓库里的公版试听片段另见[来源](../NOTICE.md)。

## 人像与视频

- 使用 [MODNet 官方模型](https://github.com/ZHKKKe/MODNet#license)和 [Xenova ONNX 转换版](https://huggingface.co/Xenova/modnet/tree/fa2fa546052fba4c08921230a26cc69a333fca12)。原作者明确将模型纳入 Apache-2.0，转换版模型卡也标明 Apache-2.0。原项目排除的示例 GIF 不在本项目内。安装程序校验 SHA-256。模型文件 25,888,640 字节，摘要 `07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9`。
- [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) 允许按条款商用。重新分发时须遵守许可和署名要求。人物肖像、素材、商标和其他第三方组件的权利需单独核对。
- 脚本调用外部 FFmpeg 进程。带 libx264 的构建适用 GPL 条款。`imageio-ffmpeg` 的 Python 包许可与其附带的 FFmpeg 二进制许可分开。Mac 使用系统自带的苹方，未分发字体文件。

## 多素材与本地英文字幕

- 可选的 [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) 与 [Unsloth Q4_K_M GGUF 量化文件](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/a06e946bb6b655725eafa393f4a9745d460374c9) 均标注 Apache-2.0。安装器固定版本并校验 SHA-256，约 2.50 GB。本地离线推理只接收字幕文本。
- 使用 [llama.cpp b13738](https://github.com/ggml-org/llama.cpp/releases/tag/b13738) 发行包中的命令行推理程序和必要库。核心项目为 [MIT](https://github.com/ggml-org/llama.cpp/blob/b13738/LICENSE)，各组件保留其许可。安装器按系统校验对应的压缩包，安装在本机缓存目录。不会启动 HTTP 服务。
- 用助手翻译或只需要中文字幕时可在安装时加 `--no-translation` 跳过以上两项。

## 系统里装的

| 名字 | 作者 | 测试时的版本 | 做什么 | 许可 |
|---|---|---|---|---|
| [Python](https://www.python.org/) | Python Software Foundation | 3.12.13 | 跑脚本 | PSF |
| [FFmpeg](https://ffmpeg.org/legal.html) | FFmpeg 开发者 | 9.0（另用 ffprobe 8.1.2） | 解码、滤镜、编码 | 默认 LGPL-2.1 以上。带 GPL 部分的，整个是 GPL-2.0 以上 |
| [x264](https://www.videolan.org/developers/x264.html) | x264 project | 随 FFmpeg | 编 H.264 | GPL-2.0 以上，另有商业授权 |
| [libass](https://github.com/libass/libass) | libass contributors | 随 FFmpeg | 烧字幕 | ISC |
| [Fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/) | Keith Packard 等 | Linux 依赖 | 找字体 | 它自己的宽松许可 |
| [Noto Sans CJK SC](https://github.com/notofonts/noto-cjk) | Noto 字体项目 | Linux 依赖 | 字幕和封面的字 | SIL OFL 1.1 |
| git、curl、tar、bzip2 | 各自的开发者 | 系统自带 | 只在安装时下载、解压 | 各自的许可 |

## Python 包

实际安装范围见 [requirements.txt](../requirements.txt)。表中是 Apple 芯片 Mac 上本轮实测版本。

| 名字 | 作者 | 版本 | 做什么 | 许可 |
|---|---|---|---|---|
| [pypinyin](https://github.com/mozillazg/python-pinyin) | mozillazg 等 | 0.56.0 | 比较两遍转写中的同音字 | MIT |
| [numpy](https://numpy.org/) | NumPy Developers | 2.5.5 | 算数 | BSD-3-Clause，里面有几块是 0BSD、MIT、Zlib、CC0-1.0 |
| [scipy](https://scipy.org/) | Enthought，SciPy Developers | 1.18.1 | 滤波、卷积 | BSD-3-Clause |
| [opencv-python-headless](https://github.com/opencv/opencv-python) | OpenCV Team，Olli-Pekka Heinisuo 打包 | 4.14.0.94 | 画面合成 | OpenCV 是 Apache-2.0，打包脚本是 MIT。安装包里带着 FFmpeg（LGPL-2.1）等 |
| [Pillow](https://python-pillow.org/) | Jeffrey 'Alex' Clark 等 | 13.0.0 | 封面、角标上的字 | MIT-CMU |
| [soundfile](https://github.com/bastibe/python-soundfile) | Bastian Bechtold | 0.14.0 | 读写 wav | BSD-3-Clause。安装包里带着 libsndfile、libmp3lame、libmpg123（都是 LGPL）等 |
| [onnxruntime](https://onnxruntime.ai/) | Microsoft | 1.32.0 | 跑模型 | MIT。官方包默认会往微软发使用统计，这里的脚本运行时关掉了 |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | sherpa-onnx 开发组 | 2.0.4 | 听写 | Apache-2.0 |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | imageio contributors | 0.8.2 | 补充包含字幕和转色滤镜的 FFmpeg | 封装为 BSD-2-Clause，二进制见上文 |

它们会顺带装上：cffi（MIT-0）、pycparser（BSD-3-Clause）、typing_extensions（PSF-2.0）、flatbuffers（Apache-2.0）、protobuf（BSD-3-Clause）、packaging（Apache-2.0 或 BSD-2-Clause）、sherpa-onnx-core（Apache-2.0）。numpy 和 scipy 的安装包里还带着 OpenBLAS（BSD-3-Clause）、libgfortran（GPL-3.0 以上，带 GCC 运行库例外）和 libquadmath（LGPL-2.1 以上）。

## setup.sh 下载的模型和录音

模型、词表和降噪工具分别检查 SHA-256。乐器采样固定到上游提交，仅下载需要的 129 个 WAV。

| 名字 | 作者 | 大小 | 做什么 | 许可 |
|---|---|---|---|---|
| [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) 0.5.6 的 `deep-filter` | Hendrik Schröter | 约 27 MiB（Apple 芯片） | 降噪 | 代码和权重都是 MIT 或 Apache-2.0，二选一 |
| [Silero VAD](https://github.com/snakers4/silero-vad) | Silero Team | 0.6 MB | 判断有没有在说话 | MIT |
| [Paraformer](https://huggingface.co/funasr/paraformer-zh)，用的是 sherpa-onnx [转好的包](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) `sherpa-onnx-paraformer-zh-2023-09-14` | 阿里巴巴 FunASR 团队 | 约 232 MiB | 听写，每个字带时间 | Apache-2.0。上游页面和下载包里都这么写。只提取模型与词表 |
| [MODNet](https://github.com/ZHKKKe/MODNet#license)，[ONNX](https://huggingface.co/Xenova/modnet) | Zhang 等，Xenova 转换 | 约 26 MB | 人像抠图，`--no-cover` 跳过 | Apache-2.0，见上文 |
| [VSCO 2 CE](https://github.com/sgossner/VSCO-2-CE) | Versilian Studios，Sam Gossner 和 Simon Dalzell 录制，Elan Hickler 剪切 | 187 MB | 配乐用的乐器录音。`--no-music` 不装 | CC0 1.0 |
| [SenseVoiceSmall](https://github.com/QwenAudio/SenseVoice) | 阿里巴巴 FunAudioLLM / FunASR 团队 | 约 228 MiB | 第二遍听写，对照用。加 `--sensevoice` 才装 | FunASR 模型协议 1.1。[官方说明](https://github.com/QwenAudio/SenseVoice/blob/main/MODEL_LICENSE.md)可以商用，要注明出处和作者，保留模型名 |
