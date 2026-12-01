# 在 Kaggle 免费 GPU 上运行：Qwen3-TTS VoiceDesign 音色试听。由 tools/voicedesign_job.py 生成并提交。
# 1) VoiceDesign 模型：每个描述读同一句开场白（单人试听，也作为克隆参考）
# 2) Base 模型：用单人试听做克隆提示，合成主持人搭配的对话（实际做节目时也会这样保证同一角色音色稳定）
import base64, gc, json, os, subprocess, sys, tarfile, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "qwen-tts"], check=True)
import torch, soundfile as sf
from qwen_tts import Qwen3TTSModel

JOBS = json.loads(base64.b64decode("__JOBS__").decode("utf-8"))
print("GPU:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "无", flush=True)
root = "/kaggle/working/out"
os.makedirs(f"{root}/solo", exist_ok=True)
os.makedirs(f"{root}/pairs", exist_ok=True)
stats = []

t0 = time.time()
model = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", device_map="cuda:0", dtype=torch.float32)
print(f"VoiceDesign 加载 {time.time() - t0:.0f} 秒", flush=True)
refs = {}
for v in JOBS["voices"]:
    torch.manual_seed(JOBS.get("seed", 1234))
    t1 = time.time()
    wavs, sr = model.generate_voice_design(text=v["ref_text"], language="Chinese", instruct=v["instruct"])
    sf.write(f"{root}/solo/{v['id']}.wav", wavs[0], sr)
    refs[v["id"]] = (wavs[0], sr, v["ref_text"])
    line = f"solo {v['id']}: {len(wavs[0]) / sr:.1f} 秒音频，用时 {time.time() - t1:.0f} 秒"
    print(line, flush=True)
    stats.append(line)
del model
gc.collect()
torch.cuda.empty_cache()

if JOBS.get("pairs"):
    t0 = time.time()
    model = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cuda:0", dtype=torch.float32)
    print(f"Base 加载 {time.time() - t0:.0f} 秒", flush=True)
    prompts = {}
    for vid, (w, sr, txt) in refs.items():
        prompts[vid] = model.create_voice_clone_prompt(ref_audio=(w, sr), ref_text=txt)
    for p in JOBS["pairs"]:
        os.makedirs(f"{root}/pairs/{p['id']}", exist_ok=True)
        t1 = time.time()
        for i, t in enumerate(p["turns"]):
            torch.manual_seed(JOBS.get("seed", 1234) + i)
            wavs, sr = model.generate_voice_clone(text=t["text"], language="Chinese", voice_clone_prompt=prompts[t["voice"]])
            sf.write(f"{root}/pairs/{p['id']}/t{i:04d}.wav", wavs[0], sr)
        line = f"pair {p['id']}: 用时 {time.time() - t1:.0f} 秒"
        print(line, flush=True)
        stats.append(line)

open(f"{root}/stats.txt", "w", encoding="utf-8").write("\n".join(stats) + "\n")
with tarfile.open("/kaggle/working/out.tar", "w") as tf:
    tf.add(root, arcname="out")
subprocess.run(["rm", "-rf", root])
