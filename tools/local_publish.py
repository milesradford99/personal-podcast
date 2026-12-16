#!/usr/bin/env python3
"""本地模式：在自己电脑上配音，把成品 MP3 传到 GitHub Release，再推送脚本。

仓库收到推送后，Actions 看到 episodes/<id>/audio.json 就不再去 Kaggle 合成，只登记到 RSS 和网页播放器。
云端模式（只推 episode.json、由 Kaggle 配音）不受影响，两种模式可以混用。

用法：
  python tools/local_publish.py                    # 配音所有待发布的集，上传，提交并推送
  python tools/local_publish.py --only <id>        # 只做这一集（已发布的也行，用来重做）
  python tools/local_publish.py --no-upload        # 只在 build/<id>.mp3 生成成品试听，不上传、不提交
  python tools/local_publish.py --no-push          # 上传并写 audio.json，但不 git 提交推送
  python tools/local_publish.py --engine mlx       # Apple 芯片用 MLX 本地配音（mlx-audio）
  python tools/local_publish.py --engine colab     # 通过 google-colab-cli 调用 Colab GPU（默认 T4，batch=8）批量配音
  python tools/local_publish.py --engine edge      # 不用 GPU，改用 edge-tts（音色和 Qwen 不同）
  python tools/local_publish.py --engine dummy --no-upload   # 不下载模型，用静音跑通流程

依赖见 requirements-local.txt；另需 ffmpeg，上传需要 gh CLI 或环境变量 GH_TOKEN。
"""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import voice_check  # noqa: E402

ROOT = render.ROOT
QW = render.CONFIG.get("qwen", {})


def script_sha(ep_id):
    return hashlib.sha256((render.EPISODES_DIR / ep_id / "episode.json").read_bytes()).hexdigest()


def pending(only, file_path=None):
    if file_path:
        f = Path(file_path)
        if not f.exists():
            sys.exit(f"找不到 {f}")
        ep = json.loads(f.read_text(encoding="utf-8"))
        if not render.ID_RE.match(ep.get("id", "")):
            sys.exit(f"{f}: id 只能用小写字母、数字和连字符")
        return [ep]
    done = {it["id"] for it in render.load_index()}
    eps = []
    for f in sorted(render.EPISODES_DIR.glob("*/episode.json")):
        ep = json.loads(f.read_text(encoding="utf-8"))
        if not render.ID_RE.match(ep.get("id", "")):
            sys.exit(f"{f}: id 只能用小写字母、数字和连字符")
        if only:
            if ep["id"] == only:
                eps.append(ep)
        elif ep["id"] not in done and not render.prerendered(ep["id"]):
            eps.append(ep)
    if only and not eps:
        sys.exit(f"找不到 episodes/{only}/episode.json")
    return eps


# ---------- Qwen3-TTS 本地合成（和 Kaggle 上的做法一致：Base 模型克隆 voices/*.wav） ----------

def pick_device(device, dtype):
    import torch

    if not device:
        if torch.cuda.is_available():
            device = "cuda:0"
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            device = "mps"
        else:
            device = "cpu"
    if not dtype:
        if device.startswith("cuda") and torch.cuda.is_bf16_supported():
            dtype = "bfloat16"
        else:
            dtype = "float32"  # T4 等老卡、苹果芯片、CPU 用 float32 最稳
    return device, getattr(torch, dtype)


def collect_qwen_jobs(eps):
    jobs = []
    for ep in eps:
        out = render.QWEN_DIR / ep["id"]
        out.mkdir(parents=True, exist_ok=True)
        for i, (_, line) in enumerate(render.merge_turns(ep)):
            wav, txt = out / f"t{i:04d}.wav", out / f"t{i:04d}.txt"
            voice = line["speaker"] if line["speaker"] in QW["voices"] else next(iter(QW["voices"]))
            if wav.exists() and txt.exists() and txt.read_text(encoding="utf-8") == voice + "|" + line["text"]:
                continue
            jobs.append((wav, txt, voice, line["text"]))
        # 稿子改短了，删掉多出来的旧句子
        n = len(render.merge_turns(ep))
        for p in out.glob("t*.*"):
            if int(p.stem[1:]) >= n:
                p.unlink()
    return jobs


def make_checker(check):
    """合成后的音色检查（tools/voice_check.py）：整句跑成别人的声音就换种子重合成。--no-check 或 qwen.voice_check.enabled=false 关掉。"""
    if not check or not QW.get("voice_check", {}).get("enabled", True):
        return None
    return voice_check.VoiceChecker({k: ROOT / v["ref_audio"] for k, v in QW["voices"].items()})


