# 选料与大纲：01-Go标准库netpoll深度剖析

原文：https://app.notion.com/p/423d45e5266781b9bf52f87bda7c4688

## 选料
- 一句话主题：Go 把非阻塞 Socket 和 epoll 嵌进 GMP 调度器，用同步写法换来异步性能；pollDesc 是这件事的枢纽。
- 贯穿主线：pollDesc 这张“连接登记卡”：rg 记谁在等，rt 记何时超时，seq 防旧事件。四层结构一节列出，后面每节都回到它。
- 钩子：fd 七号被 close 后复用给新连接，正要 read 的协程读走新连接的数据（开场抛出，实战真相二揭晓）。
- 伏笔：结构体里的 rseq（进阶一回收）、rg 的四种取值（进阶二回收）、pollDesc 地址塞进 epoll_event.data（进阶一回收）；开头三个问题分别在主链路、实战三、进阶三回收。
- 留下和舍弃：
  - 结构体代码：只念关键字段和含义，不念类型。
  - Deadline 正确写法的代码：压成一句“每次 Read 前推一次”。
  - 栈内存图表、饼图：数字放进台词。
  - 端到端时序图：按步骤口述。

## 大纲
1. 开场：七号 fd 串包钩子；笔记开头的三个问题。
2. 同步写法、异步性能：三条路；EAGAIN、gopark、goready。回收问题一。
3. 四层包装与两张卡片：poll.FD 和 pollDesc 的字段，埋伏笔。搭档：“听着都是给后面埋的。”
4. 一次 Read 全程与谁调 epoll_wait：findRunnable、sysmon 十毫秒兜底。搭档问“有专门的 epoll 线程？”
5. 四个实战真相：Deadline 是时间点；Close 不串包（揭晓钩子）；磁盘文件不走 netpoll（回收问题三）；十万空闲连接的内存。
6. 三个底层巧思：pollCache 与 seq；rg 四状态 CAS；eventfd 门铃（回收问题二）。
7. 收尾：搭档总结，主讲点出三处防的都是“过时的操作碰上新状态”，引出 CloudWeGo Netpoll。
