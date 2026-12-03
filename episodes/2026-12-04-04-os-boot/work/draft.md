## 开场：两个“鸡生蛋”和百毫秒开机

B: 云控制台点一下开机，几十秒就能 SSH 连上去。可刚通电那一刻藏着个“鸡生蛋”死循环：内存是空的，操作系统在硬盘里，读硬盘需要驱动，驱动也在硬盘里。CPU 的第一条指令到底从哪来？

A: 还有个更直观的反差。同样起独立 Linux 内核，传统虚拟机要二三十秒甚至一分钟，给 AI Agent 当沙箱的 AWS Firecracker 这类 MicroVM，一百多毫秒就能起来。

B: 这两个问题在一条线上。Linux 从通电到服务监听端口是四棒接力：主板固件 UEFI、引导程序 GRUB、Linux 内核、PID 1 的 systemd。每一棒都用有限能力给下一棒搭梯子、解开死循环再交权。摸清这四棒，服务托管、排障和百毫秒 MicroVM 全通。

## 第一棒 UEFI：内存还没通，第一条指令在哪跑

B: 刚通电内存是空的，但主板焊着 SPI Flash 只读芯片，烧录了固件——过去是 BIOS，现在基本全是 UEFI。CPU 上电后，硬件电路强制它跳到固定地址，x86 叫复位向量 Reset Vector，芯片组把它映射到 Flash，第一条指令直接从主板闪存跑。

A: 指令从 Flash 读，代码跑起来得有栈和变量。刚通电，DDR 内存还没初始化吧？

B: 抓得很准。DDR 内存得先做内存训练 Memory Training，校准时序和电压才能用。所以早期固件把 CPU 片上缓存临时当内存，叫 Cache-as-RAM。在缓存里跑完 POST 自检、初始化内存控制器后，才把后续固件搬进主内存。

B: 接着解第一层“鸡生蛋”：UEFI 规范强制固件内置基础块设备驱动（AHCI、NVMe），以及 GPT 分区表和 FAT32 驱动。所以 /boot/efi 的 ESP 分区必须是 FAT32，靠 GPT 里的固定类型 GUID 标识，习惯放硬盘最前面。固件读出里面的 .efi 引导程序，如 grubx64.efi；开 Secure Boot 还会验签防木马。

A: 主板出厂通常只内置微软 UEFI CA，不可能烧所有 Linux 发行版公钥，Linux 开安全启动怎么过验签？

B: 靠极小的过渡程序 shim（通常是 shimx64.efi）。发行版先找微软给 shim 签名。开机时 UEFI 用微软公钥验 shim，通过后 shim 用内置发行版公钥验 grubx64.efi，GRUB 再验内核，把硬件信任链续到内核。

B: 第一棒落点很清楚：从 Flash 起步、借缓存唤醒内存，靠内置 FAT32 和 shim 信任链交棒给引导程序。

## 第二棒 GRUB：为什么现代 Linux 还不扔掉它

B: 第二棒通常是 GRUB。UEFI 只认 FAT32，不认 ext4、XFS、Btrfs，也不懂 LVM 和软 RAID。GRUB 自带主流文件系统驱动，读 /boot/grub/grub.cfg，把内核 vmlinuz 和临时内存文件系统 initramfs 读进内存，传启动参数后交权给内核。

A: UEFI 都能直接执行 .efi 了，内核不能伪装成 .efi 让 UEFI 直接拉起吗？

B: 还真能。现代内核支持 EFI Stub，开启后本身就是 UEFI 可执行文件，像 systemd-boot 就直接跳过 GRUB，代价只是内核和 initramfs 全得塞进几百兆的 FAT32 ESP 分区。

B: 服务器普遍留着 GRUB，有三个理由：直接认 ext4、XFS、LVM 和软 RAID；内核翻车能进菜单回滚；最救命的一点——菜单按 e 键临时改内核参数，一会儿“救砖”立刻兑现。

B: 顺带一提，原笔记写了 root=/dev/nvme0n1p2，线上别写死设备名。加减盘后盘序会漂移，现代配置都用 root=UUID= 唯一标识。

