# 选料与大纲：02-操作系统启动与初始化

原文：https://app.notion.com/p/423d45e5266781ef936cc9f8de7f0785

## 选料
- 一句话主题：Linux 开机是一场四棒接力（UEFI、GRUB、内核、systemd）；知道卡在哪一棒，就知道怎么排障，也就明白容器和 MicroVM 为什么启动快。
- 贯穿主线：四棒接力。每一段都说清“这一棒交给下一棒的是什么”；排障一节按“停在哪一棒”分诊；启动速度一节按“跳过了哪几棒”解释。
- 钩子：鸡生蛋问题。刚通电内存是空的，系统在硬盘上；读硬盘要驱动，驱动又在硬盘上。开场抛出，到第三棒 initramfs 揭晓。
- 伏笔：
  - 第二棒 GRUB 把“内核和一个临时小文件系统”一起读进内存，先不解释，第三棒回收。
  - 开场三个问题之一“云服务器重启卡住连不上 SSH”，第四棒表格里“系统能起来但 SSH 连不上”，排障一节用 fstab nofail 回收。
  - systemd 托管一节的 Restart 和 RestartSec，在“服务疯狂重启”的坑里回收。
  - 开场“虚拟机半分钟、容器零点几秒、AI 沙箱百毫秒”，最后一节回收。
- 留下和舍弃：
  - 四棒表格：口述每一棒的出问题表现。
  - 第一棒四步：保留（POST、ESP、Secure Boot、交棒）。
  - 内核三件事：保留，唤醒其他核心一句带过。
  - unit 文件：只讲关键几行（After、User、Restart、RestartSec、LimitNOFILE、TimeoutStopSec、WantedBy），不逐行念。
  - systemctl 和 journalctl 命令：保留 enable --now、status、journalctl -u -f，其余舍弃。
  - systemd-analyze 四条：保留 blame、critical-chain、journalctl -b -p err 的作用。
  - sysctl 三个参数：保留。
  - 救砖两条：保留。
  - 思维导图和状态图：舍弃，状态图里的 start-limit-hit 在坑二里讲。

## 大纲
1. 开场：鸡生蛋问题（不揭晓）；三个实用问题。
2. 四棒全景：一句话一棒，附带“出问题时你会看到什么”。
3. 第一棒 UEFI：固件芯片、固定地址；四步。搭档问 Secure Boot 防什么。
4. 第二棒 GRUB：为什么需要中间人；三件事；埋伏笔“还读了一个临时小文件系统”。
5. 第三棒内核：三件事；鸡生蛋揭晓：initramfs、switch_root；PID 1。
6. 第四棒 systemd：并发加按依赖编排；托管能力。
7. 实战：别再 nohup；unit 文件要点；三条命令。主讲偏好：journalctl 比到处找日志文件爽。
8. 排障：systemd-analyze 三件套；按停在哪一棒分诊；两个坑：fstab nofail（回收 SSH 问题）、疯狂重启（回收 RestartSec）。
9. 启动速度：VM 全流程、容器跳过前三棒、MicroVM 做减法。回收开场。
10. 进阶：sysctl 三参数；救砖两招。
11. 收尾：搭档总结，主讲补一句，引出下一集（内存管理与虚拟内存）。
