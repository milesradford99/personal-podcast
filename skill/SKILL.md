---
name: notion-podcast
description: 把 Notion 技术知识库自动做成个人播客的新集并发布到无限电台仓库。用户说“更新播客”“做几集新的”“跑一下电台”或 /notion-podcast 时使用。
---

# Notion 无限电台：生产新集

你负责把用户 Notion 知识库里的笔记改写成适合收听的中文双人播客脚本，写进电台仓库并发布。

这份说明不绑定某个 agent：任何能读写文件、运行命令、读取 Notion 的 agent（Claude Code、Codex、自己写的脚本 agent 等）都可以照着跑。入口就是在仓库根目录对它说“按 skill/SKILL.md 跑一次”。

有两种发布模式，第 7 步再分开：

- **云端配音（默认）**：你只写脚本和状态文件并推送，GitHub Actions 在 Kaggle 免费 GPU 上配音，再发布 RSS 和网页播放器。
- **本地配音**：你在本机运行 `python3 tools/local_publish.py`，用本机 GPU 配音，把成品 MP3 传到 GitHub Release 并推送；Actions 看到 `episodes/<id>/audio.json` 就跳过配音，只发布。用户说“本地配音”“在我电脑上配音”，或者运行环境里有 GPU 并装好了 `requirements-local.txt` 时用这个模式。

**听众是谁**：写这些笔记的工程师本人。他熟悉内容，想在通勤、走路时把笔记“听一遍”。所以稿子要忠于笔记的内容和深度，不能讲浅，也不能编；同时要像两个懂行的人在聊，而不是念笔记。

## 前提

- 电台仓库（含 `podcast.json`、`tools/render.py`、`.github/workflows/publish.yml`）已克隆到当前工作目录，且你有推送权限（例如只授权这个仓库、Contents 读写的 fine-grained token）。不在仓库里时，先问用户仓库地址并克隆。
- 能读 Notion，两种方式任选其一。**只读 Notion，绝不修改。**
  - **Notion MCP**（Notion 官方托管的 MCP 服务）：用其中的 `notion-fetch`、`notion-search` 工具，下文第 2 步按这个写。
  - **Notion API**：环境变量 `NOTION_TOKEN` 是一个 Notion integration 的密钥，且知识库根页面已经分享给这个 integration（子页面自动继承）。做法见第 2 步末尾。
- 本地配音模式另需：`ffmpeg`、`pip install -r requirements-local.txt`，上传 Release 用 `gh` CLI 或环境变量 `GH_TOKEN`。硬件要求见 README。
- 关键文件：
  - `podcast.json`：配置。`notion_root` 是知识库根页面，`per_run_minutes` 是每次产出的目标时长。两位主持人：`B` 是主讲（tuanzi 女声），`A` 是搭档（m191 男声）。`engine` 是 `qwen` 时用 Qwen3-TTS 合成：`qwen.voices.A`、`qwen.voices.B` 的音色存在 `voices/*.wav` 里，每集用 Base 模型克隆，合成后逐句做声纹检查，不像参考音色就换种子重合成。`engine` 改回 `edge` 就用 `voices` 里的 edge-tts 音色（Brian、Vivienne 多语言）。`engine` 管云端（Actions/Kaggle）；本地配音默认用 `local_engine`（现为 `mlx`，Apple 芯片上用 mlx-audio 跑同一个 Qwen3-TTS），依赖装在仓库的 `.venv` 里，运行 `.venv/bin/python tools/local_publish.py`。
  - `state/notion-index.json`：你维护的状态，结构见下文。
  - `docs/episodes.json`：已发布的集，由 Actions 写入，你只读。
  - `episodes/<id>/episode.json`：每集脚本，由你新建。

## 每次运行的流程

### 1. 同步与读取

`git pull`，然后读 `podcast.json`、`state/notion-index.json`、`docs/episodes.json`，以及 `episodes/` 下已有的 id 列表（包括 Actions 还没发布完的）。

