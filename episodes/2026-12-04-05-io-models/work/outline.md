# 选料与大纲：《02-高性能网络编程与IO模型》

## 一、选料

### 一句话主题
单机扛住十万甚至百万并发连接，核心就是围绕“等数据就绪”和“搬运数据”两步，不断消灭无效阻塞、无效遍历、无效拷贝和无效系统调用，再把应用层分帧、心跳保活与 Linux 内核闸门补齐。

### 贯穿主线
一次网络 I/O 永远分两步：**第一步等数据到达内核缓冲区，第二步把数据在内核态与用户态之间搬运**。整集从阻塞 I/O、epoll、Reactor 与 Go Netpoller，一路讲到零拷贝、io_uring 和百万连接参数调优，全部沿着“这两步里到底省掉了什么代价”展开。

### 开场钩子
工程圈流传很广的一个说法是：“对普通磁盘文件用 `epoll` 没用，因为内核永远告诉你文件已就绪，真去 `read` 还是会阻塞。”但实际上在 Linux 上，把普通磁盘文件的 fd 交给 `epoll_ctl` 添加监听，内核根本不会返回“已就绪”，而是直接报错 `EPERM` 拒绝注册。同样是扛高并发，为什么 `epoll` 能让 Nginx、Redis、Go 轻松撑住十万连接，却在磁盘文件上直接吃闭门羹，以至于 Linux 内核圈这几年要推 `io_uring`？
- **回收位置**：第六章讲 `io_uring` 为什么能统一网络与磁盘异步 I/O 时明确点破并回收。

### 伏笔设计
1. **同步 vs 异步的分界伏笔**：第一章明确 `epoll` 仍是同步 I/O，只负责通知“就绪”，不负责把数据搬进用户态。埋下“每秒百万请求时，大量 `read`/`write` 系统调用和内存拷贝怎么办”的问题 → 在第五章（零拷贝消灭无意义拷贝）和第六章（`io_uring` 共享环形队列消灭系统调用）回收。
2. **ET 模式与 `SO_REUSEPORT` 伏笔**：第二章讲透 `epoll` 的 ET 边缘触发（非阻塞 + 读到 `EAGAIN` + 读取预算防饥饿）和 `SO_REUSEPORT`（每个 Worker 各自独立监听和 `accept`） → 在第三章回收：一方面纠正“Nginx 是 Boss 线程 accept 派发”的常见混淆（对比 Netty 的主从多 Reactor），另一方面点出 Go Netpoller 底层正是基于 `EPOLLET` 边缘触发。

### 留下与舍弃
- **留下**：
  - 四种 I/O 模型在两个阶段（等数据、搬数据）的本质差异；
  - `select` / `poll` 到 `epoll` 的演进（红黑树 + 就绪链表）、LT vs ET 与饥饿预算、惊群效应与 `SO_REUSEPORT`；
  - Reactor 两种模式（单线程 vs 主从/多进程）与 Go Netpoller 的“同步写法、异步内核”；
  - Go 服务端优雅停机（`SIGTERM` + `srv.Shutdown` + 超时设置）；
  - TCP 字节流本质与三种分帧方式（重点讲长度前缀 + `io.ReadFull` + `net.Buffers` / `writev` + 最大帧上限）；
  - 僵尸连接问题：为什么 TCP Keepalive 不够用，必须做应用层心跳 + `SetReadDeadline`；
  - 零拷贝家族（`sendfile` + SG-DMA、`mmap + write`、`splice`）的数据路径与适用边界；
  - `io_uring` 的 SQ/CQ 双共享环形队列、全异步与批量提交、`SQPOLL` 模式与定位；
  - 单机百万长连接的 5 个核心 Linux 参数。
- **舍弃与压缩**：
  - **舍弃原文的比喻**：原文用“餐厅点餐”“快递柜通知”“水管倒水”“二道贩子”作类比。按播客风格规范（不加比喻和段子，默认听众写过代码），全部替换为直接的工程机制描述。
  - **压缩完整代码清单**：`http.Server` 优雅停机和 `writeFrame`/`readFrame` 两段完整 Go 代码不逐行念出，提炼核心 API 和关键工程细节（`ReadTimeout`/`IdleTimeout`/`ReadHeaderTimeout`、`srv.Shutdown`、`io.ReadFull`、`net.Buffers` 底层 `writev`、`maxFrameSize` 防 OOM）。
  - **舍弃 Mermaid 图表和思维导图的视觉罗列**：转化为按因果递进的口语逻辑流。

