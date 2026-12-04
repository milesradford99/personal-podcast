# 选料与大纲：《gnet 事件循环与 gopool 协程池精读》

## 一、选料

### 1. 一句话主题
`gnet` 靠单核独占的 `epoll` 事件循环和共享读缓冲扛住百万级长连接，`gopool` 靠并发闸门、统一 `panic` 兜底和对象复用接管所有耗时业务，两者之间只隔着一条铁律：I/O 线程绝不阻塞，连接对象绝不跨协程乱碰。

### 2. 贯穿主线
**连接的所有权边界与 I/O 线程的零阻塞原则**。
这条规则反复贯穿全集所有设计与踩坑：
- 为什么 `OnTraffic` 里不能查库或发 HTTP（一个 EventLoop 扛几万条连接，阻塞就是群体卡死）；
- 为什么 `c.Next()` 拿到的切片必须先拷贝再扔给 `gopool`（共享 64KB 读缓冲归 EventLoop 所有，返回即复用）；
- 为什么业务算完不能调 `c.Write()` 必须走 `c.AsyncWrite()`（连接对象无锁、由所属 EventLoop 独占）；
- 为什么 `AsyncWrite` 要费劲走无锁队列加 `eventfd`（把跨协程写请求转交回连接所属的 EventLoop）；
- 为什么 `gopool` 宁愿手写单向链表也不用 `chan func()`（防止队列满时反向堵死调用方 `EventLoop`）。

### 3. 开场钩子
抛出两个在 Go 标准库 `net` 里完全正常、搬到 `gnet` 里直接酿成生产事故的真实写法：
1. 在 `OnTraffic` 回调里查一次 50 毫秒的 MySQL，结果同核几万条长连接瞬间集体假死；
2. 把 `c.Next()` 拆出来的切片直接丢进异步协程，结果高并发下用户 A 读到了用户 B 的请求数据（内存串包）。
开场先抛现象、吊出悬念，不立刻拆解底层原理，到第四、五章逐一揭晓回收。

### 4. 伏笔设计
- **伏笔 1（共享缓冲与省内存的账）**：第四章解释串包时点出“每个 EventLoop 共用一块 64KB 读缓冲”，埋下“如果一个包没收齐、只来了一半，下一条连接又要覆盖这块 64KB，那半截包去哪了？这也是十万空闲连接内存几乎不涨的关键” → 在第五章拆解按需溢出 `RingBuffer` 与 400MB 内存账时回收。
- **伏笔 2（`AsyncWrite` 的第二个参数 `callback`）**：第四章讲 `c.AsyncWrite(resp, nil)` 时顺嘴问一句“第二个参数经常传 `nil`，它什么时候不能传 `nil`？” → 在第五章深挖 `AsyncWrite`、内核 `EAGAIN`、`outboundBuffer` 与 `EPOLLOUT` 后回收（用于安全归还复用的写缓冲，且回调跑在 EventLoop 里不能阻塞）。
- **伏笔 3（无界链表的代价）**：第六章夸完 `gopool` 用单向链表避免堵死 `EventLoop` 后，立刻追问“没有上限的链表，难道没有把风险转移到别的地方吗？” → 紧接着展开无界链表缺少背压、下游雪崩时的 OOM 风险与生产对策。

### 5. 留下与舍弃
- **留下**：
  - `gnet` + `gopool` 分工原则（收包 → 派活 → 回写）；
  - 三大 Go 网络方案对比（标准库 `net`、CloudWeGo Netpoll、`gnet + gopool`）；
  - `gnet` 两种多核架构（主从 Reactor 与 `SO_REUSEPORT` 多主对称）；
  - `EventHandler` 事件回调（`OnOpen`、`OnTraffic`、`OnClose`）与长度头拆包逻辑；
  - 实战三条铁律（`OnTraffic` 不阻塞、异步前 `make + copy`、跨协程必用 `AsyncWrite`）；
  - 底层三大巧思（`AsyncWrite` 无锁队列 + `eventfd` 唤醒、64KB 共享读缓冲 + 半包进 `RingBuffer`、`gopool` 单向链表代替 `chan`）；
  - `gopool` 三个工程价值（并发硬闸门、统一 `PanicHandler` 兜底、`sync.Pool` 复用）与内部流转（`CtxGo`、`ScaleThreshold`、空闲 worker 自动退出不留僵尸协程）。