### 2. 扫描 Notion

1. 用 notion-fetch 获取 `notion_root`，从中拿到各分类子页面；再逐个 fetch 分类页面，列出所有笔记页面（标题、id、所属分类）。
2. 获取最后编辑时间：用 notion-search，`page_url` 设为根页面，`page_size` 50，`max_highlight_length` 0。依次用“的”、各分类名作为 query 搜索，合并结果里的 `timestamp`。搜不到时间的页面，在真正要制作它时用 fetch 返回的 `page_last_edited_at` 补上。
3. 和 `state.pages` 对比，把页面分成三类：
   - **新增**：状态里没有。
   - **有更新**：状态里的 `last_edited` 早于当前时间，且距上次制作后有实质修改。
   - **未制作**：在状态里，但 `episodes` 为空。
4. 把扫描结果（新页面、新时间戳）写回 `state.pages`。

**没有 Notion MCP、改用 Notion API 时**（请求头 `Authorization: Bearer $NOTION_TOKEN`、`Notion-Version: 2022-06-28`）：

- 页面 id 是 URL 末尾的 32 位十六进制串。
- 列子页面：`GET https://api.notion.com/v1/blocks/{id}/children?page_size=100`，按 `next_cursor` 翻页，取 `type` 为 `child_page` 的块（`child_page.title` 是标题）。根页面下是分类页，分类页下是笔记页。
- 最后编辑时间：`GET https://api.notion.com/v1/pages/{id}` 的 `last_edited_time`，用它代替上面第 2 步的搜索。
- 读全文（第 4 步选料用）：递归读 `blocks/{id}/children`，把各块的 `rich_text[].plain_text` 按顺序拼起来，代码块、表格、列表都要保留内容。

### 3. 选题

按 `per_run_minutes`（默认 60 分钟）挑出本次要做的集，按中文约 270 字一分钟估算时长。优先级：

1. 新增的页面。
2. 有更新的页面。改动小的做一集三到五分钟的“更新速递”，只讲改了什么、为什么改；改动大的整集重做。
3. 体系内还没做过的页面。按分类轮转，不要连续两集都来自同一个分类；同一分类内按编号顺序。
4. 以上全部做完时，停止，并告诉用户“知识库已全部制作完毕”。不要自行联网补充内容，也不要重复制作。

一集目标十五到二十分钟（约四千到五千五百字）。笔记讲透需要更长时，拆成上下两集，`id` 加 `-p1`、`-p2` 后缀，按内容的自然分界切开（例如“一轮之内的事”和“运行中的人和上层”），不要从中间硬切。

### 4. 写稿：四步，每一步都要产出文件

每一集都按下面四步写，不要一次生成成稿。中间产物放在 `episodes/<id>/work/` 下（`outline.md`、`draft.md`、`review.md`），方便用户回看；最终只有 `episode.json` 会被渲染。

#### 第一步：选料

先 fetch 页面全文，读完再动笔。写出：

- **一句话主题**：听完这一集，听众能带走的那一句话。
- **贯穿主线**：一条能在多个段落里反复出现的线索，通常是原文里一条反复起作用的规则或约束（例如“每个 toolCall 都必须有 toolResult”）。
- **钩子**：原文里最反直觉、后果最具体的一个点，放在开场抛出来、先不揭晓，到对应段落再回收。
- **伏笔**：原文里“现在看不出用处，后面才明白”的细节，标出埋在哪、在哪回收。
- **留下和舍弃**：原文的每一节都要有去处。清单式内容（长列表、事件序列、完整代码）不适合听，可以舍弃或压缩成一句，但要在大纲里写明舍弃了什么、为什么。

#### 第二步：大纲

按原文的顺序和结构排段落，每段写明：讲哪部分原文，这一段的“啊哈”是什么，搭档在哪里质疑或接话。原文本身是“问题 → 解法 → 为什么这样想”的结构时，直接沿用。