### 纠偏与补充的技术细节（质量优先）
1. **纠偏：`epoll_wait` 的时间复杂度**：原文写 `epoll_wait` 降到 $O(1)$。实际检查就绪链表非空是 $O(1)$，但拷贝 $k$ 个就绪事件回用户态是 $O(k)$（$k$ 为活跃连接数），相比 `select`/`poll` 的 $O(N)$（总连接数）在“连接多、活跃少”时有压倒性优势，若全部连接同时活跃则差距缩小。
2. **纠偏：`epoll` 对普通磁盘文件的行为**：原文写“对本地磁盘文件用 `epoll`，内核永远告诉你‘已就绪’”。实际那是 `select`/`poll` 的行为；在 Linux 上，普通文件没有实现 `f_op->poll`，调用 `epoll_ctl(EPOLL_CTL_ADD)` 会直接返回 `EPERM`。
3. **纠偏：Nginx 的 Reactor 架构归类**：原文第三章把 Nginx 和 Netty 都归为“Boss 线程只负责 `accept`，再派发给 Worker”。但实际上 Netty 是主从多 Reactor，而 Nginx 是**多进程单线程 Reactor**（Master 只管配置、信号和进程管理，不碰 `accept`；各 Worker 各自独立 `epoll` 和 `accept`，这正好与第二章讲的 `SO_REUSEPORT` 一致，消除了原文前后矛盾）。
4. **补充：Redis 6.0+ 多线程 I/O**：补充说明 Redis 6.0 以后网络包读写和协议解析可交给 `io-threads`，但命令执行仍严格单线程，所以无锁和慢命令阻塞的核心结论不变。
5. **补充：惊群效应演进与 `SO_REUSEPORT` 权衡**：补充 Linux 4.5 引入 `EPOLLEXCLUSIVE` 缓解共享监听 fd 的 `epoll_wait` 惊群，以及 `SO_REUSEPORT` 在 Worker 重启/退出时对队列中未 `accept` 连接的边界影响。
6. **补充：Go Netpoller 内部机制与 `Shutdown` 盲区**：补充 Netpoller 底层用 `EPOLLET`，由调度器 `findrunnable` 和 `sysmon` 触发 poll；补充 `http.Server` 的 `ReadHeaderTimeout` 防慢速攻击，以及 `Shutdown` 不处理被 `Hijack` 的长连接（如 WebSocket），需靠 `RegisterOnShutdown`。
7. **补充：零拷贝在 HTTPS/TLS 下的现实与 kTLS**：补充传统用户态 TLS 会打断 `sendfile`（以及 Go 中 wrapper 遮住 `ReadFrom` 接口导致 `io.Copy` 静默退化的坑），以及 Linux 4.13 引入的 **kTLS** 如何让内核接管对称加解密从而恢复 `sendfile`；补充 `mmap` 大文件截断可能触发 `SIGBUS`。
8. **补充：`io_uring` 的 `SQPOLL` 代价与安全现状**：说明 `SQPOLL` 虽然能做到 0 系统调用，但需要专门的内核轮询线程吃 CPU，适合极高吞吐场景；同时说明容器默认 seccomp 禁用 `io_uring` 的安全背景。
9. **补充：Linux 5.4+ `somaxconn` 默认值变化与 `ip_local_port_range` 常见误区**：说明 Linux 5.4 已将 `net.core.somaxconn` 和 `tcp_max_syn_backlog` 默认值从 128 提到了 4096；澄清 `ip_local_port_range` 限制的是主动对外建连（客户端/反向代理），而非服务端单端口只能接 65535 个连接（连接由四元组唯一标识）；补充 systemd 服务需配置 `LimitNOFILE`。

---

## 二、分章大纲