A: 明白，GRUB 不是历史包袱，干的是认复杂文件系统、多内核回滚和启动期逃生舱三件实事。

## 第三棒 Linux 内核与 initramfs：第二次自我解套

B: 内核接棒先自解压 vmlinuz，开虚拟内存分页，建好内存、调度、中断和文件系统地基。此时哪怕机器有一百二十八核，干活的也只有主引导核心那一个核；地基搭完，内核发核间中断唤醒其余兄弟核心。

B: 接着第二层“鸡生蛋”来了。内核要挂真正硬盘根 /，可硬盘可能是 NVMe、硬件 RAID，或套了 LVM、LUKS 全盘加密。这些驱动都是 .ko 模块，躺在硬盘 /lib/modules 里。要读盘得有驱动，拿驱动又得读盘。

A: 干嘛非做模块？把主流磁盘、RAID、文件系统驱动全静态编进内核不行吗？

B: 专用设备或 MicroVM 可以，通用发行版不行。一个 Ubuntu 内核要兼容几千种硬件，全编进去镜像和内存开销暴涨；且 LUKS 加密要交互输密码，拼软 RAID、连 iSCSI 也不适合硬塞内核态。

B: 所以 Linux 用了 initramfs。GRUB 加载内核时顺手把这个 cpio 压缩包读进内存，里面按本机硬件打了必需驱动、解密工具和极简 /init。内核先不碰物理盘，把 initramfs 解压到内存当临时根 /，跑 /init 加载驱动、解密磁盘，把真根挂到 /sysroot。

A: 挂完直接 chroot 切过去？

B: 不是 chroot，用 switch_root。chroot 只改路径视图，initramfs 占的内存还在耗着；switch_root 会递归删掉临时文件释放内存，把真根移到 /，再 exec 硬盘上的 /sbin/init，即 systemd。因是 exec，进程号不变，systemd 接过 PID 1，内核退居幕后。

B: “鸡生蛋”解了两次：第一次靠 UEFI 内置 FAT32 搬进 GRUB 和 initramfs，第二次靠 initramfs 临时根挂上真硬盘，再功成身退。

## 第四棒 systemd：PID 1 的特权与并发启动

B: 第四棒 systemd 是主流 Linux 默认 1 号进程。老派 SysVinit 串行跑 Shell 脚本，一个卡住全员干等。systemd 读 /etc/systemd/system 和 /usr/lib/systemd/system 的 Unit 文件，算依赖图：互不依赖的 journald、磁盘挂载、定时任务全部并发拉起，有依赖的再排队。

A: 很多组件依赖 journald 或 D-Bus，有依赖怎么还能并发？

B: 靠 Socket Activation，套接字激活。A 依赖 B 时，systemd 提前替 B 建好监听 socket，把 A 和 B 同时拉起。A 先发请求，内核 socket 缓冲区兜住；B 初始化完，systemd 把这个文件描述符移交给 B 接着处理，连有依赖的服务都能并发。

B: 除了快，更要记住 PID 1 的两项特殊职责。一是收割孤儿进程：父进程先退，子进程过继给 PID 1，结束变僵尸，必须靠 PID 1 调 wait 回收，否则耗光进程表。二是信号保护与生死绑定：未注册处理的信号对 PID 1 默认不生效；PID 1 一旦退出，内核直接 Kernel Panic。宿主机上感受不到，因为 systemd 全兜底了——这个细节先留着，聊容器时马上冒出来。

## 生产托管：把 nohup 换成二十行 Unit 文件

B: 裸机或云主机跑 Go、Python 服务，别再敲 nohup ./my-app &。重启没了，崩了没人拉，日志没人管。写不到二十行的 /etc/systemd/system/myapi.service，直接拥有生产级托管。挑最易踩坑的配置讲透。

B: 依赖写 After=network-online.target 加 Wants=network-online.target。两个误区：After 只管顺序不管拉起，Wants 才管拉起；不用 network.target，它只代表网络服务起来，网卡可能还没拿 IP，network-online.target 才等网络真就绪，不过也有副作用，待会儿排障会碰到。

