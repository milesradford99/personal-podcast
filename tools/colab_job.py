#!/usr/bin/env python3
"""通过官方 google-colab-cli 把待渲染的集交给 Colab GPU（默认 T4）用 Qwen3-TTS 批量合成，
把逐句音频增量取回到 build/qwen/out/<id>/t0000.wav …，并自动销毁 Colab 实例避免空烧算力点。

长集稳定性架构（彻底解决长连接 WebSocket 15-20 分钟断线、内核卡死、SSL 抖动、实例抢占）：
  1. 脱离 WebSocket 后台运行：colab exec 只用 <1 秒在远端以独立进程拉起 worker.py 并立即返回，
     Jupyter 内核始终空闲，不再维持数十分钟的长连接 WebSocket。
  2. 分块增量落盘与拉取：远端每合成完 40 句（约 3-4 分钟）就原子打包一个 chunk_XXXX.tar 并更新
     status.json；本机每 20 秒通过短 HTTP colab download 轮询并立刻拉回落盘，断线最多损失几分钟。
  3. 全命令硬超时 + 自动重试：每次 colab upload / download / exec / stop 均有严格超时和退避重试，
     绝不卡死。
  4. 会话级自动恢复：若远端实例异常退出或失联，自动销毁旧实例并新开实例续跑剩余未完成句子，
     单条命令即可无人值守跑完 1.5 小时（800 句）长播客。

用法：
  python3 tools/colab_job.py                                # 合成所有未发布的集（默认 T4，batch=8）
  python3 tools/colab_job.py --only <id> --max-turns 8      # 只试跑前 8 句
  python3 tools/colab_job.py --gpu L4 --batch 8             # 指定 GPU 和并发句数
  python3 tools/local_publish.py --engine colab             # Colab 配音 + 本地拼接 + 上传 Release + 推送
"""
import argparse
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

ROOT = render.ROOT
QW = render.CONFIG["qwen"]
COLAB_CFG = QW.get("colab", {})