def checked(gen, checker, wav, voice, seed, redo):
    w, sr, tries, ok = voice_check.synth_checked(gen, checker, voice, seed,
                                                 retries=QW.get("voice_check", {}).get("retries", 3))
    if len(tries) > 1:
        redo.append((wav.stem, voice, tries, ok))
        print(f"  {wav.stem} 音色不像，重合成 {len(tries) - 1} 次，相似度 {tries}"
              f"{'' if ok else '，仍不达标，留最像的一次'}", flush=True)
    return w, sr


def report_redo(redo):
    if redo:
        bad = [r for r in redo if not r[3]]
        print(f"音色检查：{len(redo)} 句重合成过，{len(bad)} 句仍不达标"
              + ("：" + "，".join(r[0] for r in bad) + "（建议试听，或改写这几句后再跑）" if bad else ""), flush=True)


def synth_mlx(eps, model_id, check=True):
    """Apple 芯片用 MLX（mlx-audio）逐句合成到 build/qwen/out/<id>/t0000.wav …，支持断点续跑。"""
    import wave
    import numpy as np
    import mlx.core as mx
    from mlx_audio.tts.utils import load_model
    from mlx_audio.utils import load_audio

    jobs = collect_qwen_jobs(eps)
    if not jobs:
        print("所有句子都已合成过，跳过 MLX。")
        return

    t0 = time.time()
    print(f"加载 {model_id}（MLX）…", flush=True)
    model = load_model(model_id)
    sr = model.sample_rate
    refs = {
        k: (load_audio(str(ROOT / v["ref_audio"]), sample_rate=sr), v["ref_text"])
        for k, v in QW["voices"].items()
    }
    checker = make_checker(check)
    sampling = render.qwen_sampling()
    redo = []
    print(f"加载用时 {time.time() - t0:.0f} 秒，共 {len(jobs)} 句要合成", flush=True)

    t1, audio_s = time.time(), 0.0
    for n, (wav, txt, voice, text) in enumerate(jobs):
        cap = min(2048, len(text) * 6 + 60)
        ref_audio, ref_text = refs[voice]

        def gen(seed, text=text, cap=cap, ref_audio=ref_audio, ref_text=ref_text):
            mx.random.seed(seed)
            chunks = []
            for r in model.generate(
                text=text,
                lang_code=voice_check.pick_language(text).lower(),
                ref_audio=ref_audio,
                ref_text=ref_text,
                max_tokens=cap,
                split_pattern="",
                temperature=sampling["temperature"],
            ):
                chunks.append(np.array(r.audio, dtype=np.float32))
            return (np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)), sr

        audio, _ = checked(gen, checker, wav, voice, 1234 + n, redo)
        pcm = np.clip(audio, -1.0, 1.0)
        pcm16 = (pcm * 32767.0).astype(np.int16)
        with wave.open(str(wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm16.tobytes())
        txt.write_text(voice + "|" + text, encoding="utf-8")
        audio_s += len(pcm16) / sr
        if n % 10 == 0 or n == len(jobs) - 1:
            spent = time.time() - t1
            print(f"  {n + 1}/{len(jobs)} 句，音频 {audio_s:.0f} 秒，用时 {spent:.0f} 秒"
                  f"（{spent / max(audio_s, 1):.1f} 倍于音频）", flush=True)
        mx.clear_cache()
    report_redo(redo)


def synth_qwen(eps, model_id, device, dtype, check=True):
    """逐句合成到 build/qwen/out/<id>/t0000.wav …，和 Kaggle 取回的格式相同，render.py 直接拼接。
    每句旁边存一份文本，再跑时文本没变的句子直接跳过（中断后可以续跑）。"""
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    device, dt = pick_device(device, dtype)
    jobs = collect_qwen_jobs(eps)
    if not jobs:
        print("所有句子都已合成过，跳过 Qwen。")
        return

    t0 = time.time()
    print(f"加载 {model_id}（{device}，{str(dt).replace('torch.', '')}）…", flush=True)
    model = Qwen3TTSModel.from_pretrained(model_id, device_map=device, dtype=dt)
    prompts = {k: model.create_voice_clone_prompt(ref_audio=str(ROOT / v["ref_audio"]), ref_text=v["ref_text"])[0]
               for k, v in QW["voices"].items()}
    checker = make_checker(check)
    sampling = render.qwen_sampling()
    redo = []
    print(f"加载用时 {time.time() - t0:.0f} 秒，共 {len(jobs)} 句要合成", flush=True)

    t1, audio_s = time.time(), 0.0
    for n, (wav, txt, voice, text) in enumerate(jobs):
        # 中文约每秒 4 字、每秒 12 个 token，给两倍余量，防止某句不收尾一直生成
        cap = min(2048, len(text) * 6 + 60)

        def gen(seed, text=text, voice=voice, cap=cap):
            torch.manual_seed(seed)
            wavs, sr = model.generate_voice_clone(text=[text], language=voice_check.pick_language(text),
                                                  voice_clone_prompt=[prompts[voice]], max_new_tokens=cap, **sampling)
            return wavs[0], sr

        w, sr = checked(gen, checker, wav, voice, 1234 + n, redo)
        sf.write(str(wav), w, sr)
        txt.write_text(voice + "|" + text, encoding="utf-8")
        audio_s += len(w) / sr
        if n % 20 == 0 or n == len(jobs) - 1:
            spent = time.time() - t1
            print(f"  {n + 1}/{len(jobs)} 句，音频 {audio_s:.0f} 秒，用时 {spent:.0f} 秒"
                  f"（{spent / max(audio_s, 1):.1f} 倍于音频）", flush=True)
    report_redo(redo)
    if device.startswith("cuda"):
        torch.cuda.empty_cache()


# ---------- 渲染、上传、提交 ----------

def git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=check)


