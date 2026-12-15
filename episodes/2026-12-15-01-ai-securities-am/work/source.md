Here is the result of "fetch" for the Page with URL https://app.notion.com/p/420d45e52667810b8da8d092ceec5283 as of 2026-12-07T03:38:20.672Z:
<page url="https://app.notion.com/p/420d45e52667810b8da8d092ceec5283">
<ancestor-path>
<parent-data-source url="collection://420d45e5-2667-81eb-bd8d-000b10f5aa0a" name="行业报告库"/>
<ancestor-2-database url="https://app.notion.com/p/420d45e5266781ddbba6e0b1241d636e" title="行业报告库"/>
<ancestor-3-page url="https://app.notion.com/p/420d45e526678123a310fd46554e2d84" title="AI 行业落地研究"/>
</ancestor-path>
<properties>
{"date:最近核实:is_datetime":0,"date:最近核实:start":"2026-12-07","date:证据窗口:end":"2026-12-07","date:证据窗口:is_datetime":0,"date:证据窗口:start":"2026-06-01","url":"https://app.notion.com/p/420d45e52667810b8da8d092ceec5283","一句话结论":"AI 已规模化进入研究、投顾问答和内部知识，但谁为 AI 结论签字没解决，所以停在交易和组合决策门外，省下的初级人力变成上级的核验负担。","大类":"金融","版本":"v1","状态":"待验收","行业":"证券与资管"}
</properties>
<iconMetadata>null</iconMetadata>
<content>
<callout icon="🧭" color="gray_bg">
证据窗口：2026-06-01 至 2026-12-07（产品与 agent 只用 2026-09-07 之后）｜细分：卖方研究、买方投研（公募/私募/对冲）、财富管理与投顾、资管运营｜地区：中国、美国为主，兼英欧｜版本：v1（2026-12-07）
</callout>

## 0 三个判断

1. <b>卖方研究的交付形态在变</b>：研究方法被封装成 Skill/MCP（华泰智研 Skillhub、中金「分析师.Skill」、中信建投「信策」），接收方从客户的研究员变成客户的 AI；同时公募分仓佣金只剩 2021 年的一半，研报按篇卖越来越难，会被逼向「按调用计量」。
2. <b>AI 进了「做投资论证」，没进「做组合决策」</b>：AIMA 104 家里 77% 用 AI 写投资备忘录，组合构建只有 31%，视为核心的仅 7%；中国这边风控智能体被合规叫停、私募投研智能体三成决策无法解释、「AI 原生基金」还在内测。
3. <b>冲击先落在初级和中层研究员身上，核验负担上移到签字的人</b>：券商研究人员 -3.68%、新招 -4.03%；对冲基金分析师离职后不补人；Macabacus 调查 62% 认为 AI 错误到过客户手里，85% 每份材料核查 30 分钟以上；VP 和 MD 对 AI 准确性的信心（29%）明显低于分析师和 associate（43%）。

## 1 一句话结论

证券与资管已经把 AI 规模化用在研究、投顾问答和内部知识上，头部机构动辄上千个智能体，但「谁为 AI 的结论签字」没有解决，所以 AI 停在交易执行和组合决策门外，省下的初级人力变成了上级的核验负担。

## 2 行业怎么运转

| 环节 | 谁在做 | 钱怎么来 | AI 现在进到哪 |
| --- | --- | --- | --- |
| 卖方研究 | 券商研究所分析师（中国 7591 人） | 机构佣金（分仓）、咨询费 | 研报初稿、数据整理、预审；方法封装成 Skill 对外 |
| 买方投研 | 公募/私募/对冲基金研究员、基金经理 | 管理费、业绩报酬 | 案头研究、纪要、筛选、投资备忘录；组合决策基本不进 |
| 财富管理与投顾 | 投顾、理财经理、RIA 顾问 | 佣金、投顾费、AUM 费 | APP 问答、智能条件单、会前准备、合规留痕 |
| 交易与风控 | 交易员、风控、合规 | 成本中心 | 辅助监测；自主风控 agent 被叫停 |
| 投行 | 分析师、associate、VP | 承销与顾问费 | 建模、PPT、尽调材料；核查负担上移 |

