# 参考声音文件存放说明（必读）

出于声音版权保护，本开源仓库**不内置任何第三方配音母音或克隆参考音频**。使用本地配音脚本前，请将你**本人录制**或**已取得合法商用／非商用授权**的干声放进当前目录（`assets/voice/`）。

## 需要放入的两个文件

把下面两个文件直接放到 `assets/voice/` 目录里，文件名保持完全一致：

1. `assets/voice/ref_voice.wav` -- **10 到 15 秒**的干净中文干声录音（无背景音乐、无明显回声、语速沉稳自然，推荐 24kHz 单声道 16-bit PCM WAV）。
2. `assets/voice/ref_voice.txt` -- UTF-8 纯文本文件，里面**逐字写清楚** `ref_voice.wav` 里说过的那一两句话，标点准确、不要多写也不要漏字。

放好之后的目录结构如下：

```text
assets/voice/
├── README.md
├── ref_voice.wav   <-- 你自己准备的 10-15 秒参考干声
└── ref_voice.txt   <-- 这段录音对应的完整原话文字
```

## 手机录音怎么转成标准 WAV

如果你是用手机语音备忘录录的 `.m4a` 或 `.mp3`，在终端执行下面这一行命令就能直接转成标准格式：

```bash
ffmpeg -i 你的录音.m4a -ac 1 -ar 24000 -sample_fmt s16 assets/voice/ref_voice.wav
```

## 也可以不放这里，直接命令行指定路径

如果你有多个音色想随时切换，也可以直接通过命令行参数传入路径：

```bash
python3 scripts/synthesize_voice.py \
  --storyboard examples/sanguo_sample_storyboard.json \
  --out-dir ./output/voice \
  --ref-audio /你的路径/my_voice.wav \
  --ref-text /你的路径/my_voice.txt
```

## 版权与合规提醒

严禁在未经授权的情况下采集、剥离或克隆任何第三方博主、配音员、演员或真人的声音用于公开分发。本目录已在 `.gitignore` 中默认屏蔽音频与转写文件，避免你误把个人录音提交到公开仓库。