def commit_and_push(eps):
    titles = "；".join(ep["title"] for ep in eps)
    git("add", "episodes", "state")
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--cached", "--quiet"]).returncode == 0:
        print("没有要提交的改动。")
        return
    git("commit", "-q", "-m", f"新增 {len(eps)} 集（本地配音）：{titles}")
    for attempt in range(4):
        if git("pull", "--rebase", "-q", check=False).returncode == 0 and git("push", "-q", check=False).returncode == 0:
            print("已推送。Actions 会把这些集登记到 RSS 和网页播放器（不再配音）。")
            return
        time.sleep(5 * (attempt + 1))
    sys.exit("推送失败：请手动 git pull --rebase && git push")


def main():
    ap = argparse.ArgumentParser(description="本地配音并发布")
    ap.add_argument("--only", help="只做这一集")
    ap.add_argument("--file", help="对独立路径的样板 episode.json 配音（自动强制 --no-upload）")
    ap.add_argument("--engine", choices=["qwen", "mlx", "colab", "edge", "dummy"], default=None,
                    help="默认看 podcast.json 的 local_engine，没有再看 engine")
    ap.add_argument("--model", default=None, help="Qwen/MLX 模型，默认看 podcast.json")
    ap.add_argument("--gpu", default=None, choices=["T4", "L4", "G4", "A100", "H100"],
                    help="engine=colab 时使用的 Colab GPU（默认 T4）")
    ap.add_argument("--batch", type=int, default=None, help="engine=colab 时的并发句数上限（默认 8）")
    ap.add_argument("--device", default=None, help="cuda:0 / mps / cpu，默认自动")
    ap.add_argument("--dtype", default=None, choices=["bfloat16", "float16", "float32"])
    ap.add_argument("--no-check", action="store_true", help="不做合成后的音色检查（没装 sherpa-onnx 时用）")
    ap.add_argument("--no-upload", action="store_true", help="只生成 build/<id>.mp3，不上传、不提交")
    ap.add_argument("--no-push", action="store_true", help="上传并写 audio.json，但不提交推送")
    args = ap.parse_args()

    if args.file:
        args.no_upload = True
    engine = args.engine or render.CONFIG.get("local_engine") or render.CONFIG.get("engine", "edge")
    eps = pending(args.only, args.file)
    if not eps:
        print("没有待发布的集。")
        return
    print("本次：" + "，".join(ep["id"] for ep in eps), flush=True)
    for ep in eps:
        for w in render.lint(ep):
            print(f"  提醒 {ep['id']}：{w}")

    model_used = None
    if engine == "qwen":
        model_used = args.model or QW["model"]
        synth_qwen(eps, model_used, args.device, args.dtype, check=not args.no_check)
    elif engine == "mlx":
        model_used = args.model or QW.get("mlx_model", "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit")
        synth_mlx(eps, model_used, check=not args.no_check)
    elif engine == "colab":
        import colab_job
        model_used = args.model or QW["model"]
        colab_job.synth_colab(eps, gpu=args.gpu, batch=args.batch, model_id=model_used,
                              dtype=args.dtype, check=not args.no_check)
    backend = {"qwen": "files", "mlx": "files", "colab": "files", "edge": "edge", "dummy": "dummy"}[engine]

    for ep in eps:
        print(f"拼接 {ep['id']} …", flush=True)
        mp3, total, chapters = asyncio.run(render.render_episode(ep, backend))
        print(f"  {mp3}：{total / 60:.1f} 分钟，{len(chapters)} 章", flush=True)
        if args.no_upload:
            continue
        url = render.publish_release(ep, mp3)
        audio = {"url": url, "bytes": mp3.stat().st_size, "duration": round(total, 1), "chapters": chapters,
                 "engine": engine, "model": model_used,
                 "script_sha256": script_sha(ep["id"]),
                 "rendered_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        (render.EPISODES_DIR / ep["id"] / "audio.json").write_text(
            json.dumps(audio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  已上传：{url}", flush=True)

    if args.no_upload:
        print("试听文件在 build/ 下，没有上传。")
    elif not args.no_push:
        commit_and_push(eps)


if __name__ == "__main__":
    main()
