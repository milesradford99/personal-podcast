# 选料与大纲：01-LLM推理原理与系统性能瓶颈

原文：https://app.notion.com/p/423d45e5266781b6a8a8cd15903e9cc8

## 选料
- 一句话主题：推理分两段，Prefill 读题吃算力、Decode 吐字卡在显存带宽；把卡撑爆的是 KV Cache；引擎优化和应用习惯都围着这两点。
- 贯穿主线：Decode 每吐一个字都要把整套权重从显存搬一遍（“搬书”）。解释加并发划算、量化提速、投机解码三处。
- 钩子：System Prompt 开头加一行当前时间，账单和首字延迟一起飙升（开场抛出，讲完 Prefix Caching 后揭晓）。
- 伏笔：开头四个怪现象，分别在两个阶段、KV Cache、观测指标、前缀缓存处回收；承接上一集“KV Cache 是天花板”。
- 留下和舍弃：
  - Token 常识：压成两句。
  - 三个指标表：保留 TTFT、TPOT、Throughput 的含义。
  - vLLM 启动命令：只保留结论（max model len 别拉满），不念命令行。
  - Prometheus 指标：保留三个名字和判断方法，压缩成两段。
  - mermaid 图和图表：舍弃，数字放进台词。

## 大纲
1. 开场：时间戳钩子，列四个怪现象。搭档：“多了十几个字能涨多少？”
2. 文字接龙与两个阶段：Prefill/Decode，TTFT/TPOT/Throughput。搭档抢先对上第一个怪现象。
3. 读题吃算力、答题在搬书：主线首次出现；加并发为什么划算。
4. KV Cache 草稿纸：三百二十 KB 每 token 的账；对上上一集的二点五 GB；回收第二个怪现象。
5. 引擎三招：PagedAttention、Continuous Batching、Prefix Caching。搭档问“跟虚拟内存一个思路？”
6. 揭晓钩子与四个坑：前缀逐字匹配；max model len；max tokens；停止生成；三个观测指标；回收第三个怪现象。
7. 进阶：量化（主线第二次）、投机解码（主线第三次，搭档质疑“会不会变差”）、PD 分离与 Chunked Prefill。
8. 收尾：搭档总结，主讲点出量化和投机解码都在回答“搬书”问题，引出分布式推理。