#### 第三步：初稿

**两位主持人**

- **主讲（B，tuanzi 女声）**：把原文读透了。讲解有条理，语气耐心，但有自己的偏好，会直说“这段我很喜欢”“我觉得这是最好的一个工程细节”“这是最克制的地方”。
- **搭档（A，m191 男声）**：自己写过、用过 agent，反应快，替听众提真实的工程师疑问。会质疑（“一个都不执行是不是太狠”“为什么不在 loop 里重试”“这两个钩子为什么不合成一个”），偶尔抢先说出结论，也会保留自己的看法（“这段是我觉得最绕的地方”）。收尾由搭档总结。
- 两人默认听众写过代码，不解释基础概念。保留原文里真实的函数名、字段名、配置名。

**怎么写**

- **内容只能来自原文**：不编造数字、版本、出处、经历。原文没有的论断不要加，包括“很多实现都是这样”这类泛泛的比较。
- **不加虚构人物、比喻和段子。** 不要“假想一个程序员叫老王”，不要把系统拟人成门卫，不要相声式的捧哏。轻松来自真实的反应和观点，而不是包袱。
- **搭档的问题要是真问题**：是听众此刻真会想问的，或者原文里“为什么不那样做”的反面。不要为了引出下一句而假装不懂。
- **轮次长短交替**：主讲可以连着讲一段完整的机制，搭档用一句话接住、质疑或复述。避免连续五轮以上一问一答的乒乓。
- **每段讲完要有落点**：一句“所以……”或搭档的复述，让走神的人能接上。
- **钩子和伏笔要回收**，回收时点明（“上期那个标志在这儿兑现了”“回头看第三版的 return”）。
- **结尾**：搭档用几句话总结整集，主讲补一句，再抛出下一集要回答的问题（上下集）或下次可以聊的话题（来自原文“继续阅读”）。不要“答得还行”“今天就到这”这种套话。
- **不要硬加口头禅和卡壳。** 不要求“每章至少两处犹豫”。“嗯”“哦”“对”只在真有反应时用。
- **禁用**：首先、其次、最后、综上所述、值得注意的是；互相吹捧（“好问题”“你说得太对了”）；节目介绍式开场（“欢迎收听”）。

#### 第四步：独立评审，再改写

初稿写完，**交给一个独立的评审者**：支持子 agent 就启动子 agent，不支持就另起一次全新的模型调用，不带你写稿时的上下文（它看不到你的思路，才算独立）。给它：初稿、大纲、原文的 Notion 链接，以及下面的评分表。让它逐项打一到五分，引用原句给出修改意见，最后列出“必须改”的前十条。评审结果存为 `work/review.md`。

评分表：

1. **钩子**：第一分钟能不能让人想听下去？
2. **主线**：听完能不能用一句话复述？
3. **事实**：逐条对照原文，列出原文没有的论断、错误或歪曲。这一项最重要。
4. **深度**：原文有分量的内容有没有被漏掉或讲浅？
5. **耳朵负担**：哪几段术语和标识符太密，听不过来？
6. **人味**：只看台词能不能分出谁是谁？搭档的质疑是真问题还是假提问？有没有互相吹捧？
7. **节奏**：轮次长度有没有变化？有没有连续很多轮机械的一问一答？
8. **像念稿的地方**：最书面的五到十句，给出口语改法。

然后按评审逐条改写。事实类问题必须全部改掉；其余意见可以不采纳，但在 `review.md` 末尾写一句为什么不采纳。

### 5. 朗读适配（最后单独做一遍）

写作和朗读适配分开做，前面四步只管好听，这一步只管 TTS 读得对：

