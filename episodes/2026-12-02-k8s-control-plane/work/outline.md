# 选料与大纲：01-Kubernetes控制面调度器与Cilium网络

原文：https://app.notion.com/p/423d45e52667812b9f5ac0743138062c

## 选料
- 一句话主题：K8s 里没有谁直接指挥谁，所有组件都盯着 apiserver 背后的同一份账本，各自把现实往期望上追；日常的坑和底层的升级，都能放回这张图里理解。
- 贯穿主线：声明式加调谐循环。“期望”写在 etcd，“实际”由各组件追。扩容卡 Pending、发版 502、探针雪崩，本质都是“期望”和“实际”之间的时间差或判断错。
- 钩子：滚动发版时，“把 Pod 从流量里摘掉”和“给容器发 SIGTERM”是同时进行的。开场抛出，坑二揭晓。
- 伏笔：List-Watch 本地缓存（开头讲），在 Cilium 段对照“查表”回收不太合适，改为在坑二回收：摘流量也是一条要传到各处的变更。——原文没明说传播机制，只说“网络规则还没把老 Pod 摘干净”，所以只点到“网络规则还没更新”，不展开 Watch 传播。
  另一处伏笔：HPA 只盯 CPU（第二节），在 GPU 段回收“GPU 排队爆了而 CPU 才百分之二十”。
- 留下和舍弃：
  - 所有 mermaid 图：口述其中的关键关系，不念图。
  - HPA 与 HTTPRoute 的 YAML：只念关键字段（最小三最大三十、目标百分之六十五、缩容稳定窗口三百秒；权重九十比十）。
  - 排障命令：只说 describe 看 Events、logs 加 previous。
  - 小结思维导图：舍弃，由搭档收尾总结。
  - 原文的快递分拨中心比喻：只用“盯着一块白板”一句，不展开角色扮演。

## 大纲
1. 开场：原文四个现象；抛出钩子（发版 502 的“同时”）。
2. 白板与调谐：etcd、apiserver、controller-manager、scheduler、kubelet；声明式；List-Watch。搭档问：几千个组件都盯着 apiserver，不会被打爆吗？
3. 调度两步与 Pending：过滤、打分；全部淘汰就 Pending。
4. HPA 与 KEDA：HPA 盯 CPU 的盲区；KEDA 盯积压、缩到零；HPA 配置里的缩容稳定窗口。搭档质疑：缩到零，第一个请求怎么办？——原文没讲，改为搭档问“那 HPA 还要不要”，主讲按原文：Web API 用 HPA 很好。
5. 流量进出：Service 固定地址；Ingress 注解之痛；Gateway API 分工、九十比十灰度。
6. 四个坑：Pending/CrashLoop 两条命令；发版 502（揭晓钩子，preStop sleep 十秒、优雅停机、宽限六十秒）；requests 与 limits；探针雪崩。搭档在 limits 处质疑“CPU 不设上限不怕被邻居吃满？”主讲按原文：靠 requests 保基本盘。
7. Cilium：iptables 线性匹配、刷大表；BPF Map 常数时间；Socket-LB 在 connect 时改地址；Hubble。
8. AI 调度：Gang Scheduling 死锁例子；DRA。回收 HPA 伏笔不必，保持简洁。
9. 收尾：搭档总结三点，主讲补一句，引出继续阅读（client-go Informer 怎么写出本地缓存）。
