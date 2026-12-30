#!/usr/bin/env python3
"""名著工笔评书短视频（classic-book-video）本地 Qwen3-TTS 声音克隆引擎（开源版）。

特性：
- 出于声音版权保护，仓库不内置任何音频，用户将本人录制或已获授权的 10-15 秒干声放入
  assets/voice/ref_voice.wav（配套原文放 assets/voice/ref_voice.txt）即可自动读取，
  也支持通过 --ref-audio / --ref-text 指定任意路径；
- 内置古典名著生僻字 / 多音字双轨防错读词典（仅替换送入 TTS 的语音文本，画面字幕保留原著正字）；
- 支持单句试听（--text / --out）与整集分镜批量合成（--storyboard / --out-dir，并自动回写真实 WAV 时长）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import soundfile as sf

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REF_WAV = SKILL_ROOT / "assets" / "voice" / "ref_voice.wav"
DEFAULT_REF_TXT = SKILL_ROOT / "assets" / "voice" / "ref_voice.txt"

MODEL_REPO_MAP = {
    "1.7B": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
    "0.6B": "Qwen/Qwen3-TTS-12Hz-0.6B-Base",
}

MODEL_CACHE_DIR_MAP = {
    "1.7B": "models--Qwen--Qwen3-TTS-12Hz-1.7B-Base",
    "0.6B": "models--Qwen--Qwen3-TTS-12Hz-0.6B-Base",
}

# 古典名著生僻字 / 多音字口播防错读映射（仅作用于 TTS 发音，画面字幕保留原著正字）
PRONUNCIATION_MAP: dict[str, str] = {
    "罥烟眉": "绢烟眉",
    "芍药裀": "芍药音",
    "阜比仙": "富比仙",
    "真应怜": "真英怜",
    "泥淖": "泥闹",
    "油膻味": "油山味",
    "铁槛寺": "铁坎寺",
    "贾雨村": "假雨村",
    "贾政": "假政",
    "贾母": "假母",
    "贾宝玉": "假宝玉",
    "贾探春": "假探春",
    "贾元春": "假元春",
    "贾府": "假府",
    "单于": "禅于",
    "大宛": "大渊",
    "龟兹": "丘慈",
    "吐蕃": "吐波",
    "阿房宫": "恶房宫",
    "郦食其": "历异基",
    "樊哙": "樊快",
    "荀彧": "荀玉",
    "荀攸": "荀优",
    "郭汜": "郭似",
    "曹丕": "曹批",
    "孙策": "孙册",
    "鲁肃": "鲁素",
    "庞统": "旁统",
    "姜维": "江维",
    "乐进": "月进",
    "解珍": "谢珍",
    "解宝": "谢宝",
    "晁盖": "潮盖",
    "柴进": "财进",
    "扈三娘": "户三娘",
    "燕青": "彦青",
    "槛外人": "坎外人",
    "纶巾": "关巾",
    "兖州": "眼州",
    "耒阳": "垒阳",
    "睚眦": "牙字",
    "九锡": "九西",
    "宁教我负": "宁叫我负",
    "贾诩": "假许",
    "李傕": "李决",
    "曹叡": "曹瑞",
    "禳星": "瓤星",
    "宛城": "碗城",
    "许褚": "许楚",
    "濮阳": "葡阳",
    "夏侯惇": "夏侯敦",
    "葭萌关": "加萌关",
    "校尉": "笑卫",
    "樊城": "凡城",
    "张郃": "张合",
    "洮西": "桃西",
    "猇亭": "肖亭",
    "昭烈": "招烈",
    "蹋顿": "踏顿",
    "马谡": "马素",
    "召虎": "绍虎",
    "濡须": "如须",
    "鄱阳": "婆阳",
    "汜水": "四水",
    "曲阿": "屈阿",
    "秣陵": "末陵",
    "出将入相": "出酱入向",
    "麴义": "曲义",
    "朱儁": "朱俊",
    "公孙瓒": "公孙赞",
    "羌胡": "枪胡",
    "冀青幽并": "记青优兵",
    "并州": "兵州",
    "刘禅": "刘善",
    "费祎": "费伊",
    "刘琰": "刘眼",
    "李邈": "李秒",
    "蒋琬": "蒋碗",
    "相父": "向父",
    "文学掾": "文学院",
    "主簿": "主布",
    "程昱": "程玉",
    "盘桓": "盘环",
    "沮授": "举授",
    "下邳": "下批",
}


def apply_pronunciation_guard(text: str, custom_map: dict[str, str] | None = None) -> str:
    out = text
    merged = dict(PRONUNCIATION_MAP)
    if custom_map:
        merged.update(custom_map)
    for src, dst in sorted(merged.items(), key=lambda kv: -len(kv[0])):
        if src in out:
            out = out.replace(src, dst)
    return out


def ensure_ref_voice_files(ref_wav: Path, ref_txt: Path) -> None:
    missing = [p for p in (ref_wav, ref_txt) if not p.is_file()]
    if not missing:
        return
    guide = (
        "\n未找到参考声音文件，无法开始克隆配音。\n"
        "出于版权保护，本开源仓库不内置参考音频，请按下面两步放入你本人录制或合法授权的干声：\n"
        f"  1. 把 10-15 秒干净中文干声（24kHz 单声道 WAV）放到：{ref_wav}\n"
        f"  2. 把这段录音对应的完整原话文字（UTF-8）放到：{ref_txt}\n"
        "手机录音转 WAV 命令示例：\n"
        f"  ffmpeg -i your_voice.m4a -ac 1 -ar 24000 -sample_fmt s16 \"{ref_wav}\"\n"
        "详细说明请查看：assets/voice/README.md\n"
    )
    raise FileNotFoundError(guide)


def resolve_model_source(model_size: str = "1.7B", allow_download: bool = False) -> tuple[str, bool]:
    """优先查找本地 HuggingFace 缓存；未命中时仅在显式开启 --allow-download 时允许拉取。"""
    cache_dir_name = MODEL_CACHE_DIR_MAP.get(model_size, model_size)
    roots: list[Path] = []
    env_cache = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    if env_cache:
        roots.append(Path(env_cache))
    roots.append(Path.home() / ".cache" / "huggingface" / "hub")

    for root in roots:
        mdir = root / cache_dir_name
        if not mdir.is_dir():
            continue
        cands: list[Path] = []
        ref = mdir / "refs" / "main"
        if ref.is_file():
            cands.append(mdir / "snapshots" / ref.read_text(encoding="utf-8").strip())
        snap_root = mdir / "snapshots"
        if snap_root.is_dir():
            for p in sorted(snap_root.iterdir()):
                if p not in cands:
                    cands.append(p)
        for c in cands:
            if (
                (c / "config.json").is_file()
                and (c / "model.safetensors").is_file()
                and (c / "speech_tokenizer" / "model.safetensors").is_file()
            ):
                return str(c.resolve()), True

    repo_id = MODEL_REPO_MAP.get(model_size, model_size)
    if allow_download:
        return repo_id, False
    raise FileNotFoundError(
        f"未在本地 HuggingFace 缓存找到 {repo_id}。\n"
        "如需首次运行自动下载模型，请在命令末尾加上 --allow-download，"
        "或提前用 huggingface-cli / modelscope 将权重下载到 ~/.cache/huggingface/hub。"
    )


@contextmanager
def _require_eos(model):
    talker = model.model.talker
    orig_gen = talker.generate
    eos = model.model.config.talker_config.codec_eos_token_id

    def checked(*args, **kwargs):
        res = orig_gen(*args, **kwargs)
        seqs = getattr(res, "sequences", None)
        if seqs is None or not len(seqs) or not all(int(row[-1]) == eos for row in seqs):
            raise RuntimeError("TTS 未自然结束（EOS 缺失）")
        return res

    talker.generate = checked
    try:
        yield
    finally:
        talker.generate = orig_gen


def _trim_silence(wav: np.ndarray, sr: int, thresh: float = 0.006, pad_s: float = 0.05) -> np.ndarray:
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    idx = np.where(np.abs(wav) > thresh)[0]
    if not len(idx):
        return wav
    pad = int(pad_s * sr)
    return wav[max(0, int(idx[0]) - pad):min(len(wav), int(idx[-1]) + pad)]


def _normalize_rms(wav: np.ndarray, target_rms: float = 0.16) -> np.ndarray:
    rms = float(np.sqrt(np.mean(wav ** 2))) if len(wav) else 0.0
    if rms < 1e-5:
        return wav.astype(np.float32)
    gain = min(4.0, target_rms / rms)
    out = wav * gain
    peak = float(np.max(np.abs(out)))
    if peak > 0.92:
        out = out * (0.92 / peak)
    return out.astype(np.float32)


def load_clone_engine(
    ref_wav: Path = DEFAULT_REF_WAV,
    ref_txt: Path = DEFAULT_REF_TXT,
    model_size: str = "1.7B",
    device: str = "auto",
    allow_download: bool = False,
):
    ensure_ref_voice_files(ref_wav, ref_txt)

    import torch
    from qwen_tts import Qwen3TTSModel

    torch.set_num_threads(min(os.cpu_count() or 1, 6))
    source, local_only = resolve_model_source(model_size, allow_download=allow_download)
    ref_text = ref_txt.read_text(encoding="utf-8").strip()

    if device == "auto":
        if torch.cuda.is_available():
            eff_device = "cuda"
        elif torch.backends.mps.is_available():
            eff_device = "mps"
        else:
            eff_device = "cpu"
    else:
        eff_device = device

    eff_dtype = torch.bfloat16 if eff_device in ("cuda", "mps") else torch.float32
    print(f"[classic-tts] 加载模型 ({eff_device}, {eff_dtype})：{source}", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        source,
        device_map=eff_device,
        dtype=eff_dtype,
        local_files_only=local_only,
    )
    voice_prompt = model.create_voice_clone_prompt(
        ref_audio=str(ref_wav),
        ref_text=ref_text,
        x_vector_only_mode=False,
    )
    ref_id = hashlib.sha256(ref_wav.read_bytes() + ref_text.encode("utf-8")).hexdigest()[:12]
    return model, voice_prompt, ref_id


def _split_sentences(text: str, max_clause_chars: int = 26) -> list[tuple[str, float]]:
    sents = [s.strip() for s in re.split(r"(?<=[。！？!?])", text.strip()) if s.strip()]
    if not sents:
        return [(text.strip(), 0.0)]
    out: list[tuple[str, float]] = []
    for sent in sents:
        if len(sent) <= max_clause_chars:
            out.append((sent, 0.22))
            continue
        subs = [p.strip() for p in re.split(r"(?<=[，、])", sent) if p.strip()]
        buf = ""
        for sub in subs:
            if not buf:
                buf = sub
            elif len(buf) + len(sub) <= max_clause_chars:
                buf += sub
            else:
                out.append((buf, 0.10))
                buf = sub
        if buf:
            out.append((buf, 0.22))
    return out


def _synthesize_single_clause(model, voice_prompt, spoken: str) -> tuple[np.ndarray, int]:
    if spoken and spoken[-1] not in "。！？…，":
        spoken = f"{spoken}。"
    token_budget = max(110, min(420, len(spoken) * 16))
    last_err = None
    for attempt in range(1, 4):
        try:
            with _require_eos(model):
                wavs, sr = model.generate_voice_clone(
                    text=spoken,
                    language="Chinese",
                    voice_clone_prompt=voice_prompt,
                    max_new_tokens=token_budget,
                    temperature=0.65,
                    top_p=0.82,
                )
            raw = np.asarray(wavs[0], dtype=np.float32)
            trimmed = _trim_silence(raw, sr)
            if len(trimmed) < int(0.18 * sr):
                raise RuntimeError("合成结果过短或近乎静音")
            return _normalize_rms(trimmed), int(sr)
        except Exception as exc:
            last_err = exc
            token_budget = min(720, int(token_budget * 1.4))
            print(f"[classic-tts] 第 {attempt} 次重试：{exc}", flush=True)
    raise RuntimeError(f"配音合成失败（{spoken[:30]}）：{last_err}")


def synthesize_line(
    model,
    voice_prompt,
    text: str,
    custom_pronunciation: dict[str, str] | None = None,
) -> tuple[np.ndarray, int]:
    spoken_full = apply_pronunciation_guard(text.strip(), custom_pronunciation)
    clauses = _split_sentences(spoken_full)
    parts: list[np.ndarray] = []
    sr_out = 24000
    for idx, (cl, gap_s) in enumerate(clauses):
        w, sr_out = _synthesize_single_clause(model, voice_prompt, cl)
        parts.append(w)
        try:
            import torch
            if torch.backends.mps.is_available():
                torch.mps.empty_cache()
        except Exception:
            pass
        if idx < len(clauses) - 1 and gap_s > 0:
            parts.append(np.zeros(int(round(gap_s * sr_out)), dtype=np.float32))
    return np.concatenate(parts) if len(parts) > 1 else parts[0], sr_out


def synthesize_storyboard(
    storyboard_path: Path,
    out_dir: Path,
    ref_wav: Path = DEFAULT_REF_WAV,
    ref_txt: Path = DEFAULT_REF_TXT,
    model_size: str = "1.7B",
    device: str = "auto",
    scene_gap: float = 0.28,
    allow_download: bool = False,
    write_back: bool = True,
) -> dict:
    sb = json.loads(storyboard_path.read_text(encoding="utf-8"))
    scenes = sb.get("scenes") or []
    if not scenes:
        raise ValueError("storyboard.json 中 scenes 为空")

    custom_pron = sb.get("pronunciation_overrides") or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    model, voice_prompt, ref_id = load_clone_engine(
        ref_wav=ref_wav,
        ref_txt=ref_txt,
        model_size=model_size,
        device=device,
        allow_download=allow_download,
    )

    total_dur = 0.0
    results = []
    for idx, sc in enumerate(scenes, start=1):
        sid = sc.get("id", idx)
        narr = str(sc.get("narration") or "").strip()
        if not narr:
            continue
        key = hashlib.sha256(f"{ref_id}:{model_size}:{narr}".encode("utf-8")).hexdigest()[:12]
        wav_path = out_dir / f"scene_{int(sid):03d}_{key}.wav"
        if wav_path.is_file() and wav_path.stat().st_size > 1024:
            wav, sr = sf.read(str(wav_path), dtype="float32")
            print(f"[classic-tts] 复用缓存 Scene #{sid}: {wav_path.name}", flush=True)
        else:
            print(f"[classic-tts] 合成 Scene #{sid} ({len(narr)} 字)...", flush=True)
            wav, sr = synthesize_line(model, voice_prompt, narr, custom_pron)
            sf.write(str(wav_path), wav, sr, subtype="PCM_16")

        dur = round(len(wav) / float(sr) + float(sc.get("pause_after", scene_gap)), 3)
        total_dur += dur
        sc["audio_path"] = os.path.relpath(wav_path, storyboard_path.parent)
        sc["duration"] = dur
        results.append({"id": sid, "wav": str(wav_path), "duration": dur})

    if write_back:
        storyboard_path.write_text(
            json.dumps(sb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    summary = {
        "ok": True,
        "model_size": model_size,
        "ref_id": ref_id,
        "scene_count": len(results),
        "total_duration_sec": round(total_dur, 2),
        "out_dir": str(out_dir),
    }
    (out_dir / "voice_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="名著工笔评书本地 Qwen3-TTS 克隆配音（开源版）")
    ap.add_argument("-s", "--storyboard", help="storyboard.json 路径（批量模式）")
    ap.add_argument("-o", "--out-dir", help="批量输出目录")
    ap.add_argument("--text", help="单句试听文本（单句模式）")
    ap.add_argument("--out", help="单句输出 WAV 路径")
    ap.add_argument("-a", "--ref-audio", default=str(DEFAULT_REF_WAV), help="参考干声 WAV 路径，默认 assets/voice/ref_voice.wav")
    ap.add_argument("-t", "--ref-text", default=str(DEFAULT_REF_TXT), help="参考干声原文 TXT 路径，默认 assets/voice/ref_voice.txt")
    ap.add_argument("-m", "--model", choices=["1.7B", "0.6B"], default="1.7B", help="模型规格，默认 1.7B")
    ap.add_argument("--device", choices=["auto", "cuda", "mps", "cpu"], default="auto", help="推理设备")
    ap.add_argument("--scene-gap", type=float, default=0.28, help="镜间自然停顿（秒）")
    ap.add_argument("-D", "--allow-download", action="store_true", help="本地无缓存时允许从 HuggingFace 自动下载权重")
    args = ap.parse_args()

    ref_wav = Path(args.ref_audio).expanduser().resolve()
    ref_txt = Path(args.ref_text).expanduser().resolve()

    if args.text:
        if not args.out:
            raise SystemExit("单句模式必须提供 --out")
        out_p = Path(args.out).expanduser().resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        model, voice_prompt, _ = load_clone_engine(
            ref_wav=ref_wav,
            ref_txt=ref_txt,
            model_size=args.model,
            device=args.device,
            allow_download=args.allow_download,
        )
        wav, sr = synthesize_line(model, voice_prompt, args.text)
        sf.write(str(out_p), wav, sr, subtype="PCM_16")
        print(json.dumps({
            "ok": True,
            "out": str(out_p),
            "sample_rate": sr,
            "duration_sec": round(len(wav) / float(sr), 2),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.storyboard:
        sb_p = Path(args.storyboard).expanduser().resolve()
        out_d = Path(args.out_dir).expanduser().resolve() if args.out_dir else (sb_p.parent / "voice")
        rep = synthesize_storyboard(
            sb_p,
            out_d,
            ref_wav=ref_wav,
            ref_txt=ref_txt,
            model_size=args.model,
            device=args.device,
            scene_gap=args.scene_gap,
            allow_download=args.allow_download,
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