### 第一章：开场钩子与四种 I/O 模型的两步拆解
- **对应原文**：开篇问题 + 第一节《四种 I/O 模型到底差在哪》
- **核心内容**：
  - 直接抛钩子：`epoll` 监听普通磁盘文件到底是不是“永远返回就绪”？点出其实是直接报 `EPERM`，顺势引出单机高并发的核心问题。
  - 确立贯穿主线：任何一次网络读操作都包含两步——等数据到内核缓冲区、把数据从内核拷到用户态内存。
  - 逐一拆解阻塞 I/O（一连接一线程为何在十万连接下被线程栈内存和上下文切换打爆）、非阻塞 I/O（用户态循环轮询把 CPU 跑满）、I/O 多路复用（`epoll`）、真正异步 I/O（`io_uring`）。
  - 埋伏笔：`epoll` 依然属于同步 I/O，通知你之后还得自己调 `read` 把数据搬出来。
- **这一段的“啊哈”**：很多人把“非阻塞 + `epoll`”当成异步 I/O，其实只要“搬数据进用户态”这一步还是你的线程亲自调系统调用干的，它就仍是同步 I/O。
- **搭档切入点**：A 直接质疑“既然都在用 `epoll` 扛百万并发了，分清它到底是同步还是异步，除了面试还有什么工程意义？”引出后面系统调用开销和磁盘 I/O 的痛点。

### 第二章：从 `select`/`poll` 到 `epoll`，以及 ET 与惊群的实战坑
- **对应原文**：第二节《I/O 多路复用：从 select / poll 到 epoll》
- **核心内容**：
  - `select`（1024 上限）和 `poll`（去上限但本质未变）的双重瓶颈：每次全量拷贝 fd 集合到内核 + 内核与用户态双向 $O(N)$ 遍历。
  - `epoll` 的三板斧：`epoll_create`、`epoll_ctl`（红黑树登记，$O(\log N)$ 增删改）、`epoll_wait`（网卡收包触发回调塞进就绪链表，只拿回活跃连接）。纠偏复杂度：检查非空是 $O(1)$，拿回 $k$ 个活跃事件是 $O(k)$，连接多活跃少时优势巨大。
  - 实战细节一：LT（水平触发）vs ET（边缘触发）。讲清为什么 ET 必须配非阻塞 Socket 并循环读到 `EAGAIN`；重点讲 **ET 饥饿陷阱**与工业级网络库（Netty/Nginx）的单轮读取预算（如 64KB）。
  - 实战细节二：惊群效应。从早期 `accept` 惊群到多进程共享监听 fd 的 `epoll_wait` 惊群，对比 Linux 4.5 的 `EPOLLEXCLUSIVE` 与更彻底的 `SO_REUSEPORT`（独立 Socket + 内核哈希分发），并点出 `SO_REUSEPORT` 在平滑重启时未 `accept` 连接的边界权衡。
- **这一段的“啊哈”**：ET 模式不是“打开就更快”，没配读取预算反而会被单个恶意大流量连接把其他 9999 个连接饿死。
- **搭档切入点**：A 追问“既然 ET 容易漏读又有饥饿风险，是不是平时直接用 LT 就够了？”以及“用 `SO_REUSEPORT` 让内核做哈希分发，要是其中一个 Worker 突然挂了，它队列里排队的连接怎么办？”

### 第三章：Reactor 架构辨析、Go Netpoller 的底牌与优雅停机
- **对应原文**：第三节《Reactor 模型与 Go 的魔法》
- **核心内容**：
  - Reactor 两种典型形态：
    - 单线程 Reactor（Redis：无锁极快，但慢命令如 `KEYS *` 卡死全局；补充 Redis 6.0+ 多线程 I/O 仅拆读写解析，命令执行仍单线程）。
    - 多 Reactor 的架构纠偏：区分 **Netty 的主从多 Reactor**（Boss 线程组 `accept` 再派发给 Worker 线程组）和 **Nginx 的多进程单线程 Reactor**（回收第二章 `SO_REUSEPORT` 伏笔，Master 只管配置和信号，Worker 各自独立 `accept` 和跑 `epoll`）。
  - Go Netpoller 怎么让你“同步写代码、异步跑内核”：所有 `conn` 悄悄设非阻塞并注册进全局 `epoll`（macOS 为 `kqueue`），底层用 `EPOLLET`（回收第二章 ET 伏笔）；`conn.Read` 遇到 `EAGAIN` 时把 2KB 初始栈的 goroutine 挂起，OS 线程立刻切去跑别的 goroutine；调度器 `findrunnable` 和 `sysmon` 收割就绪事件并唤醒。
  - 生产底线：Go 服务端优雅停机。为什么不能 `kill -9`（大量 502 / connection reset）；监听 `SIGINT`/`SIGTERM` 后调 `srv.Shutdown(ctx)` 配合超时；顺带点出 `ReadTimeout`/`WriteTimeout`/`IdleTimeout`/`ReadHeaderTimeout` 的防御意义，以及 `Shutdown` 管不了被 `Hijack` 的 WebSocket 连接，要配 `RegisterOnShutdown`。
