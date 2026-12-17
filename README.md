# 我的无限电台

把 Notion 技术知识库自动做成个人播客。零成本：GitHub 公开仓库 + GitHub Actions + Kaggle 免费 GPU（Qwen3-TTS）+ GitHub Pages。也可以在自己电脑上配音，见“本地配音模式”。

## 怎么运作

1. 一个 agent（Claude 或别的 agent 都行）按 `skill/SKILL.md` 运行：扫描 Notion，挑选题、选体裁，把口播脚本写进 `episodes/<id>/episode.json`，提交推送。
2. 推送触发 GitHub Actions：把新集交给 Kaggle 免费 GPU，用 Qwen3-TTS 克隆 `voices/` 里的两个参考音色（面试官 tuanzi 女声、候选人 m191 男声）逐句合成，取回后，拼接、响度归一、写入章节，把 MP3 上传为 Release 附件。
3. Actions 更新 `docs/feed.xml`（RSS）和 `docs/episodes.json`，GitHub Pages 对外提供：
   - 网页播放器：`https://<你的用户名>.github.io/<仓库名>/`，连续播放、跳章节、记住进度，可“添加到主屏幕”。
   - RSS：`https://<你的用户名>.github.io/<仓库名>/feed.xml`，可在 Apple Podcasts、Pocket Casts、AntennaPod 等 App 里按链接订阅。

## 一次性设置

1. 新建一个**公开**仓库（免费账户的私有仓库不能用 Pages，且播客 App 拿不到私有 Release 里的音频）。
2. 把本目录的文件推上去。
3. 改 `podcast.json` 里的 `repo` 和 `site_url`。
4. 仓库 Settings → Pages：Source 选 “Deploy from a branch”，分支 `main`，目录 `/docs`。
5. 仓库 Settings → Actions → General → Workflow permissions：选 “Read and write permissions”。

## 本地配音模式

不用 Kaggle，在自己电脑上配音，推送的就是成品：

```bash
python3 tools/local_publish.py            # 配音所有待发布的集 → 上传 Release → 提交并推送
python3 tools/local_publish.py --no-upload   # 只生成 build/<id>.mp3 试听
```

它用和云端一样的模型（`podcast.json` 的 `qwen.model`）克隆 `voices/` 里的两个音色，逐句合成、拼接、响度归一、写章节，把 MP3 传到 Release `ep-<id>`，并写 `episodes/<id>/audio.json`（地址、大小、时长、章节）。Actions 看到这个文件就不去 Kaggle，只把这一集登记进 RSS 和播放器。中途中断可以直接重跑，已合成的句子会跳过。

**要装什么**

- Python 3.9 以上、ffmpeg。
- PyTorch：按平台到 https://pytorch.org/get-started/locally/ 选，NVIDIA 显卡要带 CUDA 的版本。
- `pip install -r requirements-local.txt`（qwen-tts、soundfile、mutagen、edge-tts）。
- 上传用 `gh` CLI（已登录），或者环境变量 `GH_TOKEN`：只授权本仓库、Contents 读写的 fine-grained token。推送用同一个权限。
- 模型 `Qwen/Qwen3-TTS-12Hz-1.7B-Base` 第一次运行时从 Hugging Face 自动下载（约 4 GB），之后走缓存。国内网络可以设 `HF_ENDPOINT=https://hf-mirror.com`。

**硬件**

| 设备 | 能不能用 | 说明 |
| --- | --- | --- |
| NVIDIA 显卡，显存 8 GB 以上 | 推荐 | RTX 30/40 系自动用 bfloat16。参考：Kaggle 单张 T4（float32）约 2.6 倍于音频时长，75 分钟音频约 3 个多小时；新显卡会快不少，但没实测。 |
| NVIDIA 老卡（T4、10/20 系） | 能用 | 自动用 float32，显存最好 12 GB 以上。 |
| Apple 芯片 Mac | 应该能用，没实测 | 自动用 mps + float32，建议 16 GB 以上内存。个别算子不支持时会自动回退 CPU，速度会慢。 |
| 只有 CPU | 只适合试跑 | 能跑，但会比音频时长慢很多倍。可以 `--model Qwen/Qwen3-TTS-12Hz-0.6B-Base` 换小模型，音质会差一点。 |

