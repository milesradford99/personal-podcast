# 每日深度长播客定时更新规范（Colab GPU 优先）

本规范供 Team Harness 定时任务（每天北京时间 01:00）调用，在完整遵循 `skill/SKILL.md` 的口语质感与工程规范的前提下，按以下规格执行：

## 1. 准备与 Notion 连接检查
1. 进入 `projects/personal-podcast`（执行 `git checkout main && git pull --rebase`）。
2. 检查 Notion 读取工具（`th notion ...`）是否可用；若不可用或未授权，直接汇报“这次运行连不上 Notion”，不写稿。

## 2. 全库扫描与选题（每天严格只做 1 篇）
- 同步读取 `podcast.json`、`state/notion-index.json`、`docs/episodes.json` 和 `episodes/` 已有集。
- **全库扫描 Notion**（不局限于 `podcast.json` 中的 `notion_root` 技术知识库，排除超声相关页面）：发现整个 Notion 库中的页面及子页面，将扫描结果同步记录到 `state/notion-index.json`（`category` 记录所属顶层页面/数据库名或主题分类）。
- **选题规则**：每天严格只选 **1 篇**可支撑 1.5 小时深度讨论的页面（不拼多篇、不拆上下集），跳过空白页、纯目录/索引页、纯待办清单或信息量过薄的碎片草稿；优先选择有纵深空间的页面（技术架构/源码/系统设计、经典著作/长篇读书笔记、复杂商业/历史案例、深度方法论或长文思考）。优先级：**新增页面 > 有实质更新的页面 > 尚未制作过的页面**，并在不同主题间尽量轮转。
- 若整个 Notion 库中适合制作深度播客的页面都已做完，停止并不做新集，只汇报“Notion 库中可制作页面已全部制作完毕”。

## 3. 深度长播客规格与分段写稿流程
- **时长与字数硬指标**：口播正文字数目标 **28,000 ~ 31,000 字**（对应成品约 85~95 分钟），绝不能草草写几千字交差。
- **高质量深度与反注水铁律**：以 Notion 页面为核心骨架，发现原笔记有误主动纠正；对没讲透的地方先联网核查权威一手资料补足弹药。规划 **6~8 个递进式深度章节**（每章约 4,000~5,000 字），按“反直觉现象/痛点切入 → 底层机制与第一性原理拆解 → 具体案例/数据/源码/账本细抠 → 边界条件、反例与失败教训 → 多方权衡 → 可迁移判断框架”层层下钻；严格保留 `skill/SKILL.md` 的低饱和度饭桌大白话、真实信息差与去编剧腔要求。
- **分段写稿与深度评审（严禁一次生成整集 3 万字初稿）**：
  1. 选料与深度大纲（`episodes/<id>/work/outline.md`）；
  2. 逐章撰写 `work/draft_ch01.md` ~ `work/draft_ch0N.md`（每次 1~2 章），合并为 `work/draft.md` 并统计字数；不足 27,500 字则深化偏浅章节而非注水；
  3. 独立子 agent 深度评审（`work/review.md`）：在 `skill/SKILL.md` 六道门禁基础上增加第七道**“深度与反泛泛而谈门禁”**；
  4. 朗读适配并跑 `python3 tools/render.py --lint --only <id>` 尽量改到零警告；
  5. 写入 `episodes/<id>/episode.json`、更新 `state/notion-index.json` 并校验 JSON 合法性与估算时长。

## 4. Colab GPU 配音并发布（优先 Colab，兜底云端 Kaggle）
- **优先 Colab GPU 配音**：确保 `PATH` 包含 `/home/bm/.local/bin`，在必要时带上代理（`HTTPS_PROXY=http://127.0.0.1:7890`），执行：
  ```bash
  /home/bm/.local/share/personal-podcast-venv/bin/python tools/local_publish.py --engine colab
  ```
  完成 Colab GPU 批量克隆配音、本地拼接响度归一、写章节、上传 MP3 到 GitHub Release、写入 `episodes/<id>/audio.json` 并提交推送到 `main`。
- **不可用时兜底 Kaggle**：不设总时长限制，**只要 Colab 正常可用就一直运行至配音完成，不要因耗时较长而主动中止**；仅在 Colab 配额不足、网络异常或运行报错不可用时，才改为仅提交并推送 `episodes/<id>/episode.json` 与 `state/notion-index.json` 到 `main`，交由仓库自带的 GitHub Actions + Kaggle GPU 自动完成配音与发布，并在汇报中说明。
- 推送后可用 `gh run list --limit 3` 确认 GitHub Actions 完成 RSS 与网页播放器登记。

## 5. 规则与汇报
- 只读 Notion，绝不修改 Notion；不重复制作已做过的页面；不改 `podcast.json`、`voices/`、`tools/`、`.github/` 和 `docs/`；不把任何密钥写进文件或日志。
- 最后用三四句中文汇报：本次制作的 1 集标题、总字数与实际音频时长、Colab 配音与发布结果、Notion 库还剩多少可制作页面没做、播放器地址 `https://milesradford99.github.io/personal-podcast/`。