关键约束：持牌与适当性（谁能给投资建议）、研报合规审核、留痕与诉讼风险、客户数据不能出域。

## 3 自上而下：机构做了什么

| 谁 | 做了什么 | 规模 | 效果 | 证据 | 日期 |
| --- | --- | --- | --- | --- | --- |
| 国泰海通 | All in AI；灵犀 3.0；君弘智投 60 多个 Agent | 智能体 1314 个、Skills 404 个；服务 8300 万人次 | 智能投顾月留存 90%+（自报） | B | 2026-08-18 |
| 华泰证券 | 智研 Skillhub + MCP；研报全维度智能预审；AI涨乐 2.0 | 约 1000 技术人员划入业务；1.6 万员工配数字分身；涨乐月活 100 万+ | 按天汇报「日化完成率」；效果未披露 | B/C | 2026-08-29、09-22 |
| 中金公司 | 员工投票选腾讯 WorkBuddy；分析师.Skill | 每天 Token 70 亿–100 亿；约 4000 投顾 | 从比 Token 转向算 ROI | C | 2026-10-30 |
| 广发证券 | 知识库机器人 | 每周问答 1 万次+ | 智能体问题约 30% 与知识库/RAG 有关 | B | 2026-08-31 |
| 汇添富 / 天弘 | AI研究员；AI Challenge 晨会质询研究员 | — | 汇添富称接管约 40% 基础案头工作 | C | 2026-10-25 |
| 中欧基金 | 投研 Agent 集成上百个 Skills | — | 检索效率 +60%，人工编制 -50%（自报） | B | 2026-08-11 |
| 中信建投 | 「信策」AI 投研中心 | — | 研究接收方从人变成「人 + AI」 | B | 2026-12-03 |
| BlackRock | Asimov 投研 agent | 每周 15 万份文档；300+ 投资人员常用；1000+ 看板 | 未披露收益 | C | 2026-11-19 |
| Balyasny | BAMAgent（Gemini） | 200+ 投资团队、80+ 数据库 | — | C | 2026-10-08 |
| Morgan Stanley | 与 Hebbia 签约；做 OpenAI 金融版设计伙伴 | 约 5000 人 | — | C | 2026-09 |
| 国新证券 / 国元证券 | 智能条件单、智能投顾 | 国新 3.25 万户签约，占活跃户 15%+；国元每 10 个活跃客户 1 个用 | — | B | 2026-09 |
| Evident 资管指数 | 30 家资管机构用例统计 | 320 个用例 | 约 55% 有可衡量影响 | C | 2026-11-17 |

【背景/二手】Bridgewater AIA Macro 约 45 亿美元、截至 9 月末 +16.4%（C，二手）；Man Group 称 20 多个 AI 生成的策略已投产（C）。

## 4 一线声音

### 4.1 调查

- <b>中证协 2025 研报业务统计</b>（2026-10 下发，媒体转述）：研究人员 7591 人（-3.68%），离职 1972 人次（+8.17%），新招 1644 人次（-4.03%）；机构佣金 158.94 亿元（-17.55%），公募分仓约为 2021 年一半；研报 20.55 万份（-11.54%）；点名「AI 生成不实研报内容」，要求不得直接采信未经核验的 AI 内容。
- <b>AIMA《Tools, Trust, and Talent》</b>（104 家，约 9980 亿美元，2026 上半年田野，11-12 发布）：97% 在实施；投资备忘录 77%、公司分析 73%、组合构建 31%（核心仅 7%）；60% 认为可解释性重要；41% 认为分析师岗位风险最大，没有人选基金经理；Claude 获准使用率 67%。
- <b>Macabacus 2026 AI Report</b>（N=223 客户与潜在客户，厂商调查）：62% 认为 AI 错误到过客户；85% 每份材料核查 30 分钟以上；只有 24% 有完整护栏。
- <b>Natixis</b>（2950 名顾问，2026 年 3–5 月）：71% 在用；48% 感到公司施压；68% 说整合比预期难。
- <b>Schwab 顾问基准</b>（2026-11）：9% 的顾问因为 AI 少招了一个人。
- <b>Aladdin/Forrester</b>（303 人）：87% 已部署。【背景】Mercer（131 家，2026 年 2–3 月）：55% 已整合，6% 用于决策，8% 看到回报改善。