- **这一段的“啊哈”**：Nginx 并不是 Boss 派发连接的主从 Reactor；而 Go 的 Netpoller 表面上是“一连接一协程”，底层其实悄悄吃干了 `epoll` ET 模式和非阻塞 Socket 的红利。
- **搭档切入点**：A 吐槽“很多人把 Nginx 和 Netty 混为一谈”，又追问“Go 既然后台跑了 `epoll`，是不是有一个专门的线程一直在那儿死循环调 `epoll_wait`？”以及“优雅停机里，如果线上跑的是 WebSocket 长连接，`srv.Shutdown` 会一直卡到超时吗？”

### 第四章：应用层避坑——字节流分帧与连接假死检测
- **对应原文**：第四节《应用开发绕不开的两个网络编程常识》
- **核心内容**：
  - 打破“TCP 粘包/拆包”误称：TCP 根本没有包边界，它是连续字节流；分帧（Framing）是应用层协议的责任。
  - 三种分帧方案对比：固定长度、特殊分隔符（`\r\n`，如 HTTP/1.1 头部、Redis RESP）、长度前缀（4 字节大端头 + 正文，RPC/Protobuf/WebSocket 主流）。
  - Go 工业级分帧的三个实战细节：`io.ReadFull` 保证读满、`maxFrameSize`（如 4MB）防恶意超大长度头打爆内存、`net.Buffers` 底层走 `writev` 集中写避免把 header 和 payload 拼成新切片做额外内存拷贝。
  - 连接假死与僵尸连接：进程崩溃 OS 会发 `FIN`/`RST`，但拔网线、进电梯、NAT 路由器重启不会发任何包。为什么不能只靠 TCP Keepalive（Linux 默认空闲 2 小时才探测；只能证明内核活着，查不出业务进程死锁）。
  - 工程标配：应用层 Ping/Pong 心跳 + `SetReadDeadline`（如 30 秒一次，连续 2~3 次无响应果断 `Close` 释放 fd 和内存）。
- **这一段的“啊哈”**：TCP Keepalive 就算把间隔调短，也查不出业务进程死锁——因为内核协议栈照样能正常回 ACK。
- **搭档切入点**：A 追问“如果我把 Linux 的 TCP Keepalive 三个参数全调短到几十秒，是不是就不用自己写应用层心跳了？”引出内核存活 vs 业务存活的根本差异。

### 第五章：零拷贝家族——干掉用户态的无效搬运，以及 HTTPS 下的现实
- **对应原文**：第五节《零拷贝（Zero-Copy）：为什么 Nginx 和 Kafka 发文件这么快？》
- **核心内容**：
  - 回收第一章“两步模型”伏笔：朴素 `read(file)` + `write(socket)` 发 1GB 文件的路径——4 次拷贝（2 次 DMA + 2 次 CPU 拷贝）+ 4 次用户态/内核态上下文切换，用户态根本没改数据却白搬了两趟。
  - `sendfile` + 网卡 SG-DMA：数据从磁盘进 Page Cache 后，只传描述符给 Socket 缓冲区，由 SG-DMA 直接交给网卡发走，实现 0 次 CPU 拷贝、2 次上下文切换。典型场景：Nginx 静态文件、Kafka 日志、Go `io.Copy(tcpConn, osFile)`。
  - 零拷贝另外两兄弟的定位与坑：
    - `mmap + write`：文件映射到虚拟地址空间，少一次 CPU 拷贝（仍 4 次切换），适合需要随机读写或修改数据的场景（数据库索引、小文件），但超大文件易触发缺页中断、占虚拟地址空间，文件被截断还可能抛 `SIGBUS`。
    - `splice`：通过内核管道在两个 Socket 间直连转发，全程不进用户态，适合四层负载均衡与代理转发。
  - 工程现实补全：HTTPS 时代 TLS 在用户态加密会直接打断 `sendfile`（Go 里给 `tcpConn` 套一层 wrapper 遮住 `ReadFrom` 也会静默失效）；Linux 4.13 引入的 **kTLS** 把对称加解密下沉到内核甚至网卡，让零拷贝在 HTTPS 下重新生效。
