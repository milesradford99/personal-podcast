# 选料与大纲：02-操作系统启动与初始化

原文：https://app.notion.com/p/423d45e5266781ef936cc9f8de7f0785

## 选料

- **标题建议**：操作系统启动与初始化：从通电第一条指令到百毫秒 MicroVM
- **一句话简介**：拆解 Linux 从通电、UEFI、GRUB、内核与 initramfs 到 systemd 的四棒接力，讲透服务托管、开机排障与救砖，以及容器和 MicroVM 为什么能把启动压到百毫秒。
- **一句话主题**：操作系统启动是一场“逐棒自我解套”的四棒接力（UEFI → GRUB → Linux 内核与 initramfs → systemd）；摸清每一棒手里的能力边界和交接规则，线上写服务托管、查开机故障、调内核参数，乃至理解容器和 MicroVM 为什么启动这么快，都能串成同一套底层逻辑。
- **贯穿主线**：“每一棒怎么给下一棒搭梯子（解开‘鸡生蛋’），以及控制权与信任链如何交接”。前四棒逐层看每一棒缺什么、靠什么过渡；排障看卡在哪一棒；虚拟机/容器/MicroVM 再回头看“砍掉了哪几棒”。
- **钩子**：
  1. 刚通电时内存是空的，连内存条本身都还没初始化好，硬盘驱动也躺在硬盘里，CPU 执行的第一条指令到底从哪来、又怎么把操作系统从硬盘里读出来？（第一棒 UEFI 揭晓第一层，第三棒 initramfs 揭晓第二层）
  2. 同样是启动一个独立的 Linux 内核，传统虚拟机要二十到六十秒，给 AI Agent 当沙箱的 MicroVM 凭什么一百多毫秒就能起来？（第八章“做减法”完整回收）
- **伏笔**：
  1. 第二棒讲 GRUB 时，提到现代内核支持 EFI Stub 其实能跳过 GRUB，但服务器默认保留它，原因之一是开机菜单里能按 `e` 临时改启动参数 → 第九章“物理机/VNC 救砖”回收。
  2. 第四棒讲 PID 1 职责时，提到 PID 1 负责收割孤儿进程和接管信号 → 第八章“容器跳过前三棒”回收（容器里直接跑业务进程当 PID 1 为何常需要 `--init` / `tini`）。
  3. 第六章写 `myapi.service` 时，提到 `After=network-online.target` 和 `Wants=network-online.target` 会等网络真正就绪 → 第七章“排查开机慢”回收（这是 `systemd-analyze blame` 里最常见拖慢开机的原因之一）。
- **留下和舍弃**：
  - 四棒总览表、流程图、状态机图、末尾思维导图：不照图念，转成因果链条和故障现象映射口述。
  - `myapi.service` 完整配置：不逐行念 INI 语法，挑出最关键的六个工程配置点（`After`/`Wants`、`User`/`Group`、`Restart`/`RestartSec`、`LimitNOFILE`、`TimeoutStopSec`、`WantedBy`）讲清缘由和坑。
  - `systemctl`、`journalctl`、`systemd-analyze` 命令清单：保留核心命令和它们解决的问题，不念长串参数。
  - 延伸阅读：收尾自然带出“内存管理与虚拟内存”和“信号与优雅停机”。

## 核查、纠正与补充的技术细节

基于“质量优先与内容完善”原则，对原笔记中表述不够准确或偏浅的部分做了核查与补全：

1. **第 1 棒 UEFI**：
   - **补充**：CPU 通电跳到复位向量（Reset Vector，x86 上映射在主板 SPI Flash ROM 里的固定地址）；此时 DRAM 还没完成内存训练（Memory Training）根本不能用，早期固件跑在 CPU 缓存模拟的内存（Cache-as-RAM）里。
   - **纠正/精确化**：原笔记称 ESP 是“硬盘最前面的一块专门分区”，实际它在 GPT 分区表里通过特定 Partition Type GUID 标识（只是习惯上放在最前面）；且点明 ESP 必须是 **FAT32**，因为 UEFI 规范强制固件内置 FAT32 和基础磁盘驱动——这正是第一层“鸡生蛋”的解法。
   - **补充**：Secure Boot 在 Linux 上的信任链不是 UEFI 直接认发行版私钥，而是主板内置微软 UEFI CA → 验微软签名的 `shim` → `shim` 验 `grubx64.efi` → GRUB 验内核。