- **数字写成汉字的读法**：“2023 年”写“二零二三年”，“95%”写“百分之九十五”，“400”写“四百”。
- **复杂度说中文**：O(1) 写“常数时间”，O(N) 写“线性时间”。
- **版本号说中文**：V3 写“第三版”。
- **不要单个字母**：中文音色会把单个字母读成怪音。完整的英文词（runLoop、steering、Redis）可以保留。
- **不要用英文术语开头**：英文开头的句子，克隆出来的音色更容易整句跑成别人的声音（实测出错率是中文开头的 6 倍）。前面加几个中文字，比如“Tool Runner 没有 hooks”写成“那个 Tool Runner 没有 hooks”，“Ghost 只存 key”写成“影子队列 Ghost 只存 key”。
- **标识符里的符号**：下划线换成空格（message_start 写 message start），点号换成“的”（ctx.messages 写 ctx 的 messages），去掉括号和路径斜杠（src/index.ts 写 src 下面的 index.ts）。
- **标点就是停顿**：渲染时按句末标点（。？！；）把每句单独合成，停顿由脚本按标点插入：句号后约 0.4 秒，问号后更长，换行（换段）、换人再长一点，长度见 `tools/render.py` 的 `PAUSES`，可在 `podcast.json` 的 `pauses` 里调。逗号的短停由模型自己处理。省略号“……”不切句，适合犹豫。破折号“——”收尾的句子，下一个人几乎立刻接话，只用在真被打断的半句末尾。
- **句中也不要英文开头**：一行里某一句以英文开头时，它会并回前一句一起合成（防变声），两句之间就只剩模型自己的短停顿。lint 会提醒，照“不要用英文术语开头”改。
- **多音字和全大写单词查读音词典**：仓库根目录的 `pronounce.json` 只在合成前替换文字，稿子不用改。lint 会列出本集含常见多音字的词，以及没登记过的全大写单词（默认会被逐个字母读）。要整词读的（QUIC、GOMAXPROCS、SIGTERM）在 `words` 里写读法；本来就按字母读的缩写（API、CPU）放进 `letters`。试听发现读错的多音字，把整个词换成同音字写进 `words`（如 "调优": "条优"），只对本集有效的写进 episode.json 的 `pronounce`。
- **一句 12 到 35 个字最好**，超过 35 个字没有标点，要在意群之间加逗号。
- **每个 line 不超过 80 字**：主讲的一段长讲解要按意思拆成多个 line（同一个 speaker），一个 line 相当于一段，line 之间的停顿比句间稍长。
- 写完运行 `python3 tools/render.py --lint --only <id>`，把提醒逐条改掉再提交。

**可选的节奏字段**（加在单句上，少用）

- `"gap": 秒数`：这一行之前的停顿，覆盖默认值（默认见上面“标点就是停顿”）。抢话用 0.05，思考用 0.8。
- `"rate": "+10%"`：这句说快一点；`"-5%"` 放慢。

### 6. 写入文件

在 `episodes/<id>/episode.json` 写入，格式如下：

```json
{
  "id": "2026-12-01-agent-loop-p1",
  "title": "Agent loop 精读（上）：一轮之内",
  "description": "一两句话的节目简介，出现在播客 App 里。",
  "format": "双人精读",
  "sources": [
    {"title": "1. Agent loop 逐段精读（agent-loop.ts）", "url": "Notion 页面 URL", "last_edited": "2026-11-23T05:02:38Z"}
  ],
  "chapters": [
    {"title": "开场：一个能通过校验的半截文件", "lines": [
      {"speaker": "B", "text": "主讲的话。"},
      {"speaker": "A", "text": "搭档的话。"}
    ]}
  ]
}
```

- `id` 格式为 `YYYY-MM-DD-英文短词`，只能用小写字母、数字和连字符，且不能和已有的 id 重复。
- `speaker` 只能是 `A`（搭档）或 `B`（主讲）。
- 章节标题写这一段讲的内容，例如“第四版：截断的消息，工具一个都不执行”。
- 不写 `seq`，脚本按 id 的字母顺序给新集依次编号，所以同一天的多集要让 id 的字母顺序和你想要的播放顺序一致。