B: 身份用普通用户 User=appuser。重启推荐 Restart=on-failure 配 RestartSec=3：异常退出或被杀等三秒重启，正常退出或手动 stop 不折腾。

A: 忘了配 RestartSec 会怎样？

B: 配置写错导致秒崩时，会瞬间疯狂重启打满 CPU，并撞上默认保护——StartLimitIntervalSec 十秒内最多重启五次，StartLimitBurst 为 5。一超限报 start-limit-hit 躺平，改好配置也得人工拉起。

A: 我还碰过 systemctl start 瞬间返回成功，马上 curl 端口却 connection refused。

B: 默认 Type=simple，fork 和 exec 成功就算启动完，不管端口监没监听。上游强依赖真就绪得改 Type=notify，监听完端口通过 sd_notify 发 READY=1。

B: 另两个必配项：LimitNOFILE=65535 防句柄耗尽；TimeoutStopSec=30，停服务先发 SIGTERM 等三十秒优雅停机，超时再 SIGKILL 强杀。末尾加 WantedBy=multi-user.target 开自启。写完四条命令：daemon-reload 重载，enable --now myapi 自启并拉起，status 看状态，journalctl -u myapi -f 实时追日志。

A: 二十行 Unit 文件，把权限隔离、崩溃自愈、句柄上限、优雅停机和日志聚合全外包给了 PID 1。

## 排障：从黑屏到紧急模式，怎么定位卡在哪一棒

B: 重启慢或失联不用盲猜。查开机慢先敲 systemd-analyze 看总耗时和分段耗时，再用 blame 按单服务耗时排序。

A: 我用 blame 踩过坑，干掉排第一、耗十几秒的服务，总开机时间一秒没少。

B: 并发启动下，blame 第一名可能在支线上。决定总开机时间的得看 systemd-analyze critical-chain，标出串行卡住链路的关键路径。回收伏笔：critical-chain 里最常卡几十秒的，正是 network-online.target 背后的 wait-online，备用网卡没插线或拿不到 DHCP 就死等超时。

B: 重启直接失联，开 VNC 按四棒对号入座：黑屏或 No Bootable Device 卡 UEFI，查启动盘和 ESP；停在 grub> 或 grub rescue> 卡 GRUB，查 grub.cfg 和内核；Kernel Panic 卡内核，多半 initramfs 坏了或根分区 UUID 错了；进 emergency mode 或能 ping 通连不上 SSH 卡 systemd，敲 journalctl -b -p err 看本次开机报错。

A: 进 emergency mode 最冤枉的，多半是 /etc/fstab 写错了。

B: 太高频了。挂新云盘写进 /etc/fstab，删盘后忘了改，重启时 systemd 死等这块盘，直接扔进紧急模式，sshd 起不来。避坑就一条：非系统盘进 fstab 必加 nofail，找不到就跳过；顺手配 x-systemd.device-timeout=5s，不然 systemd 默认仍等九十秒。

B: 排障心法很清晰：开机慢看 critical-chain，失联按屏幕对四棒，非系统盘进 fstab 带 nofail 和短超时。

## 做减法：传统虚拟机、容器与百毫秒 MicroVM

B: 回收开场第二个钩子：传统虚拟机要二十到六十秒，Docker 容器零点几秒，Firecracker 这类 MicroVM 带独立内核却只要一百到一百五十毫秒，差距全在四棒接力里。

B: 传统虚拟机把四棒全跑了一遍：模拟主板、PCI 总线和 UEFI，跑 GRUB，起带海量驱动和 initramfs 的大内核，再让 systemd 拉几十个服务。Docker 容器跳过前三棒，共用宿主机内核，本质是新建一个被 Namespace 隔离、Cgroup 限资源的进程，几百毫秒就起来。

A: 回收 PID 1 伏笔：容器跳过了 systemd，业务进程直接当 PID 1，孤儿和信号谁管？