### 4.2 样本说明

<callout icon="📊" color="blue_bg">
一线声音库共录 38 条：窗口内进入分析 31 条（高 10、中 21），背景 4 条，排除 3 条（荐股群、AI 炒股课、Substack 教程）。来源类型：记者采访约 22、独立个人（论坛/博客/GitHub/微博/HN）约 9、厂商案例 3，学术 0。地区：中国约 20、美国约 11、其他约 7。角色覆盖：券商研究所负责人与首席、公募/私募基金经理与创始人、对冲基金分析师、投行分析师与 VP、顾问与 RIA、高管、散户。正面 9、负面 13、复杂 16 左右。
</callout>

### 4.3 主题

1. <b>核验负担上移</b>：Raymond James 投行经理说 AI 把活做到 60%，分析师的日常变成核对，「连多一个逗号都睡不好」；WSO 上投行 VP 说审 AI 做的 PPT 和 Excel「很痛苦」，初级答不上追问；前卖方首席说禁止直接采信 AI 对写报告影响有限，但加重合规质控。
2. <b>初级岗位不补</b>：基金公司说初级研究员的活基本被 AI 取代、已不招；WSO 对冲基金分析师「设好 skill 后不再手建模型，否则已经招了两个初级」；另一家分析师被开除后没补人，经理自己多盖 40 只股票。
3. <b>AI 是坐标系，不是指令</b>：百亿私募划两条红线（不碰交易执行、不替人判断）；基金经理把 AI 打分当坐标系；现场调研、管理层状态感知仍要人做。
4. <b>管理层强推与 ROI 回摆</b>：华泰按天汇报「日化完成率」；中金从 Token 考核转向算 ROI；PLANADVISER 上顾问说「大家都有 AI 疲劳」；野村 CEO 回答员工「工作未必变轻松」。
5. <b>散户端的幻觉与骗局</b>：豆包编造业绩预告致亏 4.8 万（背景）；微博用户和豆包商量买股票赔了 40%；AI 工具大涨日找不到卖点；荐股群和 AI 炒股课大量出现。
6. <b>高手在拆分职责</b>：建模型的 agent 与下结论的 agent 互不读对方输出；「LLM 不算数」的 fail-closed skill；私募用 AI 回溯团队「说过却没做」的判断。

### 4.4 和机构叙事不一样的地方

- 机构讲「千个智能体、月留存 90%」，一线讲的是「核对」「审不动」「AI 疲劳」。数量指标（智能体数、Token、月活）多，效果指标（研报准确率、超额收益、人均产出）几乎没有。
- 机构讲「AI 投顾陪伴」，监管和媒体看到的是 AI 荐股骗局和散户被幻觉坑；数字人直播还受「持证真人出镜」限制，所以前端 AI 投顾比后台慢。
- 机构讲「赋能分析师」，统计显示研究人员在减、新招在减、5 年以上资深人员占比在升，即缩的是底部。
- 中信建投负责人说出了分析师的真实顾虑：方法做成产品后，自己的价值在哪。

### 4.5 最会用的人

<callout icon="🏆" color="yellow_bg">
层级：L1 问答 / L2 嵌进单个任务 / L3 自建工作流 / L4 agent 代办、人只审核 / L5 分工或收费方式已变。本行业高手已普遍到 L4，个别机构碰到 L5（不再招初级、人均 AI 预算进入成本结构）。普通从业者大多在 L1–L2：问答、写纪要、改 PPT。差距不在工具，而在三件事：把核验写进流程（算数、引用、交叉）、把「做研究」和「下结论」分开、持续把自己的方法沉淀成 skill。
</callout>