默认引擎看 `podcast.json` 的 `local_engine`（Apple 芯片设为 `mlx`，用 mlx-audio；不设就跟 `engine` 走）。实测 M1 Pro 32 GB 用 MLX 8bit 模型约 1.2 到 1.5 倍于音频时长。

参数：`--device cuda:0|mps|cpu`、`--dtype bfloat16|float16|float32` 覆盖自动选择；`--engine edge` 不用 GPU，改用 edge-tts（音色变成 Brian、Vivienne，和 Qwen 的两位主持人不一样）。

### Colab GPU 远程配音模式（无头 CLI）

如果本机不想占算力/风扇，且有 Google Colab 账号，可以用官方 [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli) 无头调度 Colab GPU 批量合成，再自动拉回本地拼接上传：

```bash
uv tool install google-colab-cli                     # 一次性安装；首次运行 colab usage 完成 OAuth2 登录
python3 tools/local_publish.py --engine colab        # Colab GPU 批量配音 → 本地拼接 → 上传 Release → 推送
python3 tools/local_publish.py --engine colab --no-upload   # 只生成 build/<id>.mp3 试听
python3 tools/colab_job.py --only <id> --max-turns 8        # 单独试跑前 8 句测速
```

- 默认使用 `T4` + `batch=8` + `bfloat16`（实测 60 秒音频合成约 53.5 秒，RTF 约 `0.88x`，费率约 1.32 算力点/小时；可用 `--gpu L4|G4|A100|T4`、`--batch N` 调整）。
- **长集稳定性架构**：远端以独立后台进程运行（不维持长连接 WebSocket，彻底避开 15–20 分钟断线与内核卡死），每合成 40 句（约 3–4 分钟）原子打包并由本机短 HTTP 轮询增量拉回落盘；每条 CLI 命令均有硬超时与退避重试，会话异常时自动销毁旧实例并新开实例续跑剩余句子，且单条命令即可无人值守完成 1.5 小时（~800 句）长播客。
- **注意并发限制**：Google AI Pro 同一时间仅允许 1 个活跃 GPU 会话，切勿并行跑两个 Colab 配音任务；定时任务开头可先执行 `colab stop --all || true` 清理历史残留会话。

两种模式可以混用：同一天有的集本地配，有的用 Colab 配，有的推上去让 Kaggle 配都行。

## 本地测试

```bash
pip install edge-tts mutagen   # 另需 ffmpeg
python tools/render.py --tts dummy   # 不联网，用静音跑通整个流程
python tools/local_publish.py --engine dummy --no-upload   # 本地配音模式的流程，用静音代替
python tools/render.py               # 用 edge-tts 真实合成到 build/
```

## 目录

- `podcast.json`：节目信息、Notion 根页面、音色。
- `episodes/<id>/episode.json`：每集脚本（章节 + 台词）。本地配音的集还有 `audio.json`。
- `state/notion-index.json`：技能维护的 Notion 扫描状态和体裁轮换记录。
- `tools/render.py`：合成与发布脚本。
- `tools/local_publish.py`：本地配音模式，配音、上传、写 `audio.json`、推送一条龙（支持 `--engine mlx|qwen|colab|edge`）。
- `tools/colab_job.py`：通过 `google-colab-cli` 把新集交给 Colab GPU 批量合成并自动释放实例。
- `tools/kaggle_job.py`：把新集交给 Kaggle GPU 用 Qwen3-TTS 合成（需要仓库 secret `KAGGLE_API_TOKEN`）。
- `voices/`：VoiceDesign 设计好的音色参考音频；描述原文在 `podcast.json` 的 `qwen.voices.*.design_instruct`。
- `samples/voicedesign/`：VoiceDesign 音色试听配置，推送后生成试听到 `voicedesign-samples` Release。
- `docs/`：Pages 站点（播放器、RSS、章节 JSON）。
- `skill/SKILL.md`：给 agent 的生产说明，不绑定具体 agent。

## 注意

- edge-tts 是微软 Edge 朗读接口的非官方调用，免费但没有服务保证。偶尔被限流时脚本会重试；如果 Actions 里长期失败，可以改用上面的本地配音模式。
- 仓库公开，意味着脚本和音频任何人都能访问。