- **舍弃**：
  - **原笔记开头的“高并发快递站前台与施工队”拟人比喻**：不符合播客“不加虚构比喻、直接用工程语言对话”的风格，直接用“事件循环 I/O 协程”和“业务协程池”讲清分工，更干净利落。
  - **完整代码逐行朗读与所有 Mermaid 图表视觉元素**：不适合纯音频收听，把 `OnTraffic` 代码逻辑压缩成口语化的步骤流（先 `Peek` 看 4 字节长度头 → 凑齐再 `Next` → 拷贝进新切片 → 扔 `gopool` → `AsyncWrite` 回写）。
  - **重复性的“小结”清单**：最后由搭档 A 用口语提炼收束，不机械复述四条要点。

### 6. 对原笔记的勘误与质量补全点（核查权威源码后）
1. **【勘误】`eventfd` 写入字节数错误**：原笔记写“往 `eventfd` 里写 1 个字节”。Linux `eventfd(2)` 维护的是 64 位无符号整数计数器，每次 `write` 必须写入 **8 字节**（`uint64` 的 1），写 1 字节会直接返回 `EINVAL`。同时补充唤醒合并优化（原子标志位检查，避免高并发下重复系统调用）。
2. **【勘误】`OnTraffic` 示例代码漏了 `for` 循环防粘包**：原笔记示例只 `Peek` + `Next` 一次就 `return gnet.None`。TCP 是字节流，一次 `read` 可能粘着多个完整包，生产代码必须用 `for` 循环把缓冲区里所有收齐的包拆完再返回。
3. **【补全】`AsyncWrite` 遇到 `EAGAIN` 的完整链路与 `AsyncCallback`**：原笔记只讲到唤醒后写进 Socket，补全当内核发送缓冲区满返回 `EAGAIN` 时，gnet 把剩余字节写入连接私有的 `outboundBuffer` 并注册 `EPOLLOUT`，等可写再刷出；以及 `AsyncCallback` 跑在 EventLoop 上、用于安全归还池化 buffer 且不可阻塞。
4. **【补全与澄清】`gopool` 单向链表的锁与无界 OOM 风险**：澄清 `gopool` 的链表入队出队是用轻量 `taskLock`（`sync.Mutex`）保护的，并非无锁；更关键的是补齐原笔记漏掉的反面权衡——无界链表缺乏背压，下游挂掉时持续拷贝入队会直接撑爆内存 OOM，生产需结合 `TaskCount()` 监控限流或用 `gopool.NewPool` 按业务隔离池子。
5. **【补全】`gopool.CtxGo` 中 `ctx` 的真实作用与 `ScaleThreshold`**：说清 `ctx` 主要用于透传给 `PanicHandler(ctx, r)` 打印带 traceID 的错误日志（并非自动取消排队任务），以及 `ScaleThreshold`（默认 1）的扩容触发条件；顺带提一句字节已将该库演进维护在 `cloudwego/gopkg/concurrency/gopool`。
6. **【补全】`SO_REUSEPORT` 多主模式的真实权衡**：原笔记只夸它消灭 `Accept` 瓶颈，补全长连接流量不均时的负载倾斜问题，解释为什么 `gnet` 默认仍选主从 Reactor（可配 `LeastConnections`）。

---

## 二、分章大纲（目标总字数 ~7,100 字）

