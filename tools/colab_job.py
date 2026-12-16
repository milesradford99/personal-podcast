#!/usr/bin/env python3
"""通过官方 google-colab-cli 把待渲染的集交给 Colab GPU（默认 L4）用 Qwen3-TTS 批量合成，
把逐句音频取回到 build/qwen/out/<id>/t0000.wav …，并自动销毁 Colab 实例避免空烧算力点。

用法：
  python3 tools/colab_job.py                                # 合成所有未发布的集（默认 L4，batch=8）
  python3 tools/colab_job.py --only <id> --max-turns 8      # 只试跑前 8 句
  python3 tools/colab_job.py --gpu G4 --batch 12            # 换用 G4 GPU 和更大 batch
  python3 tools/local_publish.py --engine colab             # Colab 配音 + 本地拼接 + 上传 Release + 推送

前置条件：
  uv tool install google-colab-cli
  首次运行 colab 命令时会自动弹出浏览器完成一次 Google OAuth2 登录，之后本地和定时任务均可无头运行。
"""
import argparse
import base64
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kaggle_job  # noqa: E402
import render  # noqa: E402
import voice_check  # noqa: E402

ROOT = render.ROOT
QW = render.CONFIG["qwen"]
COLAB_CFG = QW.get("colab", {})

REMOTE_WORKER = r'''
import base64, json, os, subprocess, sys, tarfile, time, urllib.request
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
try:
    import qwen_tts, sherpa_onnx, soundfile as sf
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "qwen-tts", "sherpa-onnx", "soundfile"], check=True)
    import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

W = "/content/colab_tts"
os.makedirs(f"{W}/refs", exist_ok=True)
os.makedirs(f"{W}/models", exist_ok=True)
os.makedirs(f"{W}/out", exist_ok=True)

JOBS = json.load(open("/content/colab_tts_jobs.json", encoding="utf-8"))
open(f"{W}/voice_check.py", "w", encoding="utf-8").write(JOBS["voice_check_py"])
sys.path.insert(0, W)
import voice_check

for k, r in JOBS["refs"].items():
    open(f"{W}/refs/{k}.mp3", "wb").write(base64.b64decode(r["audio"]))

QC = JOBS.get("check", {})
checker = None
if QC.get("enabled", True):
    if not os.path.exists(f"{W}/models/spk.onnx"):
        urllib.request.urlretrieve(voice_check.MODEL_URL, f"{W}/models/spk.onnx")
    checker = voice_check.VoiceChecker(
        {k: f"{W}/refs/{k}.mp3" for k in JOBS["refs"]},
        model_path=f"{W}/models/spk.onnx",
    )

gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
req_dtype = JOBS.get("dtype")
if req_dtype:
    dtype = getattr(torch, req_dtype)
elif torch.cuda.is_available() and torch.cuda.is_bf16_supported():
    dtype = torch.bfloat16
else:
    dtype = torch.float32
device = "cuda:0" if torch.cuda.is_available() else "cpu"
print(f"GPU: {gpu_name}, dtype: {dtype}", flush=True)

t0 = time.time()
model = Qwen3TTSModel.from_pretrained(JOBS["model"], device_map=device, dtype=dtype)
load_s = time.time() - t0
print(f"模型加载用时 {load_s:.1f} 秒", flush=True)

prompts = {
    k: model.create_voice_clone_prompt(ref_audio=f"{W}/refs/{k}.mp3", ref_text=r["text"])[0]
    for k, r in JOBS["refs"].items()
}
SAMPLING = JOBS.get("sampling", {})

items = []
for ep in JOBS["episodes"]:
    os.makedirs(f"{W}/out/{ep['id']}", exist_ok=True)
    for t in ep["turns"]:
        items.append((ep["id"], t["index"], t))

items.sort(key=lambda x: len(x[2]["text"]))
bs = max(1, int(JOBS.get("batch", 8)))
max_chars = max(50, int(JOBS.get("batch_chars", 400)))
batches, cur = [], []
for it in items:
    if cur and (len(cur) >= bs or sum(len(c[2]["text"]) for c in cur) + len(it[2]["text"]) > max_chars):
        batches.append(cur)
        cur = []
    cur.append(it)
if cur:
    batches.append(cur)

print(f"共 {len(items)} 句，分成 {len(batches)} 批（batch<={bs}, batch_chars<={max_chars}）", flush=True)

t1, audio_s = time.time(), 0.0
qc_log, sims = [], []

def cap(batch):
    return min(2048, max(len(t["text"]) for _, _, t in batch) * 6 + 60)

def gen(batch, seed):
    torch.manual_seed(seed)
    return model.generate_voice_clone(
        text=[t["text"] for _, _, t in batch],
        language=[t["lang"] for _, _, t in batch],
        voice_clone_prompt=[prompts[t["voice"]] for _, _, t in batch],
        max_new_tokens=cap(batch),
        **SAMPLING,
    )

def one(it):
    def g(seed):
        w, sr = gen([it], seed)
        return w[0], sr
    return g

def synth(batch, seed):
    global audio_s
    try:
        wavs, sr = gen(batch, seed)
    except torch.OutOfMemoryError:
        torch.cuda.empty_cache()
        if len(batch) == 1:
            raise
        print(f"显存不够，{len(batch)} 句拆成两半重试", flush=True)
        h = len(batch) // 2
        synth(batch[:h], seed)
        synth(batch[h:], seed + 7919)
        return
    for it, w in zip(batch, wavs):
        eid, idx, t = it
        if checker:
            w, sr, tries, ok = voice_check.synth_checked(
                one(it), checker, t["voice"], seed + 104729 * (idx + 1),
                retries=QC.get("retries", 3), first=(w, sr),
            )
            if tries[-1] is not None:
                sims.append(max(x for x in tries if x is not None))
            if len(tries) > 1:
                qc_log.append({
                    "id": eid, "turn": idx, "voice": t["voice"],
                    "text": t["text"][:40], "tries": tries, "ok": ok,
                })
                print(f"  {eid} t{idx:04d} 音色重合成 {len(tries) - 1} 次，相似度 {tries}"
                      f"{'' if ok else '（仍不达标，留最像的一次）'}", flush=True)
        sf.write(f"{W}/out/{eid}/t{idx:04d}.wav", w, sr)
        audio_s += len(w) / sr
    del wavs
    torch.cuda.empty_cache()

for b, batch in enumerate(batches):
    tb = time.time()
    synth(batch, 1234 + b)
    spent = time.time() - t1
    print(f"批 {b + 1}/{len(batches)}（{len(batch)} 句，本批 {time.time() - tb:.1f}s）| "
          f"累计音频 {audio_s:.1f}s，用时 {spent:.1f}s（RTF {spent / max(audio_s, 0.1):.2f}x）", flush=True)

synth_s = time.time() - t1
rtf = synth_s / max(audio_s, 0.1)
line = (
    f"Colab {gpu_name} ({str(dtype).replace('torch.', '')}, batch<={bs}): "
    f"加载 {load_s:.1f}s，音频 {audio_s:.1f}s，合成 {synth_s:.1f}s（RTF {rtf:.2f}x / {1/max(rtf, 1e-6):.2f}x 实时），"
    f"{len(items)} 句，重合成 {len(qc_log)} 句，仍不达标 {sum(not q['ok'] for q in qc_log)} 句"
)
if sims:
    sims.sort()
    line += f"，声纹相似度 最低 {sims[0]:.2f} 中位 {sims[len(sims) // 2]:.2f}"
print("\n=== COLAB BENCHMARK ===\n" + line, flush=True)
open(f"{W}/out/stats.txt", "w", encoding="utf-8").write(line + "\n")
json.dump(qc_log, open(f"{W}/out/qc.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

with tarfile.open(f"{W}/out.tar", "w") as tf:
    tf.add(f"{W}/out", arcname="out")
print("COLAB_DONE", flush=True)
'''


