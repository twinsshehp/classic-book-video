# classic-book-video

一套把任意中外经典名著变成 **9:16 竖屏真 60fps 工笔评书短视频** 的开源 Agent Skill（支持 Claude Code、Codex、Antigravity、Cursor 等各类 AI 编程工具）。

无需昂贵的 AI 图生视频抽卡，也不用按字付费的商业配音平台：通过「**统一工笔静画 + 动势推拉切镜 + 本地 Qwen3-TTS 零成本克隆配音 + 定稿驱动零错字字幕**」的确定性工程流水线，一套模板可复用于《三国演义》《红楼梦》《水浒传》《西游记》《史记》、金庸武侠乃至世界名著。

## 核心能力

- **三大高完播叙事骨架**：榜单上下集（强悬念连续剧）、全书脉络上下集、单人名场面深度切片，单人物内置「六拍命运反转弧线」与收尾意象空镜。
- **脚本与分镜硬机检（`scripts/lint_script.py`）**：自动校验语速（3.2–3.6 字/秒）、镜长、角色锁脸卡完整性，硬拦截冒号、破折号、AI 翻案腔与平台强诱导词。
- **动态分批出图派单（`scripts/export_flow_prompts.py`）**：自动识别每位人物的定妆首图作为后续分镜锁脸锚点，按单批 24 张上限动态生成可复制的批量出图指令。
- **本地零成本配音 + 生僻字双轨防错读（`scripts/synthesize_voice.py`）**：基于开源 `Qwen3-TTS-12Hz-1.7B-Base` / `0.6B-Base` 本地声音克隆，内置 75+ 条古典名著生僻字／多音字发音替换表（TTS 读注音、画面字幕保留原著正字），配完后自动把真实 WAV 时长回写到 `storyboard.json`，彻底解决音画错位。
- **真 60fps 电影感渲染 + 三版封面（`scripts/render_classic_video.py`）**：16%–18% 超采样缓慢推拉摇移 + 3 帧顺势加速动势切镜（`velocity_zoom_cut`）+ 纯净零模糊叠化 + 暖金黄黑边双行字幕 + `-11.5 LUFS` 响度母带 + 自动产出 16:9、4:3、3:4 三版原生封面。
- **五维雷达扩展引擎（`scripts/radar_engine/`）**：支持在工笔人物画上叠加五维属性雷达动画，适合武将／谋士战力重排选题。

## 重要：克隆参考声音放哪里（必看）

出于声音版权保护，**本仓库不包含任何参考音频文件**。使用本地配音前，请准备一段 **10–15 秒** 你本人录制（或已获合法授权）的干净中文干声，按下面目录放入两个文件：

```text
classic-book-video/
└── assets/
    └── voice/
        ├── ref_voice.wav   <-- 你的 10-15 秒干净中文干声（24kHz 单声道 WAV）
        └── ref_voice.txt   <-- 这段录音逐字对应的完整原话文字（UTF-8）
```

手机录音（`.m4a` / `.mp3`）可用 FFmpeg 一行转成标准格式：

```bash
ffmpeg -i 你的录音.m4a -ac 1 -ar 24000 -sample_fmt s16 assets/voice/ref_voice.wav
```

如果不想放默认目录，也可以在运行脚本时通过 `--ref-audio` 和 `--ref-text` 指定任意路径。详细步骤见 [assets/voice/README.md](assets/voice/README.md)。

## 快速上手

### 1. 拉取仓库并安装为 Agent Skill

```bash
git clone https://github.com/twinsshehp/classic-book-video.git
```

将整个目录放到你的 Agent 技能目录（例如 `~/.agents/skills/classic-book-video` 或 `~/.claude/skills/classic-book-video`），安装基础依赖并确保系统已安装 `ffmpeg`：

```bash
pip install -r requirements.txt
```

如需启用本地 Qwen3-TTS 声音克隆，建议单独建一个 Python 虚拟环境安装 `torch` 与 `qwen-tts`（Apple Silicon Mac 支持 MPS 加速，NVIDIA 显卡支持 CUDA，纯 CPU 也可运行）。

### 2. 先用自带《三国演义》示例跑通机检与提示词导出

```bash
python3 scripts/lint_script.py examples/sanguo_sample_storyboard.json
python3 scripts/export_flow_prompts.py --storyboard examples/sanguo_sample_storyboard.json
```

### 3. 放好参考音频后，两行命令出片

```bash
# 1）本地零付费配音，并把真实时长自动回写进 storyboard.json
python3 scripts/synthesize_voice.py \
  --storyboard ./my-episode/storyboard.json \
  --out-dir ./my-episode/voice \
  --allow-download

# 2）真 60fps 动势切镜渲染 + 零错字字幕 + 三版原生封面
python3 scripts/render_classic_video.py \
  --storyboard ./my-episode/storyboard.json \
  --out-dir ./my-episode/export
```

平时创作新书目时，不需要手工编写 `storyboard.json`：直接对你的 AI Agent 说「用 `classic-book-video` 帮我做一期《水浒传》十大被低估的好汉上集」，Agent 会按 `SKILL.md` 自动走完选题、核查、写稿、机检与出图提示词导出。

## 许可证

本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE) 开源，仅供个人学习与非商业用途使用，商业用途请先联系版权方授权。严禁未经授权克隆任何第三方人物声音。