# 在 Colab VM 上以独立后台进程运行的合成脚本（完全不依赖 Jupyter WebSocket 连接）
REMOTE_WORKER = r'''
import base64, json, os, subprocess, sys, tarfile, time, traceback, urllib.request

os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
W = "/content/colab_tts"
CHUNKS_DIR = f"{W}/chunks"
os.makedirs(f"{W}/refs", exist_ok=True)
os.makedirs(f"{W}/models", exist_ok=True)
os.makedirs(f"{W}/out", exist_ok=True)
os.makedirs(CHUNKS_DIR, exist_ok=True)

STATUS_PATH = f"{W}/status.json"
status = {
    "state": "running",
    "phase": "init",
    "pid": os.getpid(),
    "done": 0,
    "total": 0,
    "audio_s": 0.0,
    "synth_s": 0.0,
    "ready_chunks": [],
    "last_msg": "启动中…",
    "error": None,
    "updated_at": time.time(),
}


def save_status(**kwargs):
    status.update(kwargs)
    status["updated_at"] = time.time()
    tmp = STATUS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False)
    os.replace(tmp, STATUS_PATH)


def main():
    save_status(phase="pip_install", last_msg="检查并安装依赖…")
    try:
        import qwen_tts, sherpa_onnx, soundfile as sf  # noqa: F401
    except ImportError:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "qwen-tts", "sherpa-onnx", "soundfile"],
            check=True,
        )
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    JOBS = json.load(open("/content/colab_tts_jobs.json", encoding="utf-8"))
    with open(f"{W}/voice_check.py", "w", encoding="utf-8") as f:
        f.write(JOBS["voice_check_py"])
    sys.path.insert(0, W)
    import voice_check

    for k, r in JOBS["refs"].items():
        with open(f"{W}/refs/{k}.mp3", "wb") as f:
            f.write(base64.b64decode(r["audio"]))

    QC = JOBS.get("check", {})
    checker = None
    if QC.get("enabled", True):
        save_status(phase="load_checker", last_msg="加载声纹质检模型…")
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

    save_status(phase="load_model", last_msg=f"在 {gpu_name} ({str(dtype).replace('torch.', '')}) 加载模型…")
    t0 = time.time()
    model = Qwen3TTSModel.from_pretrained(JOBS["model"], device_map=device, dtype=dtype)
    load_s = time.time() - t0
    print(f"GPU: {gpu_name}, dtype: {dtype}, 模型加载用时 {load_s:.1f} 秒", flush=True)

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
    chunk_size = max(1, int(JOBS.get("chunk_size", 40)))

    batches, cur = [], []
    for it in items:
        if cur and (len(cur) >= bs or sum(len(c[2]["text"]) for c in cur) + len(it[2]["text"]) > max_chars):
            batches.append(cur)
            cur = []
        cur.append(it)
    if cur:
        batches.append(cur)

    save_status(
        phase="synthesizing",
        total=len(items),
        last_msg=f"开始合成：共 {len(items)} 句，{len(batches)} 批（{gpu_name}, batch<={bs}）",
    )

    t1, audio_s, done_cnt = time.time(), 0.0, 0
    qc_log, sims = [], []
    pending_files = []  # [(abs_path, arcname)]
    chunk_idx = 0

    def flush_chunk(extra_files=None):
        nonlocal chunk_idx, pending_files
        files = list(pending_files) + (list(extra_files) if extra_files else [])
        if not files:
            return
        name = f"chunk_{chunk_idx:04d}.tar"
        tmp = f"{CHUNKS_DIR}/{name}.tmp"
        dst = f"{CHUNKS_DIR}/{name}"
        with tarfile.open(tmp, "w") as tf:
            for abs_p, arc in files:
                tf.add(abs_p, arcname=arc)
        os.replace(tmp, dst)
        pending_files = []
        chunk_idx += 1
        status["ready_chunks"].append(name)
        save_status()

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
        nonlocal audio_s, done_cnt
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
            out_wav = f"{W}/out/{eid}/t{idx:04d}.wav"
            sf.write(out_wav, w, sr)
            pending_files.append((out_wav, f"out/{eid}/t{idx:04d}.wav"))
            audio_s += len(w) / sr
            done_cnt += 1
        del wavs
        torch.cuda.empty_cache()

    for b, batch in enumerate(batches):
        tb = time.time()
        synth(batch, 1234 + b)
        spent = time.time() - t1
        msg = (
            f"批 {b + 1}/{len(batches)}（{len(batch)} 句，{time.time() - tb:.1f}s）| "
            f"{done_cnt}/{len(items)} 句，音频 {audio_s:.1f}s，用时 {spent:.1f}s（RTF {spent / max(audio_s, 0.1):.2f}x）"
        )
        print(msg, flush=True)
        save_status(done=done_cnt, audio_s=round(audio_s, 1), synth_s=round(spent, 1), last_msg=msg)
        if len(pending_files) >= chunk_size:
            flush_chunk()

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
    stats_path = f"{W}/out/stats.txt"
    qc_path = f"{W}/out/qc.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        f.write(line + "\n")
    with open(qc_path, "w", encoding="utf-8") as f:
        json.dump(qc_log, f, ensure_ascii=False, indent=1)
    flush_chunk(extra_files=[(stats_path, "out/stats.txt"), (qc_path, "out/qc.json")])
    save_status(state="done", phase="done", done=done_cnt, audio_s=round(audio_s, 1), synth_s=round(synth_s, 1), last_msg=line)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err = traceback.format_exc()
        print(err, flush=True)
        save_status(state="error", phase="error", error=err[-4000:], last_msg="远端合成异常退出")
        sys.exit(1)
'''

LAUNCH_SNIPPET = r'''
import os, subprocess, sys
os.makedirs("/content/colab_tts", exist_ok=True)
with open("/content/colab_tts/worker.log", "w", encoding="utf-8") as log:
    p = subprocess.Popen(
        [sys.executable, "-u", "/content/colab_tts_worker.py"],
        stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True, close_fds=True,
    )
print(f"LAUNCHED_PID={p.pid}", flush=True)
'''


def _find_colab():
    exe = shutil.which("colab")
    if not exe:
        sys.exit("找不到 colab 命令，请先安装：uv tool install google-colab-cli")
    return exe