2. **第 2 棒 GRUB**：
   - **补充**：现代内核支持 EFI Stub（如配合 `systemd-boot` 可跳过 GRUB），解释服务器为何仍普遍保留 GRUB（原生认 ext4/xfs/LVM/RAID、多内核回滚菜单、按 `e` 临时改内核参数）。
   - **补充**：内核参数 `root=UUID=...` 优于写死 `/dev/nvme0n1p2`，避免增删磁盘后设备名漂移导致启动失败。
3. **第 3 棒内核与 `initramfs`**：
   - **补充**：解释通用发行版为何不把所有存储/加密驱动全静态编进内核（体积和灵活性权衡），构成第二层“鸡生蛋”。
   - **补充**：`switch_root` 与 `chroot` 的区别——`switch_root` 会清理 `initramfs` 占用的临时内存并把真根目录移到 `/`，再 `exec` 真正的 `/sbin/init` 保持 PID 1。
4. **第 4 棒 `systemd` 与服务托管**：
   - **补充**：Socket Activation（提前创建监听 socket，让有依赖关系的服务也能并发拉起，请求先缓存在内核队列里）。
   - **补充**：PID 1 的特殊地位——收割孤儿/僵尸进程、受内核信号保护、退出直接触发 Kernel Panic。
   - **补充**：`After=` 只管顺序不管拉起，`Wants=` 才管依赖拉起；`network.target` 与 `network-online.target` 的区别与取舍；`StartLimitIntervalSec=10s` 与 `StartLimitBurst=5` 的默认保护阈值；简提 `Type=simple` 与 `Type=notify` 的就绪判定差异。
5. **排障章节**：
   - **补充**：区分 `systemd-analyze blame`（按单服务耗时排，可能不在关键路径上）与 `critical-chain`（真正拉长总开机时间的关键链路）。
   - **补充**：`/etc/fstab` 非系统盘除加 `nofail` 外，建议同时配 `x-systemd.device-timeout=5s`，避免 systemd 默认死等 90 秒设备超时。
6. **启动速度对比（VM / 容器 / MicroVM）**：
   - **补充**：Firecracker 不只是砍掉 UEFI 和 GRUB，还用 Direct Kernel Boot 直接把裁剪内核塞进 Guest 内存，把 VirtIO 驱动静态编进内核以**省掉 `initramfs`**、去掉 PCI 总线改用 virtio-mmio、去掉 `systemd` 直接拉起极简 init/Agent，才把独立内核启动压到一百多毫秒。
7. **`sysctl` 与救砖章节**：
   - **纠正**：原笔记说 `net.core.somaxconn` “默认有时偏小”。核实 Linux 5.4 起默认值已从历史上的 `128` 提升到 `4096`（老内核 4.x/CentOS 7 才默认 128 极易打满）；且实际队列上限取 `min(应用 listen backlog, somaxconn)`（如 Nginx 默认 511，光调内核不调应用无效）。
   - **补充**：`net.ipv4.ip_local_port_range` 默认约 `32768 60999`（约 2.8 万端口），高并发短连接叠 `TIME_WAIT` 易耗尽；`vm.swappiness=0` 在现代内核里并非完全禁用 Swap，彻底禁用需 `swapoff`。
   - **补充**：用 `init=/bin/bash` 救砖时，根分区默认只读挂载（`ro`），必须先 `mount -o remount,rw /` 再改配置、改完 `sync`；对比 `systemd.unit=rescue.target` 会挂读写但需 root 密码。

## 大纲

### 1. 开场：两个“鸡生蛋”和百毫秒开机
- 对应原文：引言、一、开机四棒接力全景
- 核心内容：抛两个钩子——刚通电内存为空且没驱动怎么读硬盘；同样带独立内核，为什么传统虚拟机要半分钟、MicroVM 只要一百多毫秒。点出“四棒接力”全景和全集主线。
- 搭档互动：A 指出“驱动在硬盘里、读硬盘要驱动”这个死循环确实容易被应用开发忽略，顺手把传统 VM 和容器/MicroVM 的体感差距带出来。