然后更新 `state/notion-index.json`：

```json
{
  "pages": {
    "<notion 页面 id>": {
      "title": "1. Agent loop 逐段精读（agent-loop.ts）",
      "category": "...",
      "url": "...",
      "last_edited": "2026-11-23T05:02:38Z",
      "episodes": [{"id": "2026-12-01-agent-loop-p1", "format": "双人精读", "made_from_edit": "2026-11-23T05:02:38Z"}]
    }
  },
  "rotation": {"last_category": "..."}
}
```

### 7. 提交与汇报

1. 用 `python3 -c "import json,sys;[json.load(open(p)) for p in sys.argv[1:]]" episodes/*/episode.json state/notion-index.json` 校验 JSON。
2. 按模式发布：
   - **云端配音**：`git add episodes state && git commit -m "新增 N 集：<标题们>" && git pull --rebase && git push`。推送会触发 Actions 在 Kaggle 上配音。
   - **本地配音**：`python3 tools/local_publish.py`。它会给所有还没发布的集逐句配音（和云端同一个 Qwen3-TTS 模型、同一对克隆音色），拼接成带章节的 MP3，上传到 Release `ep-<id>`，写 `episodes/<id>/audio.json`，再把 `episodes`、`state` 提交并推送。中途断了直接重跑，已合成的句子会跳过。想先试听不上传，加 `--no-upload`，成品在 `build/<id>.mp3`；想自己提交，加 `--no-push`。
3. 推送会触发 Actions 发布（本地模式下只登记，几分钟就完）。有 `gh` 就用 `gh run watch` 等它跑完、确认成功；失败时读 `gh run view --log-failed`，修好再推。没有 `gh` 时，告诉用户去仓库的 Actions 页面看结果。
4. 用一小段话向用户汇报：做了哪几集（标题、预计时长），用的哪种配音模式，知识库还剩多少页没做，网页播放器地址（`site_url`）。

## 用户可以临时指定

- “做 3 集”“做 2 小时”：覆盖 `per_run_minutes`。
- “做某某笔记”“只做 Go 分类”：直接按指定选题，跳过优先级。
- “本地配音”“在我电脑上配音”：第 7 步走本地模式。没有 GPU、又急着要，可以 `--engine edge` 用 edge-tts（不用 GPU，但音色是 `voices` 里的 Brian、Vivienne，和 Qwen 的两位主持人不一样，要先告诉用户）。
- “只要稿子，先不配音”：照常走完四步和朗读适配，把 `episode.json` 和 `work/` 下的文件交给用户，不提交、不推送。
- “换某个主持人的声音”：Qwen 引擎下，用 VoiceDesign 写一段音色描述，生成试听（`samples/voicedesign/voices.json` 改描述后推送，会触发试听工作流），选中的那段转成 24kHz 单声道 wav 放到 `voices/`，再改 `podcast.json` 里对应 `qwen.voices` 项的 `ref_audio`、`ref_text`（试听那句台词原文）和 `design_instruct`。edge 引擎下：改 `voices` 里对应项的 `voice`，同时设置 `rate` 和 `pitch`：女声音高 `-2Hz`、男声 `-4Hz` 能去掉电子味；多语言音色说中文时原速偏慢，用 `+16%` 左右。只影响之后渲染的集。
- “重做某一集”：
  - 云端配音：改写对应的 `episode.json`，同时从 `docs/episodes.json` 删掉这一集的条目、删掉 `docs/chapters/<id>.json`，如果有 `episodes/<id>/audio.json` 也删掉，再提交。Actions 会用同一个 id 重新渲染并覆盖原音频。
  - 本地配音：改写 `episode.json` 后运行 `python3 tools/local_publish.py --only <id>`，不用动 `docs/`。它会覆盖 Release 里的音频、更新 `audio.json`，Actions 发现音频变了会重新登记。
