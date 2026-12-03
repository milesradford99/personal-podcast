#!/usr/bin/env python3
"""把待渲染的集交给 Kaggle 免费 GPU 用 Qwen3-TTS 合成，等它跑完，把逐句音频取回到 build/qwen/。
在 GitHub Actions 里运行，需要 KAGGLE_API_TOKEN（新令牌）或 KAGGLE_USERNAME+KAGGLE_KEY（旧版 kaggle.json）。
用法：python tools/kaggle_job.py            # 合成所有未发布的集
音色：podcast.json 的 qwen.voices，用 Base 模型克隆 voices/*.wav（VoiceDesign 设计的音色）。"""
import re
import argparse, base64, json, os, subprocess, sys, tarfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render
import voice_check

ROOT = render.ROOT
QW = render.CONFIG["qwen"]


def turns_for(ep, voices):
    return [{"text": line["text"], "voice": line["speaker"] if line["speaker"] in voices else next(iter(voices)),
             "lang": voice_check.pick_language(line["text"])}
            for _, line in render.merge_turns(ep)]


def ref_payload():
    """克隆参考音频（VoiceDesign 设计好的音色）转成 mp3 后随任务一起发给 Kaggle"""
    refs = {}
    for k, v in QW["voices"].items():
        flac = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ROOT / v["ref_audio"]),
                               "-ac", "1", "-ar", "24000", "-b:a", "96k", "-f", "mp3", "-"], capture_output=True, check=True).stdout
        refs[k] = {"audio": base64.b64encode(flac).decode(), "text": v["ref_text"]}
    return refs


def pending_episodes():
    done = {it["id"] for it in render.load_index()}
    eps = []
    for f in sorted(render.EPISODES_DIR.glob("*/episode.json")):
        ep = json.loads(f.read_text(encoding="utf-8"))
        if ep["id"] not in done and not render.prerendered(ep["id"]):  # 本地已配好音的集跳过
            eps.append((ep, QW["voices"]))
    return eps


def kaggle(*args, check=True):
    r = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"kaggle {' '.join(args)} 失败：{r.stderr or r.stdout}")
    return r.stdout


def push_kernel(kdir):
    # kaggle CLI 推送失败（例如并发 batch GPU 会话达上限）仍可能返回退出码 0，必须校验输出
    out = kaggle("kernels", "push", "-p", str(kdir)).strip()
    print(out, flush=True)
    low = out.lower()
    if "kernel push error" in low or "successfully pushed" not in low:
        sys.exit(f"Kaggle kernel 推送失败：{out}")


def clean_env():
    # Actions 会把没设置的 secret 变成空字符串，空变量会干扰 kaggle CLI 选认证方式
    for k in ("KAGGLE_USERNAME", "KAGGLE_KEY", "KAGGLE_API_TOKEN"):
        if not os.environ.get(k, "").strip():
            os.environ.pop(k, None)


def kaggle_user():
    u = os.environ.get("KAGGLE_USERNAME", "").strip()
    if u:
        return u
    import subprocess
    out = subprocess.run(["kaggle", "config", "view"], capture_output=True, text=True).stdout
    m = re.search(r"username:\s*(\S+)", out)
    if m and m.group(1).lower() != "none":
        return m.group(1)
    sys.exit("拿不到 Kaggle 用户名：请再加一个 KAGGLE_USERNAME secret")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="只合成指定 id（已发布的也行，用来试听）")
    ap.add_argument("--max-turns", type=int, help="每集只合成前几句（试跑用）")
    args = ap.parse_args()
    clean_env()
    if args.only:
        f = render.EPISODES_DIR / args.only / "episode.json"
        eps = [(json.loads(f.read_text(encoding="utf-8")), QW["voices"])]
    else:
        eps = pending_episodes()
    if not eps:
        print("没有待合成的集。")
        return
    jobs = {"model": QW["model"], "refs": ref_payload(),
            "dtype": QW.get("dtype", "float32"), "batch": QW.get("batch", 8), "batch_chars": QW.get("batch_chars", 320),
            "sampling": render.qwen_sampling(), "check": QW.get("voice_check", {}),
            "voice_check_py": (Path(__file__).parent / "voice_check.py").read_text(encoding="utf-8"),
            "episodes": [{"id": ep["id"], "turns": turns_for(ep, v)[:args.max_turns]} for ep, v in eps]}
    user = kaggle_user()
    slug = f"{user}/podcast-qwen-tts"
    kdir = ROOT / "build" / "kaggle"
    kdir.mkdir(parents=True, exist_ok=True)
    code = (Path(__file__).parent / "kaggle" / "synth_template.py").read_text(encoding="utf-8")
    payload = base64.b64encode(json.dumps(jobs, ensure_ascii=False).encode("utf-8")).decode()
    (kdir / "synth.py").write_text(code.replace("__JOBS__", payload), encoding="utf-8")
    (kdir / "kernel-metadata.json").write_text(json.dumps({
        "id": slug, "title": "podcast-qwen-tts", "code_file": "synth.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": QW.get("machine_shape", "NvidiaTeslaT4"),
        "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
    }), encoding="utf-8")
    print("Kaggle GPU 额度：", kaggle("quota", check=False).strip(), flush=True)
    push_kernel(kdir)
    time.sleep(30)
    deadline = time.time() + 5 * 3600
    while True:
        st = kaggle("kernels", "status", slug, check=False).strip()
        print(time.strftime("%H:%M"), st, flush=True)
        low = st.lower()
        if "complete" in low:
            break
        if "error" in low or "cancel" in low:
            out = ROOT / "build" / "kaggle-log"
            kaggle("kernels", "output", slug, "-p", str(out), check=False)
            for p in out.glob("*.log"):
                print(p.read_text(errors="ignore")[-12000:])
            sys.exit("Kaggle 运行失败")
        if time.time() > deadline:
            sys.exit("Kaggle 超时")
        time.sleep(60)
    dl = ROOT / "build" / "kaggle-out"
    kaggle("kernels", "output", slug, "-p", str(dl))
    with tarfile.open(dl / "out.tar") as tf:
        tf.extractall(ROOT / "build" / "qwen")
    print((ROOT / "build" / "qwen" / "out" / "stats.txt").read_text(encoding="utf-8"))
    qc = ROOT / "build" / "qwen" / "out" / "qc.json"
    if qc.exists():
        for q in json.loads(qc.read_text(encoding="utf-8")):
            print(f"音色重合成 {q['id']} t{q['turn']:04d} {q['voice']} {q['tries']}{'' if q['ok'] else ' 仍不达标'}：{q['text']}")
    print("Kaggle GPU 额度：", kaggle("quota", check=False).strip(), flush=True)


if __name__ == "__main__":
    main()