- **这一段的“啊哈”**：在 Go 里写 `io.Copy(conn, file)` 看似走零拷贝，但只要你外面套了标准库的 TLS 或者自己包了一层带计数的 Writer 把 `ReadFrom` 接口弄丢了，零拷贝就悄悄退化成普通拷贝了。
- **搭档切入点**：A 尖锐发问“现在全网都是 HTTPS，静态文件都要走 TLS 加密，`sendfile` 既然不能在用户态改数据，那是不是在生产环境里早就废了？”引出 kTLS 和 Go wrapper 退化陷阱。

### 第六章：终极演进 `io_uring` 与单机百万连接的 5 个内核闸门
- **对应原文**：第六节《进阶深挖：io_uring 到底强在哪？百万并发连接要调哪些内核参数？》
- **核心内容**：
  - 彻底回收开场钩子和第一章伏笔：
    - `epoll` 的两大天花板：① 只管通知不管干活，高并发下 `read`/`write` 系统调用切换依然很重；② 普通磁盘文件没实现 `poll` 接口，`epoll_ctl` 直接报 `EPERM`（`select`/`poll` 则是永远返回就绪但读仍阻塞），逼得存储引擎只能靠线程池模拟异步文件 I/O。
  - `io_uring`（Linux 5.1 引入，6.x 成熟）的破局：用户态与内核态共享两个环形队列——提交队列 SQ 和完成队列 CQ。网络 Socket 与 NVMe 磁盘文件通吃，批量提交几十个任务只需 1 次系统调用；开启 `SQPOLL` 轮询模式甚至能做到 0 系统调用（但代价是一个内核轮询线程持续吃 CPU，只适合极高负载低延迟场景）。
  - 现实定位：普通业务不需要手写 `io_uring`，API 复杂且部分容器默认 seccomp 策略会因历史安全漏洞禁用它；它是给数据库、对象存储、消息队列、高性能网关和新一代网络库冲百万 IOPS 用的底座。
  - 单机百万长连接的 5 个 Linux 内核闸门与常见误区：
    1. `ulimit -n`（单进程 fd 上限，常默认 1024，调到 `1048576`；提醒 systemd 服务要配 `LimitNOFILE`）；
    2. `fs.file-max`（整机最大文件句柄数）；
    3. `net.core.somaxconn`（全连接队列上限，纠偏：老内核 128，Linux 5.4+ 默认已升到 4096，突发建连可调到 4096~32768，同时注意应用 `listen` 的 backlog 参数）；
    4. `net.ipv4.ip_local_port_range`（澄清误区：它限制的是客户端/反向代理主动对外建连的临时端口，扩大到 `10240 65000`，不是服务端单端口只能接 65535 个连接）；
    5. `net.ipv4.tcp_rmem` / `tcp_wmem`（百万长连接下压小初始缓冲如 4KB 省内存，大吞吐专线则调大最大值）。
- **这一段的“啊哈”**：服务端监听一个 80 端口可以接一百万个连接，真正卡 65535 端口的是你作为客户端或反向代理往同一个下游 IP 端口打连接的时候。
- **搭档切入点**：A 接住开场钩子“所以最开头那个 `EPERM` 在这儿才真正圆上了”，并在内核参数部分追问“总听人说端口最多 65535 个，那单机百万长连接到底是怎么突破 65535 的？”

### 第七章：收尾与延伸
- **对应原文**：小结与延伸阅读
- **核心内容**：
  - A 用几句话把整集从“等待与搬运”主线收拢一遍（epoll、Netpoller、分帧心跳、零拷贝、io_uring、内核闸门）。
  - B 补一句落地的心法（平时写业务用好标准库、守住边界和参数底线，遇到真正瓶颈再往内核深挖），并顺手抛出下次可以聊的话题（来自原文继续阅读）：传输层之上，现代 RPC 和 AI 流式输出（SSE / MCP）是怎么设计协议的，或者把 Go 的 GMP 调度器和 Netpoller 拆开合着看。