### 2. 第一棒 UEFI：内存还没通，第一条指令在哪跑
- 对应原文：二、第 1 棒：通电与固件（BIOS / UEFI）
- 核心内容：SPI Flash 固件与 Reset Vector；Cache-as-RAM 与 DDR 内存训练（POST）；UEFI 内置基础块设备驱动 + FAT32 驱动去读 ESP 分区（GPT GUID 标识），解开第一层“鸡生蛋”；Secure Boot 与 Linux 的 `shim` 信任链。
- 啊哈时刻：原来 ESP 必须是 FAT32、而且主板不认 Linux 私钥得靠微软签名的 `shim` 过桥，都是标准和现实博弈的结果。
- 搭档互动：A 质疑“刚通电内存都没初始化，固件代码跑在哪”，再追问“主板出厂哪来的 Ubuntu 公钥”。

### 3. 第二棒 GRUB：为什么现代 Linux 还不扔掉它
- 对应原文：二、第 2 棒：引导程序（GRUB）
- 核心内容：UEFI 只认 FAT32 不认 ext4/xfs/LVM，GRUB 当中间人读 `grub.cfg`，把 `vmlinuz` 和 `initramfs` 读进内存，传递 `root=UUID=...` 启动参数后交权。补充 EFI Stub / `systemd-boot` 对比，说明服务器保留 GRUB 的三个工程理由（埋下“按 `e` 救砖”伏笔）。
- 啊哈时刻：GRUB 不是因为内核离不开它，而是运维需要多内核回滚和启动时临时改参数的逃生舱。
- 搭档互动：A 反问“既然 UEFI 都能直接执行 EFI 程序了，干嘛还多这一棒”，并吐槽写死 `/dev/nvme0n1p2` 加盘漂移的坑。

### 4. 第三棒 Linux 内核与 initramfs：第二次自我解套
- 对应原文：二、第 3 棒：Linux 内核启动
- 核心内容：内核自解压、开分页、建调度/内存/中断地基、唤醒其他多核 CPU。引出第二层“鸡生蛋”——通用内核把 NVMe/RAID/LUKS/LVM 驱动做成 `.ko` 放硬盘 `/lib/modules`。讲透 `initramfs` 临时内存根如何破局，以及 `switch_root`（区别于 `chroot`）如何清理临时内存、切到真根并 `exec` 出 PID 1。
- 啊哈时刻：整个开机过程里，“鸡生蛋”其实解了两次——第一次靠固件内置 FAT32 驱动，第二次靠 GRUB 提前把 `initramfs` 塞进内存。
- 搭档互动：A 追问“直接把驱动全编进内核不行吗”，以及“`switch_root` 跟 `chroot` 有什么区别”。

### 5. 第四棒 systemd：PID 1 的特权与并发启动
- 对应原文：二、第 4 棒：systemd 拉起你的整个世界
- 核心内容：对比 SysVinit 串行脚本，讲 `systemd` 的 DAG 依赖编排与 Socket Activation 并发技巧；讲清 PID 1 的不可替代职责（收割孤儿/僵尸进程、信号保护、退出即 Kernel Panic，埋下容器 PID 1 伏笔）。
- 啊哈时刻：Socket Activation 让有前后依赖的两个服务也能同时启动，靠内核 socket 缓冲区暂存请求。
- 搭档互动：A 质疑“有依赖的服务怎么还能并发”，听到 Socket Activation 后复述落点。