B: 这正是容器经典坑。业务代码通常没写 wait 收孤儿，也没处理特殊信号，衍生子进程会攒满僵尸；docker stop 发 SIGTERM 时，内核保护 PID 1，没注册处理的进程直接无视，干等十秒被强杀。所以生产常加 --init 或套一层极简 tini 当 PID 1，专管转信号、收僵尸。

A: 容器共用内核隔离偏弱，跑 AI Agent 执行不可信代码还得要独立内核。MicroVM 凭什么一百多毫秒起来？

B: 极限做减法。以 AWS Firecracker 为例：砍掉 UEFI 和 GRUB，宿主机用 Direct Kernel Boot 直接把裁剪内核塞进虚拟机内存，让虚拟 CPU 跳到内核入口开跑。

B: 连 initramfs 也干掉——MicroVM 硬件固定，砍掉 PCI 总线改用极简 virtio-mmio 暴露网卡、块设备和 vsock，把 VirtIO 驱动静态编进内核，省掉模块和 switch_root。再砍掉 systemd，内核起来直接拉极简 init 或沙箱 Agent。

A: 全闭环了。传统虚拟机的慢是为通用兼容性买单；MicroVM 把未知变已知，扒光通用抽象层，只留独立内核隔离，换来百毫秒启动。

## 进阶与收尾：sysctl 调优的坑，以及机器起不来怎么救砖

B: 系统起来后还有两件事：调内核参数和救砖。内核把上千个开关暴露在 /proc/sys，sysctl 就在读写它们。临时用 sysctl -w，永久写进 /etc/sysctl.d/99-app.conf 再跑 sysctl --system。

B: 三个高频参数各有门道。net.core.somaxconn 管 TCP 三次握手完成、等 accept 取走的全连接队列上限。纠正个过时印象：Linux 4.x 和 CentOS 7 默认确实是 128，极易打满；Linux 5.4 起默认已涨到 4096。且实际生效值取应用 listen backlog 和 somaxconn 较小值——Go 自动读 somaxconn，Nginx 默认 backlog 是 511，光调内核不改 Nginx 照样卡在 511。

B: net.ipv4.ip_local_port_range 管外连临时端口范围，默认约 32768 到 60999，高频短连接叠 TIME_WAIT 易耗尽，常放宽到 10240 到 65535。vm.swappiness 默认 60，高并发和数据库常压到 1；现代内核设 0 不等于彻底禁 Swap，快 OOM 仍会换出，彻底关得用 swapoff。

B: 再说救砖。改坏 fstab、sshd 或防火墙连不上 SSH，两条路。云主机最稳：关机、卸坏盘、当数据盘挂到正常临时机，mount 出来改回配置再挂回开机，五分钟复活。

B: 物理机或 VNC 时，第二棒伏笔兑现：GRUB 菜单按 e，在 linux 行末尾加 init=/bin/bash 或 systemd.unit=rescue.target。init=/bin/bash 绕过 systemd 直接给 root 命令行，但此时根分区默认只读，得先 mount -o remount,rw / 改成可写，改完 sync 再重启。rescue.target 自动挂读写，但要输 root 密码。

A: 我来收尾。Linux 启动是四棒接力：UEFI 靠复位向量、Cache-as-RAM、内置 FAT32 和 shim 信任链解第一层“鸡生蛋”；GRUB 认复杂文件系统、管回滚并留改参逃生舱；内核靠 initramfs 解第二层“鸡生蛋”，switch_root 切真根拉 PID 1；systemd 靠依赖图和 Socket Activation 并发起用户态、托管服务并收割僵尸。摸清四棒，Unit 配置、排障、sysctl 调优，以及 VM、容器和 MicroVM 各自砍掉哪几棒，全串成一张图。

B: 所有黑盒般的开机慢、失联和启动加速，拆到底层都在交接边界里。

B: 内核搭好地基、拉起进程后，还有两个自然问题：物理内存就那么大，内核怎么让成百上千个进程都觉得独享大片内存？还有 systemd 停服务发 SIGTERM 等三十秒，进程底层怎么接信号、优雅停机不丢请求？下次聊虚拟内存和异常中断系统调用，接着拆。
