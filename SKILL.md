---
name: classic-book-video
display_name: 名著工笔评书短视频
description: >
  通用名著工笔评书短视频 Agent Skill（9:16 竖屏真 60fps）。丢进任意中外经典名著（四大名著、史记、明史、
  聊斋、金庸武侠、世界名著等），按「榜单上下集」「全书脉络上下集」或「名场面人物精拆」三大高完播架构，
  完成原著核查、温厚说书人口播写稿与硬机检、跨镜角色锁脸与批量出图派单、本地 Qwen3-TTS 零付费声音克隆
  （自带古典生僻字双轨防错读词典与真实时码回写），以及 60fps 动势切镜渲染、零错字字幕和三版原生封面输出。
---

# 名著工笔评书短视频（`classic-book-video`）

把任意一部中外经典名著，做成一部缓缓展开的古典连环画卷与温厚沉浸的评书大片。将当前 `SKILL.md` 所在目录记为 `<SKILL_ROOT>`。

## 一、核心规格与质量底线

- **成片规格**：默认 `1080×1920`（9:16 竖屏）、`60 fps`、`H.264 (yuv420p)` + `AAC 192kbps`。
- **声音与节奏**：
  - 语速控制在 `3.2–3.6 字/秒`（约 `195–215 字/分`），保留慢评书伴听感；
  - 综合响度归一至 `-11.5 LUFS ±0.4`（真峰值 `<= -0.3 dBTP`），纯音乐 BGM 压低在人声下方约 `24 dB`；
  - **参考声音文件存放位置（版权合规必读）**：本 Skill 不内置任何第三方参考音频。请先将你本人录制或合法授权的 10–15 秒中文干声放入 `<SKILL_ROOT>/assets/voice/ref_voice.wav`，并把对应原话文字写入 `<SKILL_ROOT>/assets/voice/ref_voice.txt`（详见 `assets/voice/README.md`）。
  - 内置 75+ 条古典名著生僻字 / 多音字双轨词典（TTS 读注音、画面字幕保留原著正字）。
- **视觉与运镜**：
  - 三套时代画风自动路由：`gongbi_classic`（清代工笔重彩做旧宣纸风）、`ink_epic`（青绿山水史诗水墨风）、`classical_oil`（19 世纪欧洲古典油画风）；
  - 跨镜角色视觉锁定卡：每位出场人物固化发冠、服饰色系与标志器物，连续分镜不换脸不换装；
  - 单镜 `4–11 秒`，叠加 `16%–18%` 超采样缓慢推拉摇移，镜间用 `velocity_zoom_cut`（3 帧顺势加速动势切镜）、`zoom_reveal`（首镜拉远定场）与 `clean_dissolve`（纯净零模糊叠化）；
  - 中下部居中暖金黄黑边双行字幕（每行 `<= 11` 字，100% 源自定稿文本，彻底杜绝自动识别错别字）。
- **原著与合规底线**：
  - 原著诗句、判词、回目、人物结局须核对通行版本，禁止 AI 杜撰；
  - 口播与标题零冒号、零破折号、零强诱导互动词（如「扣 1」「点红心」），统一用开放式情感共鸣提问收尾。

## 二、目录结构与参考文档

| 路径 | 职责 |
|---|---|
| `references/benchmark-metrics.md` | 脱敏后的声画与节奏实测标尺（3.4 字/秒、5.5 秒/镜、-11.5 LUFS） |
| `references/style-guide.md` | 温厚说书体语言风格规范（文白 3:7、六拍反转弧线） |
| `references/script-structures.md` | 三大高完播结构（榜单上下集 / 全书脉络 / 名场面深拆） |
| `references/storyboard-spec.md` | 逐镜视觉语法、三大时代画风 Prompt 体系与字幕运镜参数 |
| `assets/voice/README.md` | 自备克隆干声存放目录说明与手机录音转 WAV 命令 |
| `scripts/lint_script.py` | 口播稿与 `storyboard.json` 自动化硬机检器 |
| `scripts/export_flow_prompts.py` | 动态导出全量分镜出图提示词（自动按每批 24 张分段衔接） |
| `scripts/synthesize_voice.py` | 本地 Qwen3-TTS 声音克隆配音器（生僻字双轨词典 + 真实时码回写） |
| `scripts/render_classic_video.py` | 9:16 真 60fps 动势切镜渲染引擎 + 三版原生封面生成 |
| `scripts/radar_engine/` | 扩展模块：工笔画 + 五维属性雷达动画融合渲染引擎 |

## 三、五阶段标准生产流程

### Stage 1：原著核查与选题破局

1. 接收书名与方向，按 `references/script-structures.md` 选择形态（默认优先 `ranking_duology` 榜单上下集，也可做全书脉络或单人名场面深拆）。
2. 输出 3 个反常识但原著铁证如山的切入点，待用户确认后再动笔写稿。
3. 整理原著出处核查表（回目、诗句、人物结局），防止 AI 编造。

### Stage 2：说书体写稿与硬机检

读取 `references/style-guide.md`，按「六拍人物弧线」（名次判词 → 白话译神韵 → 高光名场面 → 命运急转折 → 具象意象隐喻 → 余韵收束）编写口播稿并写入 `<work_dir>/storyboard.json`，执行机检：

```bash
python3 scripts/lint_script.py "<work_dir>/storyboard.json"
```

拿到 `PASS_CLASSIC_LINT`（0 Error）后再进入下一阶段。

### Stage 3：角色锁脸卡与逐镜视觉分镜

读取 `references/storyboard-spec.md`，在 `storyboard.json` 中补全 `characters` 视觉锚定卡与 `scenes` 逐镜提示词（单人物 6–8 镜，结尾必配 1 张脱离人像的象征意象空镜），运行提示词导出器：

```bash
python3 scripts/export_flow_prompts.py --storyboard "<work_dir>/storyboard.json"
```

使用你顺手的生图工具（如 Google Flow / Nano Banana / Midjourney / 即梦等）按导出的逐镜指令与首图参考锁脸出齐 9:16 竖图，放入 `<work_dir>/images/` 并逐张抽验零文字、零水印、零串脸。

### Stage 4：本地克隆配音与真实时码回写

先确认你已把自己的 10–15 秒干声与原话放入 `assets/voice/ref_voice.wav` 和 `assets/voice/ref_voice.txt`（详见 `assets/voice/README.md`），再运行配音脚本自动逐镜生成 WAV 并回写精确时长：

```bash
python3 scripts/synthesize_voice.py \
  --storyboard "<work_dir>/storyboard.json" \
  --out-dir "<work_dir>/voice" \
  --allow-download
```

本地已有模型缓存时可省略 `--allow-download`；也可用 `--ref-audio` / `--ref-text` 指定自定义路径，或用 `--model 0.6B` 提速。

### Stage 5：60fps 渲染合成与抽帧验收

运行渲染引擎一键合成正片、字幕文件与三版原生封面（16:9 / 4:3 / 3:4）：

```bash
python3 scripts/render_classic_video.py \
  --storyboard "<work_dir>/storyboard.json" \
  --out-dir "<work_dir>/export"
```

使用 `ffprobe` 校验分辨率、帧率与时长，抽查开篇、人物特写、意象空镜、结尾与三版封面静帧确认零错字、零裁边即可发布。