| 谁 | 层级 | 怎么做 | 怎么核验 | 证据与利益冲突 |
| --- | --- | --- | --- | --- |
| 梁力（云脊资产创始人） | L4 | AI 代理一小时出深度报告初稿；形成「底板、人工审校、AI 修正」闭环 | 人审后回灌 AI 修正 | 中证报现场演示（高）；私募创始人，无卖课 |
| 何理（止于至善） | L4，尝试 L5 | AI 回溯系统抓团队「说过却没做」的判断；每人每年 5 万元 AI 额度 | 用历史判断对账 | 中证报（高）；无卖课 |
| Yuu Tsang | L3–L4 | fail-closed 股票研究 skill：LLM 不算数，数值来自代码，缺数据就停 | 自评 76/100，公开失败点 | 可核实产出物：[github.com/yutsang/public-skills；个人顾问身份](http://github.com/yutsang/public-skills%EF%BC%9B%E4%B8%AA%E4%BA%BA%E9%A1%BE%E9%97%AE%E8%BA%AB%E4%BB%BD) |
| davidalmeida90 | L4 | 开源 equity-research-agents：建模 agent 与结论 agent 隔离 | 防「调参凑答案」 | 可核实产出物：GitHub 仓库；身份未核实 |
| Joshua Samuel | L4 | 用 Hermes 搭 agent 研究部，约 20 个定时任务 | 买不买仍自己读财报 | Substack 自述，身份自称（中） |
| BlackRock Tony Kim 团队（Asimov） | L4（机构级） | agent 每周读 15 万份文档，300+ 投资人员用 | 未公开 | Evident 转述（中） |
| WSO 对冲基金分析师 | L4→L5 信号 | 设好 skill 后不再手建模型，不再招初级 | 未说明 | 匿名论坛（中） |

卖课或卖工具的：无（Macabacus 访谈是厂商渠道，未列入高手）。

### 4.6 没覆盖的

- 中国一线卖方分析师第一人称很少；雪球、小红书、脉脉、知乎没读到，中文一线主要靠中证报、中国基金报、每经、经观的转述。
- 中证协报告原文未公开，只能用媒体转述。
- Bridgewater、Rogo 的数字是二手；Mercer 田野在窗口外；量化私募基本不透明。
- 投顾和理财经理本人的声音中国几乎没有。

## 5 收缩与回摆

- 某资管机构风控智能体被合规叫停，理由是出错谁担责（经观 2026-08-10）。
- 某私募内测投研智能体三成决策无法解释（同上）；「AI 原生基金」仍在内测。
- 地产周报把 2024 年国常会当成 2026 年新政，AI 幻觉进了正式研报（财联社 2026-06-15）。
- 中金从 Token 考核转向 ROI（2026-10-30）。
- 深圳证监局曝光 AI 荐股骗局（2026-06-11）；华鑫不急于推前端 AI 投顾；数字人直播受持证真人出镜限制。
- Hebbia 据报放弃新一轮融资。
- 【背景】Substantive Research：中层分析师离开约 740 人（2026-05）。

## 6 卡点

<b>核心卡点：核验和签字责任没有随着产出量一起下降。</b>

1. 责任：投资建议、研报、风控都需要持牌的人签字；AI 产出越多，签字人的核验量越大（Macabacus 85% 每份 30 分钟以上）。
2. 可解释：组合构建、风控用不进去，因为监管和投委会要解释（AIMA 60%；私募三成决策无法解释）。
3. 数据与权限：客户数据不能出域，机构只能自建或用私有化；给 agent 权限要先分清读、写、删（Schwab）。
4. 商业模式：卖方研究按分仓收费，AI 让研报变多变便宜，但佣金在缩，价值没地方计量。
5. 人才断层：不招初级，未来的 VP 从哪来。

## 7 谁在卖

| 谁 | 卖什么 | 规模/客户 | 证据 | 日期 |
| --- | --- | --- | --- | --- |
| OpenAI | ChatGPT for Financial Services（GPT-6 Astra，自托管 Daloopa、PitchBook、LSEG News 等数据，带细粒度引用） | Morgan Stanley、Evercore 设计伙伴 | B | 2026-09-10 |
| Anthropic | Claude for Financial Services；Claude for Financial Advisors（接 Schwab、BlackRock、Addepar 等） | Schwab 服务的 1.6 万家 RIA | B | 2026-05-05、09-14 |
| Rogo | 投行与研究 agent | 年收入 5000 万美元+，估值 20 亿；Citi 等投资 | C（二手） | 2026 下半年 |
| Hebbia | 文档研究 agent | 年收入近 5000 万美元；Morgan Stanley 约 5000 人 | C | 2026 |
| 腾讯 WorkBuddy 金融版 | 员工 agent 平台 | 250 家机构、264 项技能；中金选用 | B | 2026-10 |
| 数据商 | 万得 MCP、FactSet、S&P、LSEG 插件/连接器 | — | B | 2026 |
| 东方财富妙想 | 投资者端 AI 助手 | — | B | 2026 |
| 机构自建 | Asimov、BAMAgent、君弘灵犀、华泰智研 | 见第 3 节 | B/C | 2026 |

## 8 新东西（2026-09-07 之后）

- Claude for Financial Advisors（09-14）：把托管、CRM、组合报告接进 Claude，带会前准备、合规检查 skill。
- ChatGPT for Financial Services（09-10）：OpenAI 自己托管金融数据并做引用，绕开 MCP 接数据的麻烦。
- davidalmeida90/equity-research-agents（09-21）：建模与结论 agent 隔离，可搬到任何「需要独立复核」的行业。
- 天弘 AI Challenge（10-25）：AI 在晨会上当场质疑研究员观点，AI 当「反方」而不是「作者」。
- 中信建投「信策」AI 投研中心（11-19 / 12-03）：研究成果给人和 AI 两种接收方。

## 9 进场

<b>第一个项目：给券商研究所做「AI 研报预审 + 来源台账」。</b> 每个数字、日期、政策引用都对到原始来源；发布前拦截事实错误与过期政策（正好对着中证协点名的问题和地产周报乌龙）。

- 指标：事实错误拦截率、合规退回率、每篇核验时间、发布后更正次数。
- 为什么先做这个：合规是刚需、有现成的痛点案例、不碰投资决策、数据在研究所内部。<br /><b>第二个项目：投顾会前准备 + 留痕</b>（接托管与 CRM，生成会前摘要和合规记录），对标 Claude for Financial Advisors。

<toggle>
面试题（FDE 视角）

- 研究所说「我们已经有上千个智能体了」，你怎么判断哪些值得保留？（看效果指标，不看数量）
- 如何设计一个不让 LLM 算数的研报流水线？数值从哪来，缺数据时怎么办？
- 合规要求「不得直接采信未经核验的 AI 内容」，你的系统怎么证明内容被核验过？
- 投行 VP 抱怨审 AI 产出更累，你怎么降低审核成本而不是增加产出？
- 卖方研究被 AI 封装成 Skill 后，怎么计量和收费？
- 为什么组合构建和风控很难用 agent？你会先做哪一块？
</toggle>

## 10 证据薄弱处

- 中国机构数字（智能体数、月留存、效率提升）几乎全是自报，B 级，缺第三方核实。
- 中证协报告只看到媒体转述。
- AIMA、Macabacus、Natixis 都是行业协会或厂商调查，样本有自选偏差；Macabacus 是工具厂商，利益冲突明显。
- Bridgewater、Rogo、Hebbia 收入数字二手；Situational Awareness 的「快 2–3 倍」来自外泄投资者信，有利益冲突。
- 一线声音里中国在职卖方分析师本人几乎没有，判断 3 主要依赖海外论坛与统计数据。

## 来源

<b>第 3 节</b>

- 国泰海通 2026 中期提质增效报告（港交所，2026-08-18，B）：[https://www.hkexnews.hk/listedco/listconews/sehk/2026/0818/2026081801769.pdf](https://www.hkexnews.hk/listedco/listconews/sehk/2026/0818/2026081801769.pdf)
- 移动支付网：国泰海通 1314 个智能体（2026-09-07，C）：[https://www.mpaypass.com.cn/news/202609/07155521.html](https://www.mpaypass.com.cn/news/202609/07155521.html)
- 证券之星：券商中期业绩说明会 AI 话题（2026-09-09，C）：[https://k.sina.cn/article\_1850649324\_6e4eaaec02002izqm.html](https://k.sina.cn/article_1850649324_6e4eaaec02002izqm.html)
- 中国经营报：华泰 AI 改造（2026-09-22，C）：[https://finance.sina.com.cn/jjxw/2026-09-22/doc-inistmev8807024.shtml](https://finance.sina.com.cn/jjxw/2026-09-22/doc-inistmev8807024.shtml)
- 21 世纪经济报道：中金 Token 与 ROI（2026-10-30，C）：[https://www.21jingji.com/article/20261030/herald/475508742f93b620a8a3d48669a663a3.html](https://www.21jingji.com/article/20261030/herald/475508742f93b620a8a3d48669a663a3.html)
- 上海证券报：基金投研 Agent（2026-08-11，C）：[https://www.stcn.com/article/detail/4068365.html](https://www.stcn.com/article/detail/4068365.html)
- 每经：中信建投 AI 投研中心（2026-12-03，C）：[https://www.21jingji.com/article/20261203/herald/845ad31b9676e9f96ba0510356fd735e.html](https://www.21jingji.com/article/20261203/herald/845ad31b9676e9f96ba0510356fd735e.html)
- Evident：Top AI asset managers / Asimov（2026-11-19，C）：[https://evidentinsights.com/bankingbrief/top-ai-asset-managers](https://evidentinsights.com/bankingbrief/top-ai-asset-managers)<br /><b>第 4 节</b>
- 中国基金报：中证协研报统计（2026-10-14，C）：[https://www.chnfund.com/article/AR7a464397-9129-aba3-b61b-3a244bf502d1](https://www.chnfund.com/article/AR7a464397-9129-aba3-b61b-3a244bf502d1)
- 界面：中证协七条方案（2026-10-16，C）：[https://www.jiemian.com/article/15195203.html](https://www.jiemian.com/article/15195203.html)
- 证券日报：结构优化 AI 赋能（2026-10-15，C）：[http://epaper.zqrb.cn/html/2026-10/15/content\_1279550.htm](http://epaper.zqrb.cn/html/2026-10/15/content_1279550.htm)
- AIMA 新闻稿（2026-11-12，A/B）：[https://www.aima.org/article/press-release-gen-ai-moves-deeper-into-the-front-office-but-not-beyond-human-accountability.html](https://www.aima.org/article/press-release-gen-ai-moves-deeper-into-the-front-office-but-not-beyond-human-accountability.html)
- Macabacus 2026 AI Report（2026，B，厂商）：[https://macabacus.com/lp/ai-report](https://macabacus.com/lp/ai-report)
- 中证报：私募 AI 实践（2026-06-01，C）：[https://www.21jingji.com/article/20260601/herald/f9775be9af657ea33ca90b78ea690e7f.html](https://www.21jingji.com/article/20260601/herald/f9775be9af657ea33ca90b78ea690e7f.html)
- 中国基金报：基金经理用 AI（2026-06-15，C）：[https://www.chnfund.com/article/AR20260614035002815](https://www.chnfund.com/article/AR20260614035002815)
- 每经：前卖方首席与研究所负责人（2026-10-14，C）：[https://www.nbd.com.cn/articles/2026-10-14/4604291.html](https://www.nbd.com.cn/articles/2026-10-14/4604291.html)
- WSO：AI is insane（2026-11-06，D/一线）：[https://www.wallstreetoasis.com/forum/investment-banking/ai-is-insane](https://www.wallstreetoasis.com/forum/investment-banking/ai-is-insane)
- WSO：AI/job update（2026-10-22，D/一线）：[https://www.wallstreetoasis.com/forum/hedge-fund/aijob-update](https://www.wallstreetoasis.com/forum/hedge-fund/aijob-update)
- Macabacus × Raymond James 访谈（2026-11-13，B，厂商）：[https://macabacus.com/blog/ai-in-investment-banking-raymond-james](https://macabacus.com/blog/ai-in-investment-banking-raymond-james)
- PLANADVISER（2026-11-25，C）：[http://www.planadviser.com/where-advisers-should-be-cautious-about-using-ai-tools/](http://www.planadviser.com/where-advisers-should-be-cautious-about-using-ai-tools/)
- InvestmentNews：Schwab 护栏（2026-11-30，C）：[https://www.investmentnews.com/transformation/agentic-ai-tests-client-trust-for-rias-as-schwab-urges-guardrails/269242](https://www.investmentnews.com/transformation/agentic-ai-tests-client-trust-for-rias-as-schwab-urges-guardrails/269242)
- eFinancialCareers：野村 CEO（2026-12-02，C）：[https://www.efinancialcareers.com/news/nomura-ceo-ai](https://www.efinancialcareers.com/news/nomura-ceo-ai)
- Business Insider：Aschenbrenner（2026-11-30，C）：[https://www.businessinsider.com/leopold-aschenbrenner-says-ai-analysts-up-to-3-times-faster-2026-11](https://www.businessinsider.com/leopold-aschenbrenner-says-ai-analysts-up-to-3-times-faster-2026-11)
- Traders Magazine：高盛 Marquee（2026-09-10，C）：[https://www.tradersmagazine.com/featured\_articles/goldman-sachs-sees-ai-reshaping-institutional-investing/](https://www.tradersmagazine.com/featured_articles/goldman-sachs-sees-ai-reshaping-institutional-investing/)
- 微博用户（新浪转载，2026-10-13，D）：[https://www.sina.cn/news/detail/5353588307006137.html](https://www.sina.cn/news/detail/5353588307006137.html)
- 信息时报：股民 AI 工具（2026-08-07，C）：[https://huacheng.gz-cmc.com/pages/2026/08/07/55e22d99cff04eaea822329444e235a5.html](https://huacheng.gz-cmc.com/pages/2026/08/07/55e22d99cff04eaea822329444e235a5.html)
- HN：对冲基金从业者评多 agent 交易（2026-09-08，D）：[https://news.ycombinator.com/item?id=49606604](https://news.ycombinator.com/item?id=49606604)<br /><b>第 4.5 节</b>
- Yuu Tsang：fail-closed equity research（2026-08-26，B/一线）：[https://ytsang.com/insights/fail-closed-equity-research/](https://ytsang.com/insights/fail-closed-equity-research/)
- davidalmeida90/equity-research-agents（2026-09-21，B/一线）：[https://github.com/davidalmeida90/equity-research-agents](https://github.com/davidalmeida90/equity-research-agents)
- Joshua Samuel Substack（2026-08-06，D）：[https://joshuasamuel88.substack.com/p/my-ai-research-setup-and-the-one](https://joshuasamuel88.substack.com/p/my-ai-research-setup-and-the-one)<br /><b>第 5 节</b>
- 经济观察报：风控智能体叫停、私募黑盒（2026-08-10，C）：[http://m.eeo.com.cn/2026/0810/993363.shtml](http://m.eeo.com.cn/2026/0810/993363.shtml)
- 财联社：地产周报 AI 乌龙（2026-06-15，C）：[https://www.21jingji.com/article/20260615/herald/b4acc48a7bf7a66b6b14788341d85cbb.html](https://www.21jingji.com/article/20260615/herald/b4acc48a7bf7a66b6b14788341d85cbb.html)
- 新华网：AI 荐股骗局（2026-06-15，C）：[http://www.news.cn/finance/20260615/54afb8f3b54e4c9995dbcffa79998938/c.html](http://www.news.cn/finance/20260615/54afb8f3b54e4c9995dbcffa79998938/c.html)<br /><b>第 7、8 节</b>
- OpenAI：Introducing ChatGPT for Financial Services（2026-09-10，B）：[https://openai.com/index/introducing-chatgpt-financial-services/](https://openai.com/index/introducing-chatgpt-financial-services/)
- Reuters：OpenAI 金融版（2026-09-10，C）：[https://www.reuters.com/business/openai-launches-chatgpt-financial-services-industry-2026-09-10/](https://www.reuters.com/business/openai-launches-chatgpt-financial-services-industry-2026-09-10/)
- Anthropic：Claude for Financial Advisors（2026-09-14，B）：[https://claude.com/resources/articles/claude-for-financial-advisors](https://claude.com/resources/articles/claude-for-financial-advisors)
- Schwab 新闻稿（2026-09-14，B）：[https://pressroom.aboutschwab.com/news-details/2026/Charles-Schwab-and-Anthropic-to-Bring-Claude-to-Independent-Registered-Investment-Advisors/default.aspx](https://pressroom.aboutschwab.com/news-details/2026/Charles-Schwab-and-Anthropic-to-Bring-Claude-to-Independent-Registered-Investment-Advisors/default.aspx)
</content>
</page>

<parent-data-source-schema url="collection://420d45e5-2667-81eb-bd8d-000b10f5aa0a">
The SQLite table definition for this page's parent data source. Use these column names and option values to set this page's properties, create sibling pages, or query the data source.
Rows mode can also query it: it takes structured filters and sorts, returns up to 100 rows, and keeps mentions, links, and formatting in property values.
<sqlite-table>
CREATE TABLE IF NOT EXISTS "collection://420d45e5-2667-81eb-bd8d-000b10f5aa0a" (
	url TEXT UNIQUE,
	createdTime TEXT, -- ISO-8601 datetime string, automatically set. This is the canonical time for when the page was created.
	"date:最近核实:start" TEXT, -- ISO-8601 date or datetime string. Use the expanded property (date:<column_name>:start) to set this value.
	"date:最近核实:end" TEXT, -- ISO-8601 date or datetime string, can be empty. Must be NULL if the date is a single date, and must be present if the date is a range. Use the expanded property (date:<column_name>:end) to set this value.
	"date:最近核实:is_datetime" INTEGER, -- 1 if the date is a datetime, 0 if it is a date, NULL defaults to 0. Use the expanded property (date:<column_name>:is_datetime) to set this value.
	"版本" TEXT,
	"优先级" TEXT, -- one of ["高", "中", "低"]
	"date:证据窗口:start" TEXT, -- ISO-8601 date or datetime string. Use the expanded property (date:<column_name>:start) to set this value.
	"date:证据窗口:end" TEXT, -- ISO-8601 date or datetime string, can be empty. Must be NULL if the date is a single date, and must be present if the date is a range. Use the expanded property (date:<column_name>:end) to set this value.
	"date:证据窗口:is_datetime" INTEGER, -- 1 if the date is a datetime, 0 if it is a date, NULL defaults to 0. Use the expanded property (date:<column_name>:is_datetime) to set this value.
	"状态" TEXT, -- one of ["未开始", "调研中", "待验收", "已定稿"] Default: "未开始".
	"一句话结论" TEXT,
	"大类" TEXT, -- one of ["教育与知识", "专业服务", "金融", "医疗健康", "内容与创意", "商业与消费", "工业与实体", "科技与软件", "公共部门", "生活服务"]
	"行业" TEXT
)
</sqlite-table>
</parent-data-source-schema>