def _run_colab(*args, timeout=60, retries=1, capture=True):
    """执行 colab CLI 命令，强制硬超时并支持退避重试。返回 (ok, stdout_or_stderr)。"""
    exe = _find_colab()
    last_err = ""
    for attempt in range(retries):
        try:
            r = subprocess.run(
                [exe, *args],
                capture_output=capture,
                text=True,
                timeout=timeout,
            )
            out = ((r.stdout or "") + ("\n" + r.stderr if r.stderr else "")).strip()
            if r.returncode == 0:
                return True, out
            last_err = out or f"退出码 {r.returncode}"
        except subprocess.TimeoutExpired:
            last_err = f"命令超时（>{timeout}s）"
        if attempt + 1 < retries:
            time.sleep(min(15, 3 * (attempt + 1)))
    return False, last_err


def _stop_session(session):
    _run_colab("stop", "-s", session, timeout=30, retries=2, capture=True)


def _collect_pending_turns(eps, max_turns=None, force=False):
    """按 build/qwen/out/<id>/t*.txt 跳过已合成的句子，返回发给 Colab 的任务列表和待写回的 txt 映射。"""
    ep_payloads = []
    txt_records = {}  # (ep_id, idx) -> (wav, txt, sig)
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
            if wav.exists():
                wav.unlink()  # 避免旧稿残留音频被误认成新句子
            todo.append({"index": idx, **t})
            txt_records[(ep["id"], idx)] = (wav, txt, sig)
        if max_turns is None:
            for p in out_dir.glob("t*.*"):
                if p.stem[1:].isdigit() and int(p.stem[1:]) >= len(turns):
                    p.unlink()
        if todo:
            ep_payloads.append({"id": ep["id"], "turns": todo})
    return ep_payloads, txt_records


def _extract_chunk(tar_path, txt_records):
    """解压单个增量 chunk tar 到 build/qwen/ 并立即写入对应句子的 .txt 校验文件。"""
    out_root = ROOT / "build" / "qwen"
    out_root.mkdir(parents=True, exist_ok=True)
    extracted = 0
    with tarfile.open(tar_path) as tf:
        tf.extractall(out_root, filter="data")
    for (ep_id, idx), (wav, txt, sig) in list(txt_records.items()):
        if wav.exists():
            txt.write_text(sig, encoding="utf-8")
            del txt_records[(ep_id, idx)]
            extracted += 1
    return extracted


