#!/usr/bin/env python3
"""VoiceDesign 音色试听：把 samples/voicedesign/voices.json 交给 Kaggle 免费 GPU，
取回单人试听和主持人搭配对话，转成 MP3 放进 out/。在 GitHub Actions 里运行。"""
import asyncio, base64, json, shutil, subprocess, sys, tarfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render
from kaggle_job import kaggle, clean_env, kaggle_user

ROOT = render.ROOT
CFG = json.loads((ROOT / "samples" / "voicedesign" / "voices.json").read_text(encoding="utf-8"))


def main():
    clean_env()
    by_id = {v["id"]: v for v in CFG["voices"]}
    voices = [dict(id=v["id"], instruct=v["instruct"], ref_text=CFG["ref_text"][v["gender"]]) for v in CFG["voices"]]
    pairs = []
    for b, a in CFG["pairs"]:
        turns = [{"voice": b if l["speaker"] == "B" else a, "text": l["text"]} for l in CFG["dialogue"]]
        pairs.append({"id": f"{b}+{a}", "turns": turns})
    jobs = {"seed": CFG.get("seed", 1234), "voices": voices, "pairs": pairs}
    slug = f"{kaggle_user()}/podcast-qwen-voicedesign"
    kdir = ROOT / "build" / "kaggle-vd"
    kdir.mkdir(parents=True, exist_ok=True)
    code = (Path(__file__).parent / "kaggle" / "voicedesign_template.py").read_text(encoding="utf-8")
    payload = base64.b64encode(json.dumps(jobs, ensure_ascii=False).encode("utf-8")).decode()
    (kdir / "synth.py").write_text(code.replace("__JOBS__", payload), encoding="utf-8")
    (kdir / "kernel-metadata.json").write_text(json.dumps({
        "id": slug, "title": "podcast-qwen-voicedesign", "code_file": "synth.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
    }), encoding="utf-8")
    print(kaggle("kernels", "push", "-p", str(kdir)))
    time.sleep(30)
    deadline = time.time() + 5 * 3600
    while True:
        st = kaggle("kernels", "status", slug, check=False).strip()
        print(time.strftime("%H:%M"), st, flush=True)
        low = st.lower()
        if "complete" in low:
            break
        if "error" in low or "cancel" in low or time.time() > deadline:
            out = ROOT / "build" / "kaggle-log"
            kaggle("kernels", "output", slug, "-p", str(out), check=False)
            for p in out.glob("*.log"):
                print(p.read_text(errors="ignore")[-6000:])
            sys.exit("Kaggle 运行失败或超时")
        time.sleep(60)
    dl = ROOT / "build" / "kaggle-vd-out"
    kaggle("kernels", "output", slug, "-p", str(dl))
    src = ROOT / "build" / "vd"
    with tarfile.open(dl / "out.tar") as tf:
        tf.extractall(src)
    src = src / "out"
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    loud = "loudnorm=I=-16:TP=-1.5:LRA=11"
    for v in CFG["voices"]:
        name = f"单人-{v['id']}.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src / "solo" / f"{v['id']}.wav"),
                        "-af", loud, "-ar", "44100", "-ac", "1", "-b:a", "128k", str(out / name)], check=True)
    # 对话：逐句裁静音，句间留 0.35 秒，拼接后响度归一
    for p in pairs:
        d = src / "pairs" / p["id"]
        parts = sorted(d.glob("t*.wav"))
        lst = d / "list.txt"
        gap = d / "gap.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                        "-t", "0.35", str(gap)], check=True)
        trimmed = []
        for w in parts:
            t = w.with_suffix(".trim.wav")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(w), "-af", render.TRIM,
                            "-ar", "24000", "-ac", "1", str(t)], check=True)
            trimmed += [t, gap]
        lst.write_text("".join(f"file '{t}'\n" for t in trimmed), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-af", loud, "-ar", "44100", "-ac", "1", "-b:a", "128k",
                        str(out / f"对话-{p['id']}.mp3")], check=True)
    shutil.copy(src / "stats.txt", out / "stats.txt")
    print((out / "stats.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