### 第 1 章：开场——两个在标准库里正常、在 gnet 里就是事故的写法（~700 字）
- **内容**：直接抛钩子（50ms 查库拖死同核几万连接 + 没拷贝 `c.Next()` 导致串包），引出 `gnet` + `gopool` 组合，点明全集主线：连接所有权边界与 I/O 线程零阻塞。
- **啊哈时刻**：同样是写 Go 服务端，标准库里理所当然的同步操作和切片传递，在事件循环模型下全成了雷。
- **搭档互动**：A 接住串包现象，直接反应“这比挂进程还吓人，线上查这种内存踩踏能查到怀疑人生”。

### 第 2 章：定位与选型——有了标准库 net 和 Netpoll，为什么还要 gnet？（~950 字）
- **内容**：对比标准库 `net`、CloudWeGo Netpoll 和 `gnet + gopool` 的模型差异（同步阻塞 vs 兼容同步+`LinkBuffer` vs 纯事件回调）。明确 95% 常规微服务和 API 用标准库就够，`gnet` 专打几十万到百万级长连接网关、IM、IoT、自定义协议代理。
- **啊哈时刻**：`gnet` 不是标准库的全面升级替代品，而是用“写起来更费脑的事件回调”，换取百万长连接下的极致内存和 CPU 压榨。
- **搭档互动**：A 质疑“现在 Go 1.24 到 1.26 标准库 `net` 性能已经很猛了，团队真有必要引入事件回调折磨自己吗？”

### 第 3 章：gnet 的多核骨架与拆包逻辑（~1,150 字）
- **内容**：
  - 两种多核架构：默认主从 Reactor（Main Loop `Accept` + `RoundRobin`/`LeastConnections`/IP 哈希分发给 Sub Loop） vs `WithReusePort(true)` 多主对称（Linux 内核 `SO_REUSEPORT` 直接哈希分发）。
  - 工程权衡：`SO_REUSEPORT` 适合短连接/建连风暴，但长连接流量不均时容易负载倾斜，所以默认主从模式很有道理。
  - `EventHandler` 钩子（`OnOpen`、`OnTraffic`、`OnClose`）和长度头拆包流程，顺手指出原笔记代码片段只拆一个包就 `return` 的粘包隐患，强调必须 `for` 循环排空。
- **啊哈时刻**：`SO_REUSEPORT` 不是无脑打开的开关；`OnTraffic` 面对的是 TCP 字节流，不写循环就等着粘包掉坑。
- **搭档互动**：A 追问“既然内核分发能干掉单线程 `Accept` 瓶颈，那为什么 `gnet` 不直接默认开启 `WithReusePort`？”并在拆包处直接点出粘包问题。

### 第 4 章：三条实战铁律——回收开场钩子（~1,050 字）
- **内容**：顺着“收包 → 派活 → 回写”完整回收开场两个事故：
  1. `OnTraffic` 绝不阻塞（50ms MySQL 查询让同核几万连接全停摆）；
  2. 异步前必 `make + copy`（每个 EventLoop 复用同一块 64KB 公共读缓冲，回调返回立刻覆盖，解释串包真相）；
  3. 跨协程回写必用 `c.AsyncWrite`（连接对象无锁、由所属 EventLoop 独占，业务协程直接 `c.Write` 会并发写坏缓冲区）。
- **啊哈时刻**：三条铁律其实是一回事——守住“EventLoop 独占连接且永不阻塞”的边界。
- **搭档互动**：A 埋下两个追问（伏笔 1：64KB 公共缓冲怎么处理半包？伏笔 2：`AsyncWrite` 第二个参数什么时候不传 `nil`？）。