### 6. 生产托管：把 nohup 换成二十行 Unit 文件
- 对应原文：三、应用开发最实用的技能：用 systemd 托管你的服务
- 核心内容：为什么别用 `nohup ./my-app &`。拆解 `myapi.service` 核心配置：`After` 与 `Wants` 的区别、`network.target` 与 `network-online.target`（埋下开机慢伏笔）、非 root 用户、`Restart=on-failure` + `RestartSec=3`（结合 `StartLimitIntervalSec=10s`/`StartLimitBurst=5` 防重启风暴）、`LimitNOFILE=65535`、`TimeoutStopSec=30`、简提 `Type=simple` vs `Type=notify`。带出 `daemon-reload`、`enable --now`、`status`、`journalctl -u -f`。
- 啊哈时刻：只写 `After=` 不写 `Wants=` 根本不会拉起依赖；不配 `RestartSec` 一秒崩五次就直接触发 `start-limit-hit` 躺平。
- 搭档互动：A 站在写 Go 服务的视角追问 `Restart=always` 和 `on-failure` 怎么选、以及为什么 `systemctl start` 返回成功服务却还没监听端口。

### 7. 排障：从黑屏到紧急模式，怎么定位卡在哪一棒
- 对应原文：四、排查开机慢与启动故障
- 核心内容：用 `systemd-analyze`、`blame` 和 `critical-chain` 区分“耗时大户”和“关键路径”，回收 `network-online.target` 伏笔；按四棒现象排障（No Bootable Device → UEFI；`grub>` → GRUB；Kernel Panic → 内核/initramfs/UUID；emergency mode → systemd/fstab；能 ping 不通 SSH → `journalctl -b -p err` 查 sshd）。重点讲 `/etc/fstab` 忘加 `nofail` 和默认 90 秒设备超时（配 `x-systemd.device-timeout=5s`）。
- 啊哈时刻：`blame` 第一名未必拖慢了开机，得看 `critical-chain`；`fstab` 漏一个 `nofail`，卸块数据盘整台机器就失联。
- 搭档互动：A 分享对 `fstab` 坑的体感，确认两个命令的先后使用顺序。

### 8. 做减法：传统虚拟机、容器与百毫秒 MicroVM
- 对应原文：五、延伸视角：为什么虚拟机启动要 30 秒，容器只要 0.5 秒？
- 核心内容：回收开场第二个钩子。传统 VM 完整跑四棒（20~60 秒）；容器跳过前三棒共用宿主机内核（几百毫秒），顺手回收 PID 1 伏笔（容器里为何需要 `--init`/`tini`）；MicroVM（Firecracker）既要独立内核又要百毫秒启动，靠极限做减法——砍 UEFI、砍 GRUB（Direct Kernel Boot）、驱动静态编译砍 `initramfs`、砍 PCI 改 virtio-mmio、砍 `systemd` 直起极简 Agent，压到 100~150 毫秒。
- 啊哈时刻：MicroVM 把前面刚讲过的“通用性抽象层”一层层扒光，换来百毫秒级的强隔离沙箱。
- 搭档互动：A 把 MicroVM 的做法和第三棒“为什么通用发行版要 `initramfs`”对照起来，点破“因为环境已知且固定，所以不用通用”。

### 9. 进阶与收尾：sysctl 调优的坑，以及机器起不来怎么救砖
- 对应原文：六、进阶深挖：内核参数调优与“救砖”常识；小结与延伸阅读
- 核心内容：
  - `sysctl` 改 `/proc/sys/`，临时 `-w` 与永久 `/etc/sysctl.d/99-app.conf` + `sysctl --system`。讲透三个高频参数的真实细节：`net.core.somaxconn`（纠正 Linux 5.4 后默认已从 128 涨到 4096，且受应用层 `listen backlog` 制约）、`net.ipv4.ip_local_port_range`（默认约 2.8 万个，防 `TIME_WAIT` 耗尽）、`vm.swappiness`（现代内核设 0 并非完全禁 Swap）。
  - 救砖两条路：云主机卸坏盘挂正常机修复；物理机/VNC 回收第二棒伏笔——GRUB 按 `e` 加 `init=/bin/bash`（点明默认只读，需 `mount -o remount,rw /`）或 `systemd.unit=rescue.target`。
  - 收尾：A 总结整集（四棒接力、服务托管与排障、做减法的 MicroVM），B 补一句“所有慢和坑，其实都在你看不见的接力交接点里”，抛出下次可聊的话题（内存管理与虚拟内存，以及信号中断与优雅停机）。
