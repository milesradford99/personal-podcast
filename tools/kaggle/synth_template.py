# 在 Kaggle 免费 GPU 上运行：用 Qwen3-TTS Base 模型克隆 VoiceDesign 设计好的音色，合成每一句，打包成 out.tar。
# 由 tools/kaggle_job.py 生成并提交。
# 提速：按长度排序后成批合成（一次多句），有两张 GPU（T4 x2）时开两个进程各跑一半。
import base64, json, os, subprocess, sys, tarfile, time

W = "/kaggle/working"
JOBS = json.loads(base64.b64decode("__JOBS__").decode("utf-8"))
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "qwen-tts"], check=True)

WORKER = r'''
import json, os, sys, time
import torch, soundfile as sf
from qwen_tts import Qwen3TTSModel
W = "/kaggle/working"
rank, n = int(sys.argv[1]), int(sys.argv[2])
JOBS = json.load(open(f"{W}/jobs.json", encoding="utf-8"))
dtype = getattr(torch, JOBS.get("dtype", "float32"))
t0 = time.time()
model = Qwen3TTSModel.from_pretrained(JOBS["model"], device_map="cuda:0", dtype=dtype)
print(f"[{rank}] {torch.cuda.get_device_name(0)} 加载 {time.time() - t0:.0f} 秒", flush=True)
prompts = {k: model.create_voice_clone_prompt(ref_audio=f"{W}/refs/{k}.mp3", ref_text=r["text"])[0]
           for k, r in JOBS["refs"].items()}
items = [(ep["id"], i, t) for ep in JOBS["episodes"] for i, t in enumerate(ep["turns"])]
items = sorted(items, key=lambda x: len(x[2]["text"]))[rank::n]
bs, max_chars = JOBS.get("batch", 8), JOBS.get("batch_chars", 320)
batches, cur = [], []
for it in items:
    if cur and (len(cur) >= bs or sum(len(c[2]["text"]) for c in cur) + len(it[2]["text"]) > max_chars):
        batches.append(cur); cur = []
    cur.append(it)
if cur:
    batches.append(cur)
t1, audio_s = time.time(), 0.0
def cap(batch):
    # 12Hz 编码约每秒 12 个 token，中文约每秒 4 字；给两倍余量，防止某句不收尾一直生成到 2048 拖慢整批
    return min(2048, max(len(t["text"]) for _, _, t in batch) * 6 + 60)

def synth(batch, seed):
    # 显存不够就把这一批对半拆开重试，直到单句
    global audio_s
    try:
        torch.manual_seed(seed)
        wavs, sr = model.generate_voice_clone(text=[t["text"] for _, _, t in batch], language="Chinese",
                                              voice_clone_prompt=[prompts[t["voice"]] for _, _, t in batch],
                                              max_new_tokens=cap(batch))
    except torch.OutOfMemoryError:
        torch.cuda.empty_cache()
        if len(batch) == 1:
            raise
        print(f"[{rank}] 显存不够，{len(batch)} 句拆成两半", flush=True)
        h = len(batch) // 2
        synth(batch[:h], seed); synth(batch[h:], seed + 7919)
        return
    for (eid, i, _), w in zip(batch, wavs):
        sf.write(f"{W}/out/{eid}/t{i:04d}.wav", w, sr)
        audio_s += len(w) / sr
    del wavs
    torch.cuda.empty_cache()

for b, batch in enumerate(batches):
    synth(batch, 1234 + b)
    if b % 10 == 0:
        print(f"[{rank}] 批 {b + 1}/{len(batches)}，已合成音频 {audio_s:.0f} 秒，用时 {time.time() - t1:.0f} 秒", flush=True)
line = f"进程 {rank}: 音频 {audio_s:.0f} 秒，合成 {time.time() - t1:.0f} 秒，{len(items)} 句"
print(line, flush=True)
open(f"{W}/out/stats-{rank}.txt", "w", encoding="utf-8").write(line + "\n")
'''

os.makedirs(f"{W}/refs", exist_ok=True)
for k, r in JOBS["refs"].items():
    open(f"{W}/refs/{k}.mp3", "wb").write(base64.b64decode(r["audio"]))
for ep in JOBS["episodes"]:
    os.makedirs(f"{W}/out/{ep['id']}", exist_ok=True)
json.dump(JOBS, open(f"{W}/jobs.json", "w", encoding="utf-8"), ensure_ascii=False)
open(f"{W}/worker.py", "w", encoding="utf-8").write(WORKER)

gpus = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip().splitlines()
n = max(1, len(gpus))
print("GPU:", gpus, flush=True)
t0 = time.time()
procs = [subprocess.Popen([sys.executable, f"{W}/worker.py", str(k), str(n)],
                          env={**os.environ, "CUDA_VISIBLE_DEVICES": str(k), "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}) for k in range(n)]
codes = [p.wait() for p in procs]
stats = []
for k in range(n):
    p = f"{W}/out/stats-{k}.txt"
    if os.path.exists(p):
        stats.append(open(p, encoding="utf-8").read().strip()); os.remove(p)
stats.append(f"总用时 {time.time() - t0:.0f} 秒，{n} 张 GPU，退出码 {codes}")
for ep in JOBS["episodes"]:
    missing = sum(1 for i in range(len(ep["turns"])) if not os.path.exists(f"{W}/out/{ep['id']}/t{i:04d}.wav"))
    stats.append(f"{ep['id']}: {len(ep['turns'])} 句" + (f"，缺 {missing} 句" if missing else ""))
print("\n".join(stats), flush=True)
open(f"{W}/out/stats.txt", "w", encoding="utf-8").write("\n".join(stats) + "\n")
with tarfile.open(f"{W}/out.tar", "w") as tf:
    tf.add(f"{W}/out", arcname="out")
subprocess.run(["rm", "-rf", f"{W}/out", f"{W}/refs", f"{W}/jobs.json", f"{W}/worker.py"])
if any(codes):
    sys.exit(1)