### 第 5 章：深挖 gnet 底层——64KB 内存账与 eventfd 跨协程唤醒（~1,300 字）
- **内容**：
  - **回收伏笔 1（十万空闲连接为什么不涨内存）**：标准库每连接 4KB `bufio.Reader` 占 400MB；`gnet` 平时零读缓冲，每 EventLoop 共用 64KB，只有收到半包处理不完时才溢出到连接私有的弹性 `RingBuffer`，凑齐消费完立刻缩容释放。
  - **深挖 `AsyncWrite` 唤醒链路**：塞进目标 EventLoop 的无锁队列（`asyncTaskQueue` / 优先级更高的 `urgentAsyncTaskQueue`）→ 往 `eventfd` 写 **8 字节的 64 位整数 1**（主动纠正原笔记“写 1 字节”的笔误，并提原子标志位合并唤醒）→ `epoll_wait` 醒来捞出任务写 Socket。
  - **补全写满退化与回收伏笔 2**：写 Socket 返回 `EAGAIN` 时，剩余字节进连接私有 `outboundBuffer` 并注册 `EPOLLOUT`，等可写事件刷出；`AsyncCallback` 用来在写完后归还池化的 `resp` buffer，但因为它在 EventLoop 协程里跑，同样绝不能阻塞。
- **啊哈时刻**：`gnet` 省内存不是靠黑魔法，是把“平时不该占的缓冲”全部延迟到真正出现半包的那一刻；跨协程回写看似一行 `AsyncWrite`，底下串起了无锁队列、`eventfd`、非阻塞 `EAGAIN` 和 `EPOLLOUT`。
- **搭档互动**：A 直接纠偏“等等，Linux 的 `eventfd` 写 1 个字节内核不是直接报 `EINVAL` 吗，得写 8 字节吧？”，并追问“如果每次 `AsyncWrite` 都写一次 `eventfd`，高并发下系统调用不就炸了吗？”

### 第 6 章：看懂 gopool——协程这么便宜，为什么还要池子？（~1,350 字）
- **内容**：
  - 三个真实工程痛点：并发硬闸门（20 万请求裸 `go` 打死下游+栈扩张爆内存，`cap = 10000` 排队稳住）、统一 `PanicHandler` 兜底（防止单个协程没 `recover` 进程秒挂）、`sync.Pool` 复用 `task` 和 `worker` 降 GC。
  - 源码流转：`gopool.CtxGo(ctx, fn)`（讲清 `ctx` 是透传给 `PanicHandler` 带链路信息的）→ 从 `taskPool` 借 `task` → `taskLock` 加锁挂到单向链表 `taskHead -> taskTail` → 判断排队数达到 `ScaleThreshold` 且活跃 worker 小于 `cap`（或 worker 为 0）就从 `workerPool` 借一个起协程 → 链表消费空了直接归还退出，零僵尸协程。
  - 为什么手写单向链表不用 `chan func()`：channel 容量必须写死，设小了突发流量直接卡死调用方 `EventLoop`，设大了平时白占内存。
  - **回收伏笔 3（无界链表的反面）**：无界链表不堵 `EventLoop`，但下游真挂了会导致任务和拷贝出来的 `payload` 无限堆积直接 OOM。生产必须配合 `TaskCount()` 监控限流/熔断，且用 `gopool.NewPool` 按业务拆池，别全挤在默认全局池里。
- **啊哈时刻**：`gopool` 真正的价值不是省创建协程的几微秒，而是做并发治理和防崩底线；但用无界链表换不阻塞，你必须自己补上背压。
- **搭档互动**：A 连续追问“Go runtime 自己不也会复用 `g` 结构体吗？”和“无界链表那下游 MySQL 挂五分钟，不直接把内存撑爆 OOM 了吗？”。

### 第 7 章：收尾——回到所有权边界，以及下次聊什么（~600 字）
- **内容**：
  - A 总结全集：一句话收束 `gnet`（单核无锁独占 + 按需缓冲）和 `gopool`（并发限流 + 兜底 + 隔离阻塞）的分工，以及三条红线和无界队列背压。
  - B 补一句克制的工程判断：别为了炫技在常规业务上硬套 `gnet`，等连接数和空闲内存真的成了瓶颈再请它出场。
  - 抛出下次可以接着聊的话题（来自原文“继续阅读”）：字节的 CloudWeGo Netpoll 是怎么做到既高性能、又不用写事件回调的，以及 Go 标准库自己的 `netpoll` 底层是怎么藏起事件循环的。
