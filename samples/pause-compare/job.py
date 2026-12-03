#!/usr/bin/env python3
"""停顿、读音词典改前改后对比：同一段稿子按旧逻辑（同一人连续几句合并合成、统一停 0.3 秒）和
新逻辑（按句合成、按标点和换人插入不同停顿、读音词典）各合成一遍，用的是同一个 Qwen3-TTS 模型和参考音色。
在 GitHub Actions 里运行（.github/workflows/pause-compare.yml），结果放到 out/。"""
import asyncio, base64, json, re, shutil, subprocess, sys, tarfile, time, wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import render  # noqa: E402
import voice_check  # noqa: E402
from kaggle_job import kaggle, clean_env, kaggle_user, ref_payload  # noqa: E402

CFG = json.loads((HERE / "compare.json").read_text(encoding="utf-8"))
QW = render.CONFIG["qwen"]
OLD_TRIM = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04,areverse,"
            "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse")


def old_merge(ep):
    """改之前的 merge_turns：同一个人连续的几行直接拼起来合成，最多 90 字"""
    flat = []
    for ci, ch in enumerate(ep["chapters"]):
        for line in ch["lines"]:
            text = line.get("text", "").strip()
            if not text:
                continue
            prev = flat[-1] if flat else None
            if (prev and prev[0] == ci and prev[1]["speaker"] == line["speaker"] and "gap" not in line
                    and len(prev[1]["text"]) + len(text) <= 90):
                prev[1]["text"] += text
            else:
                flat.append((ci, dict(line, text=text)))
    return flat


def turns(flat):
    return [{"text": l["text"], "voice": l["speaker"] if l["speaker"] in QW["voices"] else next(iter(QW["voices"])),
             "lang": voice_check.pick_language(l["text"])} for _, l in flat]


def run_kaggle(episodes):
    jobs = {"model": QW["model"], "refs": ref_payload(), "dtype": QW.get("dtype", "float32"),
            "batch": QW.get("batch", 8), "batch_chars": QW.get("batch_chars", 320),
            "sampling": render.qwen_sampling(), "check": QW.get("voice_check", {}),
            "voice_check_py": (ROOT / "tools" / "voice_check.py").read_text(encoding="utf-8"),
            "episodes": episodes}
    slug = f"{kaggle_user()}/podcast-pause-compare"
    kdir = ROOT / "build" / "kaggle-cmp"
    kdir.mkdir(parents=True, exist_ok=True)
    code = (ROOT / "tools" / "kaggle" / "synth_template.py").read_text(encoding="utf-8")
    payload = base64.b64encode(json.dumps(jobs, ensure_ascii=False).encode("utf-8")).decode()
    (kdir / "synth.py").write_text(code.replace("__JOBS__", payload), encoding="utf-8")
    (kdir / "kernel-metadata.json").write_text(json.dumps({
        "id": slug, "title": "podcast-pause-compare", "code_file": "synth.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": QW.get("machine_shape", "NvidiaTeslaT4"),
        "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
    }), encoding="utf-8")
    print(kaggle("kernels", "push", "-p", str(kdir)))
    time.sleep(30)
    deadline = time.time() + 3 * 3600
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
                print(p.read_text(errors="ignore")[-8000:])
            sys.exit("Kaggle 运行失败或超时")
        time.sleep(60)
    dl = ROOT / "build" / "kaggle-cmp-out"
    kaggle("kernels", "output", slug, "-p", str(dl))
    with tarfile.open(dl / "out.tar") as tf:
        tf.extractall(ROOT / "build" / "qwen")
    print((render.QWEN_DIR / "stats.txt").read_text(encoding="utf-8"))


def render_old(ep_id, flat, out_mp3):
    """改之前的拼接：首尾裁到 -45dB、句尾留 0.08 秒，句间统一 0.3 秒，换章 1.2 秒"""
    tmp = ROOT / "build" / "cmp-old"
    tmp.mkdir(parents=True, exist_ok=True)
    parts, prev = [], None
    for i, (ci, _) in enumerate(flat):
        w = tmp / f"{ep_id}-{i:04d}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(render.QWEN_DIR / ep_id / f"t{i:04d}.wav"),
                        "-af", OLD_TRIM, "-ac", "1", "-ar", str(render.RATE), str(w)], check=True)
        if prev is not None:
            g = tmp / f"gap-{1.2 if ci != prev else 0.3}.wav"
            render.write_silence(g, 1.2 if ci != prev else 0.3)
            parts.append(g)
        parts.append(w)
        prev = ci
    lst = tmp / f"{ep_id}.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1", "-b:a", "64k",
                    str(out_mp3)], check=True)


def main():
    clean_env()
    src = json.loads((ROOT / "episodes" / CFG["episode"] / "episode.json").read_text(encoding="utf-8"))
    excerpt = dict(src, chapters=src["chapters"][:CFG["chapters"]])
    words = {"id": "cmp-words", "title": "读音对比", "chapters": [{"title": "读音", "lines": CFG["words"]}]}
    poly = {"id": "cmp-poly", "title": "多音字抽查", "chapters": [{"title": "多音字", "lines": CFG["polyphones"]}]}
    plan = [
        ("cmp-old", old_merge(excerpt)),
        ("cmp-new", render.merge_turns(dict(excerpt, id="cmp-new"))),
        ("cmp-words-old", [(0, dict(l, text=l["text"])) for l in CFG["words"]]),
        ("cmp-words-new", render.merge_turns(words)),
        ("cmp-poly", render.merge_turns(poly)),
    ]
    run_kaggle([{"id": i, "turns": turns(f)} for i, f in plan])

    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    names = {"cmp-old": "1-改前-停顿", "cmp-new": "2-改后-停顿", "cmp-words-old": "3-改前-大写单词",
             "cmp-words-new": "4-改后-大写单词", "cmp-poly": "5-多音字抽查"}
    for ep_id, flat in plan:
        mp3 = out / f"{names[ep_id]}.mp3"
        if ep_id.endswith("old"):
            render_old(ep_id, flat, mp3)
        else:
            ep = {"id": ep_id, "title": names[ep_id],
                  "chapters": [{"title": str(k), "lines": []} for k in range(max(c for c, _ in flat) + 1)]}
            built, _, _ = asyncio.run(render_flat(ep, flat))
            shutil.move(built, mp3)
    shutil.copy(render.QWEN_DIR / "stats.txt", out / "stats.txt")


async def render_flat(ep, flat):
    orig = render.merge_turns
    render.merge_turns = lambda _ep: flat
    try:
        return await render.render_episode(ep, "files")
    finally:
        render.merge_turns = orig


if __name__ == "__main__":
    main()