def _find_colab():
    exe = shutil.which("colab")
    if not exe:
        sys.exit("找不到 colab 命令，请先安装：uv tool install google-colab-cli")
    return exe


def _run_colab(*args, check=True, capture=False):
    cmd = [_find_colab(), *args]
    if capture:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if check and r.returncode != 0:
            sys.exit(f"colab {' '.join(args)} 失败：\n{r.stderr or r.stdout}")
        return r.stdout
    r = subprocess.run(cmd)
    if check and r.returncode != 0:
        sys.exit(f"colab {' '.join(args)} 失败（退出码 {r.returncode}）")
    return ""


def _collect_pending_turns(eps, max_turns=None, force=False):
    """按 build/qwen/out/<id>/t*.txt 跳过已合成的句子，返回发给 Colab 的任务列表和待写回的 txt 映射。"""
    ep_payloads = []
    txt_records = []
    for ep in eps:
        out_dir = render.QWEN_DIR / ep["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        turns = kaggle_job.turns_for(ep, QW["voices"])
        if max_turns is not None:
            turns = turns[:max_turns]
        todo = []
        for idx, t in enumerate(turns):
            wav = out_dir / f"t{idx:04d}.wav"
            txt = out_dir / f"t{idx:04d}.txt"
            sig = t["voice"] + "|" + t["text"]
            if not force and wav.exists() and txt.exists() and txt.read_text(encoding="utf-8") == sig:
                continue
            todo.append({"index": idx, **t})
            txt_records.append((wav, txt, sig))
        if max_turns is None:
            # 稿子改短了，删掉多出来的旧句子
            for p in out_dir.glob("t*.*"):
                if p.stem[1:].isdigit() and int(p.stem[1:]) >= len(turns):
                    p.unlink()
        if todo:
            ep_payloads.append({"id": ep["id"], "turns": todo})
    return ep_payloads, txt_records


def synth_colab(
    eps,
    gpu=None,
    batch=None,
    batch_chars=None,
    model_id=None,
    dtype=None,
    check=True,
    max_turns=None,
    force=False,
    session_name=None,
):
    gpu = (gpu or COLAB_CFG.get("gpu", "T4")).upper()
    batch = batch if batch is not None else int(COLAB_CFG.get("batch", 8))
    batch_chars = batch_chars if batch_chars is not None else int(COLAB_CFG.get("batch_chars", 400))
    model_id = model_id or QW["model"]

    ep_payloads, txt_records = _collect_pending_turns(eps, max_turns=max_turns, force=force)
    if not ep_payloads:
        print("所有句子都已合成过，跳过 Colab。")
        return

    total_turns = sum(len(e["turns"]) for e in ep_payloads)
    print(f"准备发送到 Colab {gpu}：{len(ep_payloads)} 集，共 {total_turns} 句（batch<={batch}）", flush=True)

    usage_before = _run_colab("usage", check=False, capture=True).strip()
    if usage_before:
        print("Colab 算力点（运行前）：\n" + usage_before, flush=True)

    jobs = {
        "model": model_id,
        "refs": kaggle_job.ref_payload(),
        "dtype": dtype,
        "batch": batch,
        "batch_chars": batch_chars,
        "sampling": render.qwen_sampling(),
        "check": {**QW.get("voice_check", {}), "enabled": bool(check and QW.get("voice_check", {}).get("enabled", True))},
        "voice_check_py": (Path(__file__).parent / "voice_check.py").read_text(encoding="utf-8"),
        "episodes": ep_payloads,
    }

    session = session_name or f"podcast-tts-{int(time.time()) % 100000}"
    created = False
    try:
        if not session_name:
            print(f"创建 Colab {gpu} 实例（session={session}）…", flush=True)
            _run_colab("new", "-s", session, "--gpu", gpu)
        else:
            print(f"复用已有 Colab 实例（session={session}）…", flush=True)
        created = True

        with tempfile.TemporaryDirectory(prefix="colab-tts-") as td:
            td_path = Path(td)
            jobs_file = td_path / "jobs.json"
            worker_file = td_path / "worker.py"
            jobs_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
            worker_file.write_text(REMOTE_WORKER, encoding="utf-8")

            print(f"上传任务配置（{jobs_file.stat().st_size / 1024:.0f} KB）…", flush=True)
            _run_colab("upload", "-s", session, str(jobs_file), "/content/colab_tts_jobs.json")

            print("开始在 Colab GPU 上合成（如未装依赖会自动安装）…", flush=True)
            _run_colab("exec", "-s", session, "--timeout", "900", "-f", str(worker_file))

            dl_tar = td_path / "out.tar"
            print("下载合成结果 out.tar …", flush=True)
            _run_colab("download", "-s", session, "/content/colab_tts/out.tar", str(dl_tar))

            out_root = ROOT / "build" / "qwen"
            out_root.mkdir(parents=True, exist_ok=True)
            with tarfile.open(dl_tar) as tf:
                tf.extractall(out_root, filter="data")

        # 写回每句对应的 .txt 签名，方便断点续跑
        for wav, txt, sig in txt_records:
            if wav.exists():
                txt.write_text(sig, encoding="utf-8")

        stats_file = render.QWEN_DIR / "stats.txt"
        if stats_file.exists():
            print(stats_file.read_text(encoding="utf-8").strip(), flush=True)
        qc_file = render.QWEN_DIR / "qc.json"
        if qc_file.exists():
            for q in json.loads(qc_file.read_text(encoding="utf-8")):
                print(f"音色重合成 {q['id']} t{q['turn']:04d} {q['voice']} {q['tries']}"
                      f"{'' if q['ok'] else ' 仍不达标'}：{q['text']}", flush=True)
    finally:
        if created:
            print(f"释放 Colab 实例（session={session}）…", flush=True)
            _run_colab("stop", "-s", session, check=False)
            usage_after = _run_colab("usage", check=False, capture=True).strip()
            if usage_after:
                print("Colab 算力点（运行后）：\n" + usage_after, flush=True)


def main():
    ap = argparse.ArgumentParser(description="通过 google-colab-cli 调用 Colab GPU 批量配音")
    ap.add_argument("--only", help="只合成指定 id（已发布的也行，用来试听/测速）")
    ap.add_argument("--max-turns", type=int, help="每集只合成前几句（试跑用）")
    ap.add_argument("--gpu", default=None, choices=["T4", "L4", "G4", "A100", "H100"], help="Colab GPU 型号（默认 T4；注：colab-cli v0.8.1 在 L4/G4/A100 上存在上游 503 bug）")
    ap.add_argument("--batch", type=int, default=None, help="并发句数上限（默认 8）")
    ap.add_argument("--batch-chars", type=int, default=None, help="每批总字数上限（默认 400）")
    ap.add_argument("--model", default=None, help="覆盖模型 ID")
    ap.add_argument("--dtype", default=None, choices=["bfloat16", "float16", "float32"], help="覆盖精度（默认 L4/G4/A100 自动 bfloat16）")
    ap.add_argument("--no-check", action="store_true", help="跳过声纹音色检查")
    ap.add_argument("--force", action="store_true", help="忽略本地缓存，强制重合成")
    ap.add_argument("--session", default=None, help="复用已有的 Colab session 名称（跑完仍会自动 stop）")
    args = ap.parse_args()

    if args.only:
        f = render.EPISODES_DIR / args.only / "episode.json"
        if not f.exists():
            sys.exit(f"找不到 {f}")
        eps = [json.loads(f.read_text(encoding="utf-8"))]
    else:
        eps = [ep for ep, _ in kaggle_job.pending_episodes()]
    if not eps:
        print("没有待合成的集。")
        return

    synth_colab(
        eps,
        gpu=args.gpu,
        batch=args.batch,
        batch_chars=args.batch_chars,
        model_id=args.model,
        dtype=args.dtype,
        check=not args.no_check,
        max_turns=args.max_turns,
        force=args.force,
        session_name=args.session,
    )


if __name__ == "__main__":
    main()