def _run_one_session(
    ep_payloads,
    txt_records,
    *,
    gpu,
    batch,
    batch_chars,
    chunk_size,
    model_id,
    dtype,
    check,
    session_name=None,
    poll_interval=20,
    stall_timeout=600,
):
    """在单个 Colab 会话上以脱离 WebSocket 的后台模式运行，并增量拉取每个完成的 chunk。"""
    jobs = {
        "model": model_id,
        "refs": kaggle_job.ref_payload(),
        "dtype": dtype,
        "batch": batch,
        "batch_chars": batch_chars,
        "chunk_size": chunk_size,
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
            ok, out = _run_colab("new", "-s", session, "--gpu", gpu, timeout=180, retries=2)
            if not ok:
                raise RuntimeError(f"创建 Colab {gpu} 实例失败：{out}")
        else:
            print(f"复用已有 Colab 实例（session={session}）…", flush=True)
        created = True

        with tempfile.TemporaryDirectory(prefix="colab-tts-") as td:
            td_path = Path(td)
            jobs_file = td_path / "jobs.json"
            worker_file = td_path / "worker.py"
            launch_file = td_path / "launch.py"
            hb_file = td_path / "hb.py"
            jobs_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
            worker_file.write_text(REMOTE_WORKER, encoding="utf-8")
            launch_file.write_text(LAUNCH_SNIPPET, encoding="utf-8")
            hb_file.write_text("print('ALIVE')\n", encoding="utf-8")

            print(f"上传任务与后台脚本（{jobs_file.stat().st_size / 1024:.0f} KB）…", flush=True)
            ok, out = _run_colab("upload", "-s", session, str(jobs_file), "/content/colab_tts_jobs.json", timeout=90, retries=3)
            if not ok:
                raise RuntimeError(f"上传 jobs.json 失败：{out}")
            ok, out = _run_colab("upload", "-s", session, str(worker_file), "/content/colab_tts_worker.py", timeout=60, retries=3)
            if not ok:
                raise RuntimeError(f"上传 worker.py 失败：{out}")

            print("启动远端后台合成进程（脱离 WebSocket 长连接）…", flush=True)
            ok, out = _run_colab("exec", "-s", session, "--timeout", "30", "-f", str(launch_file), timeout=45, retries=3)
            if not ok or "LAUNCHED_PID=" not in out:
                raise RuntimeError(f"启动远端后台进程失败：{out}")

            downloaded_chunks = set()
            last_msg = ""
            last_progress_ts = time.time()
            last_heartbeat_ts = time.time()
            consec_poll_err = 0
            status_local = td_path / "status.json"

            while True:
                time.sleep(poll_interval)

                # 每 3 分钟发一次 <1 秒轻量心跳，保证 Colab 后端识别内核活跃不休眠
                if time.time() - last_heartbeat_ts >= 180:
                    _run_colab("exec", "-s", session, "--timeout", "15", "-f", str(hb_file), timeout=25, retries=1)
                    last_heartbeat_ts = time.time()

                ok, err = _run_colab(
                    "download", "-s", session, "/content/colab_tts/status.json", str(status_local),
                    timeout=45, retries=3,
                )
                if not ok or not status_local.exists():
                    consec_poll_err += 1
                    print(f"  [轮询告警 {consec_poll_err}/5] 读取 status.json 失败：{err[:160]}", flush=True)
                    if consec_poll_err >= 5:
                        raise RuntimeError(f"连续 5 次无法连接 Colab 实例：{err}")
                    continue
                consec_poll_err = 0

                try:
                    st = json.loads(status_local.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    continue

                msg = st.get("last_msg", "")
                if msg and msg != last_msg:
                    print(f"  [Colab] {msg}", flush=True)
                    last_msg = msg
                    last_progress_ts = time.time()

                # 立即拉取所有新生成的 chunk，做到边算边落盘
                for cname in st.get("ready_chunks", []):
                    if cname in downloaded_chunks:
                        continue
                    c_local = td_path / cname
                    ok_dl, err_dl = _run_colab(
                        "download", "-s", session, f"/content/colab_tts/chunks/{cname}", str(c_local),
                        timeout=120, retries=4,
                    )
                    if ok_dl and c_local.exists():
                        n_ext = _extract_chunk(c_local, txt_records)
                        downloaded_chunks.add(cname)
                        last_progress_ts = time.time()
                        print(f"  [已落盘] {cname}（+{n_ext} 句，剩余 {len(txt_records)} 句）", flush=True)
                    else:
                        print(f"  [下载重试] {cname} 暂未拉回：{err_dl[:120]}", flush=True)

                state = st.get("state")
                if state == "done":
                    # 确保最后一个 chunk 全部落盘
                    missing_chunks = [c for c in st.get("ready_chunks", []) if c not in downloaded_chunks]
                    for cname in missing_chunks:
                        c_local = td_path / cname
                        ok_dl, err_dl = _run_colab(
                            "download", "-s", session, f"/content/colab_tts/chunks/{cname}", str(c_local),
                            timeout=120, retries=4,
                        )
                        if ok_dl and c_local.exists():
                            _extract_chunk(c_local, txt_records)
                            downloaded_chunks.add(cname)
                    return

                if state == "error":
                    raise RuntimeError(f"远端合成报错：\n{st.get('error') or msg}")

                # 防止静默卡死（装依赖/下模型阶段宽限 10 分钟，合成阶段宽限 stall_timeout）
                limit = max(stall_timeout, 600) if st.get("phase") in ("pip_install", "load_model") else stall_timeout
                if time.time() - last_progress_ts > limit:
                    raise RuntimeError(f"远端超过 {limit} 秒无新进展（阶段：{st.get('phase')}）")
    finally:
        if created:
            print(f"释放 Colab 实例（session={session}）…", flush=True)
            _stop_session(session)


def synth_colab(
    eps,
    gpu=None,
    batch=None,
    batch_chars=None,
    chunk_size=None,
    model_id=None,
    dtype=None,
    check=True,
    max_turns=None,
    force=False,
    session_name=None,
    max_retries=4,
):
    gpu = (gpu or COLAB_CFG.get("gpu", "T4")).upper()
    batch = batch if batch is not None else int(COLAB_CFG.get("batch", 8))
    batch_chars = batch_chars if batch_chars is not None else int(COLAB_CFG.get("batch_chars", 400))
    chunk_size = chunk_size if chunk_size is not None else int(COLAB_CFG.get("chunk_size", 40))
    model_id = model_id or QW["model"]

    ok_u, usage_before = _run_colab("usage", timeout=30, retries=2)
    if ok_u and usage_before:
        print("Colab 算力点（运行前）：\n" + usage_before, flush=True)

    cur_force = force
    cur_session = session_name
    for attempt in range(1, max_retries + 1):
        ep_payloads, txt_records = _collect_pending_turns(eps, max_turns=max_turns, force=cur_force)
        cur_force = False  # 重试会话时只补未落盘的剩余句子
        if not ep_payloads:
            print("所有句子都已合成并落盘。")
            break

        total_turns = sum(len(e["turns"]) for e in ep_payloads)
        print(
            f"准备发送到 Colab {gpu}（第 {attempt}/{max_retries} 轮）："
            f"{len(ep_payloads)} 集，共 {total_turns} 句（batch<={batch}，每 {chunk_size} 句增量落盘）",
            flush=True,
        )
        try:
            _run_one_session(
                ep_payloads,
                txt_records,
                gpu=gpu,
                batch=batch,
                batch_chars=batch_chars,
                chunk_size=chunk_size,
                model_id=model_id,
                dtype=dtype,
                check=check,
                session_name=cur_session,
            )
            cur_session = None
        except RuntimeError as e:
            cur_session = None
            remaining = len(txt_records)
            print(f"第 {attempt}/{max_retries} 轮会话中断（剩余 {remaining} 句未落盘）：{e}", flush=True)
            if attempt >= max_retries:
                sys.exit(f"Colab 连续 {max_retries} 轮后仍剩余 {remaining} 句未完成，请稍后重跑续传。")
            print("10 秒后自动新开 Colab 实例续跑剩余句子…", flush=True)
            time.sleep(10)
            continue

        # 本轮正常结束，检查是否还有漏网句子
        ep_left, _ = _collect_pending_turns(eps, max_turns=max_turns, force=False)
        if not ep_left:
            break

    stats_file = render.QWEN_DIR / "stats.txt"
    if stats_file.exists():
        print(stats_file.read_text(encoding="utf-8").strip(), flush=True)
    qc_file = render.QWEN_DIR / "qc.json"
    if qc_file.exists():
        for q in json.loads(qc_file.read_text(encoding="utf-8")):
            print(f"音色重合成 {q['id']} t{q['turn']:04d} {q['voice']} {q['tries']}"
                  f"{'' if q['ok'] else ' 仍不达标'}：{q['text']}", flush=True)

    ok_u, usage_after = _run_colab("usage", timeout=30, retries=2)
    if ok_u and usage_after:
        print("Colab 算力点（运行后）：\n" + usage_after, flush=True)


def main():
    ap = argparse.ArgumentParser(description="通过 google-colab-cli 调用 Colab GPU 批量配音（脱离 WebSocket 后台 + 分块增量落盘）")
    ap.add_argument("--only", help="只合成指定 id（已发布的也行，用来试听/测速）")
    ap.add_argument("--max-turns", type=int, help="每集只合成前几句（试跑用）")
    ap.add_argument("--gpu", default=None, choices=["T4", "L4", "G4", "A100", "H100"],
                    help="Colab GPU 型号（默认 T4；注：colab-cli v0.8.1 在 L4/G4/A100 上存在上游 503 bug）")
    ap.add_argument("--batch", type=int, default=None, help="并发句数上限（默认 8）")
    ap.add_argument("--batch-chars", type=int, default=None, help="每批总字数上限（默认 400）")
    ap.add_argument("--chunk-size", type=int, default=None, help="每合成多少句打包增量拉回一次（默认 40）")
    ap.add_argument("--max-retries", type=int, default=4, help="会话异常时的最大自动重连轮数（默认 4）")
    ap.add_argument("--model", default=None, help="覆盖模型 ID")
    ap.add_argument("--dtype", default=None, choices=["bfloat16", "float16", "float32"],
                    help="覆盖精度（默认自动选择）")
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
        chunk_size=args.chunk_size,
        model_id=args.model,
        dtype=args.dtype,
        check=not args.no_check,
        max_turns=args.max_turns,
        force=args.force,
        session_name=args.session,
        max_retries=args.max_retries,
    )


if __name__ == "__main__":
    main()
