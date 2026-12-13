#!/usr/bin/env python3
"""合成后的音色检查：Qwen3-TTS 克隆偶尔会整句跑成另一个人的声音（已发布的 8 集里约 3% 的句子），
用声纹模型把每句和参考音频比一下，不像就换种子重新合成。

Kaggle 和本地 local_publish.py 共用这个文件（Kaggle 上由 kaggle_job.py 随任务一起发过去），只依赖 numpy、soundfile、sherpa-onnx。

阈值来自对已发布 8 集 566 句的实测（3D-Speaker ERes2Net 声纹，和参考音频的余弦相似度）：
  正常句子中位数 0.81 到 0.88；整句变声的句子 0.07 到 0.49。
  1.5 秒以下的短句声纹不太准，阈值放宽到 0.4。

也可以单独运行，检查已经合成好的逐句音频：
  python tools/voice_check.py <id>        # 检查 build/qwen/out/<id>/t*.wav
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx")
THRESHOLD = 0.60
SHORT_THRESHOLD = 0.48   # 1.5 秒以下的短句
CROSS_MARGIN = 0.12      # 目标说话人相似度必须高于另一位主持人至少 0.12，严防男女串音
SHORT_SECONDS = 1.5
MIN_SECONDS = 0.6       # 再短（“嗯。”）声纹没意义，不检查


def pick_language(text):
    """英文开头、或英文字母占三成以上的句子，让模型自己判断语言（Auto）。
    实测这两类句子写死 Chinese 时变声概率是纯中文句的 4 到 6 倍。"""
    letters = len(re.findall(r"[A-Za-z]", text))
    if re.match(r"^[\s\"“'‘（(]*[A-Za-z]", text) or letters >= 0.3 * max(1, len(text)):
        return "Auto"
    return "Chinese"


def threshold_for(seconds):
    if seconds < MIN_SECONDS:
        return None
    return SHORT_THRESHOLD if seconds < SHORT_SECONDS else THRESHOLD


class VoiceChecker:
    def __init__(self, refs, model_path=None, threads=2):
        """refs: {说话人: 参考音频路径}"""
        import sherpa_onnx

        model_path = Path(model_path or Path.home() / ".cache" / "podcast" / Path(MODEL_URL).name)
        if not model_path.exists():
            model_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = model_path.with_suffix(".part")
            urllib.request.urlretrieve(MODEL_URL, tmp)
            tmp.rename(model_path)
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model_path), num_threads=threads)
        self.ext = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
        self.refs = {k: self.embed(*self._load(p)) for k, p in refs.items()}

    @staticmethod
    def _load(path):
        import numpy as np
        import soundfile as sf

        try:
            w, sr = sf.read(str(path), dtype="float32", always_2d=True)
            return w.mean(axis=1), sr
        except Exception:  # 老版本 libsndfile 读不了 mp3，交给 ffmpeg
            import subprocess
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                                  "-f", "f32le", "-"], capture_output=True, check=True).stdout
            return np.frombuffer(raw, dtype=np.float32), 16000

    def embed(self, wav, sr):
        import numpy as np

        if sr != 16000:  # 线性插值重采样到 16k，对声纹足够
            n = int(len(wav) * 16000 / sr)
            wav = np.interp(np.linspace(0, len(wav) - 1, n), np.arange(len(wav)), wav).astype(np.float32)
        s = self.ext.create_stream()
        s.accept_waveform(16000, np.ascontiguousarray(wav, dtype=np.float32))
        s.input_finished()
        v = np.array(self.ext.compute(s))
        return v / (np.linalg.norm(v) + 1e-9)

    def score(self, wav, sr, speaker):
        """返回 (相似度, 是否通过)。太短的句子不检查，返回 (None, True)。
        同时要求与目标音色的相似度显著高于其他说话人，防止短句串音漏检。"""
        thr = threshold_for(len(wav) / sr)
        if thr is None:
            return None, True
        emb = self.embed(wav, sr)
        sim = float(emb @ self.refs[speaker])
        other_max = max((float(emb @ r) for k, r in self.refs.items() if k != speaker), default=-1.0)
        ok = (sim >= thr) and (sim - other_max >= CROSS_MARGIN)
        return sim, ok


def synth_checked(generate, checker, speaker, seed, retries=3, first=None):
    """generate(seed) -> (wav, sr)。first 是已经合成好的 (wav, sr)，没有就先合成一次。
    不像参考音色就换种子重来，最多再试 retries 次；都不像就留最像的一次。
    返回 (wav, sr, 每次的相似度, 是否达标)。"""
    best, tries, ok = None, [], True
    for k in range(retries + 1):
        wav, sr = first if (k == 0 and first is not None) else generate(seed + 7919 * k)
        sim, ok = checker.score(wav, sr, speaker) if checker else (None, True)
        tries.append(None if sim is None else round(sim, 3))
        if best is None or (sim is not None and sim > best[2]):
            best = (wav, sr, sim if sim is not None else -1.0)
        if ok:
            return wav, sr, tries, True
    return best[0], best[1], tries, False


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import render

    qw = render.CONFIG["qwen"]
    ep_id = sys.argv[1]
    ep = json.loads((render.EPISODES_DIR / ep_id / "episode.json").read_text(encoding="utf-8"))
    checker = VoiceChecker({k: render.ROOT / v["ref_audio"] for k, v in qw["voices"].items()})
    bad = 0
    for i, (_, line) in enumerate(render.merge_turns(ep)):
        p = render.QWEN_DIR / ep_id / f"t{i:04d}.wav"
        if not p.exists():
            continue
        spk = line["speaker"] if line["speaker"] in qw["voices"] else next(iter(qw["voices"]))
        sim, ok = checker.score(*checker._load(p), spk)
        if not ok:
            bad += 1
        print(f"{'  ' if ok else '✗ '}t{i:04d} {spk} {'-' if sim is None else f'{sim:.2f}'}  {line['text'][:40]}")
    print(f"{bad} 句音色不像参考" if bad else "全部通过")


if __name__ == "__main__":
    main()
