# 选料与大纲：02-字节CloudWeGo-Netpoll源码精读

原文：https://app.notion.com/p/423d45e5266781d9b447d3893d318d50

## 选料
- 一句话主题：CloudWeGo Netpoll 只换掉了标准库的两样东西，一连接一协程、每次读都拷贝切片；换来的代价是内存要你自己还（Release），用错了就是 OOM 或串数据。
- 贯穿主线：两个痛点（几十万空闲长连接吃内存、高吞吐下拷贝和 GC 抖 P99）。每个组件、每个巧思都回答“它解决的是哪个痛点”；三个坑都是“为了省拷贝付出的代价”。
- 钩子：一段看起来没毛病的代码：取出一个包，丢给异步协程存库，然后 Release。线上存进数据库的，却是另一个请求的数据。开场抛出，坑二揭晓。
- 伏笔：
  - 对比表里“epoll 触发模式：标准库 ET，Netpoll 默认 LT”，先点一句不解释，巧思一回收。
  - LinkBuffer 节点“从内存池借来”，巧思三 mcache 回收。
  - 示例代码里 defer reader.Release()，坑一、坑二回收。
  - “业务在 gopool 里跑”，坑三回收。
- 留下和舍弃：
  - 对比表四行：全保留，口述。
  - 餐厅比喻：原文自己的比喻，一句带过。
  - 四个组件：保留，强调 FDOperator 是身份证、connection 左手右手。
  - LinkBuffer 结构图：口述 head、read、write 三个指针。
  - 十万连接乘六十四 KB 等于六点四 GB：保留。第二根柱子是示意，不念数字。
  - 示例代码：口述四步（Peek 四字节、Next 整包、Release、Malloc 加 Flush）。
  - 选型：保留三类人和两个限制（不支持 Windows、不内置 crypto tls）。
  - 三个坑、三个巧思：全保留。
  - 思维导图：舍弃。

## 大纲
1. 开场：抛钩子（串数据），说明这一期是上一期标准库 netpoll 的续篇；两个痛点。
2. 换掉了什么：四行对比；餐厅比喻一句；埋 LT 伏笔。
3. 四个组件：EventLoop、PollManager 和 Poller、FDOperator、connection 和 LinkBuffer；数据流走一遍。
4. LinkBuffer：用户态零拷贝的含义；连续数组的两个问题（六点四 GB）；链表加三指针；三个好处；示例代码四步。搭档追问：跨节点怎么办。
5. 选型：绝大多数人不用直接写；两个限制。
6. 三个坑：忘 Release 会 OOM；Release 后还持有切片会串数据（揭晓钩子）；OnRequest 不设超时拖死 gopool。主讲偏好：坑二是零拷贝的“原罪”。
7. 三个巧思：LT 而非 ET（回收伏笔，搭档质疑“不是说 ET 才高性能”）；readv/writev 和 barrier；operatorCache 和 mcache。
8. 收尾：搭档总结，主讲补一句，引出下次（gnet 和 Netpoll 有什么不同）。
