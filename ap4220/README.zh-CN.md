# 阿里云 AP4220

[English](README.md) · 简体中文 · [手动刷机](FLASHING.zh-CN.md) · [Manual flashing](FLASHING.md)

阿里云 AP4220 是基于 Qualcomm IPQ4018 的双频 Wi-Fi 接入点，配备 **4 MiB SPI NOR** 与 **128 MiB SPI NAND** Flash。设备已移植到 **ImmortalWrt 25.12.2（Linux 6.12.103）**，采用双 rootfs 布局：两个 48 MiB 的 SPI NAND 槽（`rootfs1`/`rootfs2`），每个槽包含带 `kernel`、`rootfs`、`rootfs_data` 卷的 UBI 镜像。原厂 U-Boot 保持不变，通过环境变量 `active` 选择启动槽。

LAN 口、2.4 GHz/5 GHz Wi-Fi AP、LED、复位键、USB xHCI 控制器和 UART 控制台均可用；WAN 口已配置为 DHCP，但测试时没有物理对端连线，因此未做外网链路验证。测试机上的原厂固件已被覆盖，完整原始 Flash 备份保存在本地私有位置。

> 每台设备的私有数据——原厂 Flash 完整备份、Wi-Fi 校准、MAC 地址、序列号和凭据——只保存在本地私有位置，不进入本仓库，也不包含在固件镜像中。

## 硬件

| 规格 | 描述 |
| --- | --- |
| 型号 | 阿里云 AP4220 |
| SoC | Qualcomm IPQ4018 / 4× ARMv7（Linux 报告 `ARMv7 Processor rev 5 (v7l)`） |
| 内存 | 256 MiB（Linux `MemTotal` 246,124 KiB） |
| SPI NOR | 4 MiB Winbond W25Q32 |
| SPI NAND | 128 MiB Winbond W25N01GV / 2 KiB page / 128 KiB erase block |
| 2.4 GHz Wi-Fi | IPQ4018 内置 QCA4019（ath10k-ct），2×2 |
| 5 GHz Wi-Fi | IPQ4018 内置 QCA4019（ath10k-ct），2×2 |
| 以太网 | QCA8072 交换机：1× WAN（`swport4`，PoE）+ 1× LAN（`swport5`） |
| USB | 1× USB 2.0 口；DWC3/xHCI 控制器（HS/SS PHY），5 V `reg_usb` 由 GPIO1 控制 |
| 串口 | UART0（GPIO60/61），115200 8N1，3.3 V TTL |
| LED | 3 颗绿色：电源、2.4 GHz WLAN、5 GHz WLAN |
| 复位键 | GPIO63，低电平有效，`KEY_RESTART` |

## 接口

| 接口 | 描述 |
| --- | --- |
| 供电 | WAN 口 PoE（移植记录如此登记；具体功耗/规格未记录） |
| 以太网 | 1× WAN（`wan`，DHCP 客户端，`swport4`）+ 1× LAN（`lan`，静态 `br-lan 192.168.1.1/24`，`swport5`） |
| Wi-Fi | 2.4 GHz + 5 GHz，均桥接到 `br-lan`；默认开放 SSID `ImmortalWrt` |
| USB | 1× USB 2.0 |
| 串口 | UART0 `ttyMSM0`，115200 8N1 |
| LED / 按键 | 3 颗绿色 LED；1 个复位键 |

## LED 与按键

| LED | Linux 名称 | GPIO | 有效电平 | OpenWrt 默认行为 |
| --- | --- | ---: | --- | --- |
| 电源 | `green:power` | GPIO5 | 低 | `default-state = "on"`，常亮 |
| 2.4 GHz WLAN | `green:wlan-2ghz` | GPIO3 | 高 | `phy0tpt` trigger |
| 5 GHz WLAN | `green:wlan-5ghz` | GPIO2 | 低 | `phy1tpt` trigger |

| 按键 | GPIO | 有效电平 | Linux key | OpenWrt 行为 |
| --- | ---: | --- | --- | --- |
| Reset | GPIO63 | 低 | `KEY_RESTART` | `gpio-keys` 驱动已绑定设备树 `keys` 节点；`/etc/rc.button/reset` 存在 |

LED 亮度与 trigger 已通过 sysfs 验证（`green:power` 点亮；WLAN LED 使用 `phy0tpt`/`phy1tpt`）；未单独记录肉眼面板检查与物理长按复位测试。

## 调试串口

- **端口**：UART0（`serial0` / `ttyMSM0`），引脚 GPIO60/61，115200 8N1，3.3 V TTL，无流控。
- **控制台**：设备树 `stdout-path = "serial0:115200n8"`；U-Boot 和 Linux 串口控制台均可用。
- **接口位置/引脚**：移植记录未登记；连接 3.3 V USB 转串口前请先用万用表确认 GND/TX/RX。
- **U-Boot 提示符**：`(IPQ40xx) #`。发送回车即可交互；在 stock `Loading...` 倒计时期间连续发送至少 **3 个 `@`** 可中断自动启动（原厂 U-Boot 2012.07 的按键检测）。

## 启动与镜像格式

- **Bootloader**：不替换。原厂 U-Boot 2012.07 位于 NOR `APPSBL`（`mtd6`，只读）。U-Boot 环境保存在 `APPSBLENV`（`mtd5`，64 KiB）；`fw_env.config` 为 `/dev/mtd5 0x0 0x10000 0x10000`。切勿擦写 NOR bootloader 分区。
- **槽选择**：`active`（`1` 或 `2`）选择 `rootfs1` 或 `rootfs2`。原厂环境包含 `bootcmd=run setup && run bootlinux`；`setup1`/`setup2` 设置 `bootargs=ubi.mtd=rootfs${partname} ${args_common}`，`args_common=root=mtd:ubi_rootfs rootfstype=squashfs`。
- **必要的 `boot5`**：`boot5=bootm 0x84000000`。在 `ubi read 84000000 kernel` 把 FIT 镜像读入内存后，`bootm` 会启动其默认配置 **`config@ap.dk01.1-c2`**。原厂 `cfgsel`（machid `0x9000010`）只接受 `config@5` 或 `config@ap.dk01.1-c2`；直接 `bootm` 不依赖 `cfgsel`。
- **U-Boot 网络**：观察到的原厂默认值为 `ipaddr=192.168.1.12`、`serverip=192.168.1.123`；TFTP 时可在内存中用 `setenv` 修改。
- **FIT 镜像**：`initramfs-uImage.itb` 是 ARM FIT 镜像（内核 + DTB，默认配置 `config@ap.dk01.1-c2`）。通过 TFTP 加载到 `0x84000000` 后执行 `bootm 0x84000000`。
- **UBI 槽镜像**：`squashfs-factory.ubi` 用 `ubiformat /dev/mtd13 -f ... -y` 写入一个 NAND 槽（`rootfs1`），或写入 `/dev/mtd14`（`rootfs2`）。内含 UBI 卷 `kernel`（FIT，5,206,016 B）、`rootfs`（7,745,536 B）和 `rootfs_data`（32,759,808 B）。
- **sysupgrade 镜像**：`squashfs-sysupgrade.bin` 是标准 OpenWrt sysupgrade tar。`platform.sh` 通过 `fw_setenv` 切换 `active`，并用 `nand_do_upgrade` 写入另一个槽（`CI_UBIPART=rootfs2`/`rootfs1`）。

### 原厂 Flash 布局

SPI NOR（4 MiB，`mtd0`–`mtd12`）：

| MTD | 名称 | 偏移 | 大小 | 说明 |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `SBL1` | `0x00000000` | 256 KiB | 只读 |
| mtd1 | `MIBIB` | `0x00040000` | 128 KiB | 只读 |
| mtd2 | `QSEE` | `0x00060000` | 384 KiB | 只读 |
| mtd3 | `CDT` | `0x000c0000` | 64 KiB | 只读 |
| mtd4 | `DDRPARAMS` | `0x000d0000` | 64 KiB | 只读 |
| mtd5 | `APPSBLENV` | `0x000e0000` | 64 KiB | U-Boot 环境（`fw_printenv`/`fw_setenv`） |
| mtd6 | `APPSBL` | `0x000f0000` | 512 KiB | 原厂 U-Boot 2012.07，只读 |
| mtd7 | `ART` | `0x00170000` | 64 KiB | Wi-Fi 预校准（`0x1000` 2.4 GHz、`0x5000` 5 GHz），只读 |
| mtd8 | `product_info` | `0x00180000` | 64 KiB | 出厂 MAC 键 `product.mac`，只读 |
| mtd9 | `mtdoops` | `0x00190000` | 128 KiB | 可写 |
| mtd10 | `priv_data1` | `0x001b0000` | 64 KiB | 只读 |
| mtd11 | `priv_data2` | `0x001c0000` | 64 KiB | 只读 |
| mtd12 | `priv_data3` | `0x001d0000` | 192 KiB（`0x30000`） | 只读；旧 OpenWrt 补丁写成 `0x200000`，会覆盖未分区的全 FF 尾部 |

4 MiB NOR 的剩余 2 MiB（`0x00200000`–`0x003fffff`）未分区。

SPI NAND（128 MiB，`mtd13`–`mtd15`）：

| MTD | 名称 | NAND 偏移 | 大小 | 说明 |
| ---: | --- | ---: | ---: | --- |
| mtd13 | `rootfs1` | `0x00000000` | 48 MiB | UBI 槽 A（`kernel` + `rootfs` + `rootfs_data`） |
| mtd14 | `rootfs2` | `0x03000000` | 48 MiB | UBI 槽 B |
| mtd15 | `usrdata` | `0x06000000` | 32 MiB | 当前镜像未使用 |

### Wi-Fi 校准与 MAC 地址

- `ART` 在 `0x1000` 保存 2.4 GHz 预校准数据，在 `0x5000` 保存 5 GHz 预校准数据，各 `0x2f20` 字节（12,064 B）。固件 hotplug 辅助脚本把它们提取到 `/lib/firmware/ath10k/pre-cal-ahb-a000000.wifi.bin` 和 `pre-cal-ahb-a800000.wifi.bin`。
- 板级数据文件由软件包 `ipq-wifi-alibaba_ap4220` 提供（24,316 B，variant `Alibaba-AP4220`，board ID 20/21），对应 DTS 的 `qcom,ath10k-calibration-variant = "Alibaba-AP4220"`。
- 基础 MAC 从制表符分隔的 `product_info` 分区中读取 `product.mac` 键。WAN 使用 product MAC，LAN 为 product+1，2.4 GHz 为 product+2，5 GHz 为 product+3。实际设备 MAC 不公开。

## OpenWrt / ImmortalWrt 支持

已验证平台为 **ImmortalWrt 25.12.2（`r38135-0c4cd0f9920a`），Linux 6.12.103**，target `ipq40xx/generic`，设备配置 `aliyun_ap4220`，DTS `qcom-ipq4018-ap4220.dts`，`compatible = "aliyun,ap4220", "qcom,ipq4019"`。

| 仓库 / 分支 | 内核 | 状态 |
| --- | --- | --- |
| [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) 分支 [`ap4220/immortalwrt-25.12`](https://github.com/alkaid-ops/immortalwrt/tree/ap4220/immortalwrt-25.12) | 6.12.103 | 已在本机（当前运行）构建并验证 |

`ap4220/immortalwrt-25.12` 上的移植提交历史（基于 ImmortalWrt `v25.12.2`，提交 `4fc16f2`）：

| 提交 | 目的 |
| --- | --- |
| `a85d7a7` | 添加阿里云 AP4220 DTS、镜像配置、板级网络/MAC、ath10k 校准、uboot-envtools 与双 rootfs sysupgrade 支持 |
| `8b40a7b` | 使用原厂 U-Boot FIT 配置名 `config@ap.dk01.1-c2`，使镜像通过原厂 `cfgsel` |
| `38713da` | 为 Linux 6.12 的 SPI NAND 探测启用 `&blsp_dma` |

### 源码修改（7 个文件）

移植自 Willem Lee 的 OpenWrt AP4220 提交（`1980490718/openwrt` main `901be81149fd7c97fb5c7fdabe6e05e470fada00`，OpenWrt PR #18211，已关闭/未合并），并适配到本 ImmortalWrt 树：

1. `target/linux/ipq40xx/files-6.12/arch/arm/boot/dts/qcom/qcom-ipq4018-ap4220.dts`
   - 现代 6.12 节点写法（`nand@1`、`GPIO_ACTIVE_LOW` SPI CS、`serial0` alias）。
   - 启用 `&blsp_dma { status = "okay"; }`，让 SPI NAND W25N01GV 可靠探测；不启用时内核只能看到 NOR，`rootfs1`/`rootfs2` 不会出现。
   - NOR 分区与原厂 DT 一致，包含 `ART`、`product_info`、`mtdoops`、`priv_data1..3`；`priv_data3` 修正为 `0x30000`。
   - NAND：`rootfs1` 48M @0、`rootfs2` 48M @`0x3000000`、`usrdata` 32M @`0x6000000`。
   - Wi-Fi 校准 variant 为 `Alibaba-AP4220`。
2. `target/linux/ipq40xx/image/generic.mk`
   - `Device/aliyun_ap4220`，使用 `FitImage` + `UbiFit`，`SOC := qcom-ipq4018`，`DEVICE_DTS_CONFIG := config@ap.dk01.1-c2`，`DEVICE_PACKAGES := ipq-wifi-alibaba_ap4220`。
3. `package/firmware/ipq-wifi/Makefile`
   - 添加 `alibaba_ap4220`（不是 `aliyun_ap4220`：固定的 `firmware_qca-wireless` 源码中只有 `board-alibaba_ap4220.qca4019`）。
4. `target/linux/ipq40xx/base-files/etc/board.d/02_network`
   - `aliyun,ap4220`：由 `swport5`/`swport4` 得出 `lan`/`wan`；MAC 从 `product_info` 的 `product.mac` 键解析（WAN = product MAC，LAN = +1，label = WAN）。
5. `target/linux/ipq40xx/base-files/etc/hotplug.d/firmware/11-ath10k-caldata`
   - 从 `ART` `0x1000`/`0x5000` 提取 2.4 GHz/5 GHz 预校准；用 product MAC +2/+3 修补 MAC。
6. `target/linux/ipq40xx/base-files/lib/upgrade/platform.sh`
   - 与 `alfa-network,ap120c-ac` 共用双 rootfs sysupgrade 路径：`fw_setenv active 2`/`1`，`CI_UBIPART=rootfs2`/`rootfs1`。
7. `package/boot/uboot-tools/uboot-envtools/files/ipq40xx`
   - AP4220 使用 `/dev/mtd5`（`APPSBLENV`），偏移 `0x0`，大小 `0x10000`。

### 外设状态

- ✅ 可用
- 🟡 部分验证
- ⬜ 未实现/禁用

| 外设 | 状态 | 说明 |
| --- | --- | --- |
| CPU / 256 MiB 内存 | ✅ | Linux 6.12.103 下 4 个 ARMv7 CPU 正常；`MemTotal` 246,124 KiB |
| SPI NOR（13 个分区） | ✅ | 原厂 NOR 分区均通过 MTD 可见 |
| SPI NAND / UBI / UBIFS | ✅ | 启用 `&blsp_dma` 后 W25N01GV 正常探测；`rootfs1`/`rootfs2` 双 UBI；`/overlay` UBIFS 正常挂载可写 |
| 以太网 LAN | ✅ | `lan` -> `br-lan 192.168.1.1/24`；主机 ping/SSH/HTTP/LuCI 验证通过 |
| 以太网 WAN | 🟡 | `wan` 已配置 DHCP 并使用 product MAC；测试时未插 WAN 网线/无对端（`NO-CARRIER`），未做上联/DHCP 验证 |
| 2.4 GHz Wi-Fi | ✅ | `phy0-ap0` AP 已启动，信道 1，VHT20，开放 SSID `ImmortalWrt`；BDF board-id 20；预校准已提取并修补 MAC；未测客户端关联/吞吐 |
| 5 GHz Wi-Fi | ✅ | `phy1-ap0` AP 已启动，信道 36 / 80 MHz，开放 SSID `ImmortalWrt`；BDF board-id 21；预校准已提取并修补 MAC；未测客户端关联/吞吐 |
| LED | ✅ | `green:power` 点亮；`green:wlan-2ghz` trigger `phy0tpt`；`green:wlan-5ghz` trigger `phy1tpt`（sysfs 验证） |
| 复位键 | ✅ | `gpio-keys` 平台驱动已绑定设备树 `keys` 节点；`/etc/rc.button/reset` 存在（未单独记录物理长按） |
| USB xHCI | ✅ | DWC3/xHCI 两个 root hub 已探测（控制器支持 USB 3.0 SuperSpeed）；`reg_usb` 5 V 已使能；未接外部 USB 设备 |
| UART 控制台 | ✅ | U-Boot 与 Linux root 串口控制台 115200 8N1 可用 |
| sysupgrade | ✅ | `sysupgrade -n` 完成 `rootfs1 -> rootfs2 -> rootfs1` 切换；每次启动的 `fw_printenv active` 与 `/proc/cmdline` 一致 |

## 固件产物

发布页：[ap4220-20270103](https://github.com/alkaid-ops/immortalwrt/releases/tag/ap4220-20270103)，由分支 `ap4220/immortalwrt-25.12` 提交 `38713da1567bdfa7f8817014d1582d0680fc0927` 构建。

| 文件 | 用途 | 大小 | SHA-256 |
| --- | --- | ---: | --- |
| `immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb` | TFTP 安装/恢复用 RAM 启动 initramfs FIT 镜像 | 15,106,448 B | `8b82cfbeee8922807b3095754ee53ed6d5bf34837269298d44f090a4eaaf01a2` |
| `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi` | 用 `ubiformat` 写入 rootfs 槽的 UBI 镜像（首次安装/恢复） | 13,631,488 B | `0cf5804af75576801300d688126053d436fa156250db4fa33b2c84893d047139` |
| `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin` | LuCI / SSH `sysupgrade` 写入另一 rootfs 槽的升级镜像 | 12,831,272 B | `23647240d9739e9ae34888f17708b0c55cc82cfafa6365b94e77655d164faa64` |
| `SHA256SUMS` | 上述三个镜像的校验和（`sha256sum -c SHA256SUMS --ignore-missing`） | 390 B | — |

manifest 包含 `ipq-wifi-alibaba_ap4220`、`kmod-ath10k-ct` 和 `uboot-envtools`。Release 产物不包含任何单机 MAC、校准数据、凭据或原厂备份。

## 刷机与恢复

> **手动刷机指南**：**[FLASHING.zh-CN.md](FLASHING.zh-CN.md)** / **[FLASHING.md](FLASHING.md)**。本设备没有一键原厂 Web 刷机工具；首次安装需使用 UART + 原厂 U-Boot TFTP + initramfs。

### 首次安装摘要（实机已验证）

1. 写入任何数据前，先完成原厂 NOR+NAND 整片 Flash 备份并离线保存。连接 3.3 V USB 转串口（115200 8N1），主机网线接到 AP4220 **LAN** 口；主机配置 `192.168.1.123/24`，并通过 TFTP 提供发布文件。
2. 给设备冷断电重启，在 `Loading...` 倒计时期间连续发送至少 3 个 `@` 中断原厂 U-Boot。在 `(IPQ40xx) #` 提示符下配置仅内存生效的网络（`setenv ipaddr 192.168.1.12`、`setenv serverip 192.168.1.123`、`setenv netmask 255.255.255.0`）。
3. 加载并启动 initramfs：`tftpboot 0x84000000 immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb`，然后 `bootm 0x84000000`（默认 FIT 配置为 `config@ap.dk01.1-c2`）。
4. 在 initramfs 中把 `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi` 传到 `/tmp`，核对 SHA-256，并写入槽 1：
   `ubiformat /dev/mtd13 -f /tmp/immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi -y`。
5. 用 OpenWrt 的 `fw_setenv` 持久化 U-Boot 环境（`active=1`、`boot5=bootm 0x84000000`、`bootcmd=run setup && run bootlinux`、`args_common=root=mtd:ubi_rootfs rootfstype=squashfs`），执行 `sync; reboot`，让设备从 `rootfs1` 启动（内核 cmdline：`ubi.mtd=rootfs1 root=mtd:ubi_rootfs rootfstype=squashfs root=/dev/ubiblock0_1`）。
6. 启动后，主机接入 `br-lan 192.168.1.1/24`，打开 LuCI（`http://192.168.1.1/`）或 SSH（`root@192.168.1.1`，默认 root 密码为空）。请立即设置 root 密码和 Wi-Fi 加密；默认 AP 为开放 SSID `ImmortalWrt`。

### sysupgrade（双 rootfs）

- `squashfs-sysupgrade.bin` 已在实机上通过 `sysupgrade -n` 验证：连续两次升级依次切换 `rootfs1 -> rootfs2 -> rootfs1`，均成功重启，且每次 `fw_printenv active` 与启动槽一致。
- `platform.sh` 从 `/proc/cmdline` 的 `ubi.mtd=` 判断当前槽，把 `active` 切换到另一槽，并把新 UBI 镜像写入该槽。每个槽在 UBI 镜像中都带有自己的 `rootfs_data` 卷，因此跨槽配置保留未验证（实机测试均使用 `-n`）；升级前请备份 `/etc/config`，重启后核对。

### 恢复

- **启动 initramfs 恢复**：UART + 连续 `@` 中断 U-Boot，使用 `initramfs-uImage.itb` 执行 `tftpboot`/`bootm`，然后对损坏的槽（`rootfs1` 用 `/dev/mtd13`，`rootfs2` 用 `/dev/mtd14`）执行 `ubiformat` 写入 `squashfs-factory.ubi`，并确认 `fw_printenv active`。
- **切勿写入** NOR bootloader/内核分区（`SBL1`、`MIBIB`、`QSEE`、`CDT`、`DDRPARAMS`、`APPSBL`）、`ART` 或 `product_info`；原厂 U-Boot 有意保持不替换。bootloader 损坏时只能通过外部 SPI 编程器和私有整片备份恢复。
- **恢复原厂**：本仓库不提供原厂固件镜像；请使用自己的完整原厂备份恢复。
- **安全**：`ubiformat`、`fw_setenv` 和 sysupgrade 期间保持供电稳定，写入过程中严禁断电。

## 问题与未实现功能

- **WAN 未做物理链路测试**：验证时未插 WAN 网线/无对端，`wan` 保持 `NO-CARRIER`；只验证了端口配置、MAC 和 DHCP 客户端配置。
- **Wi-Fi 链路验证**：两个 AP 均使用正确的 BDF/预校准启动 hostapd，但未测试真实客户端关联、漫游和吞吐。
- **默认安全设置**：root 密码为空，默认 `ImmortalWrt` 2.4/5 GHz AP 开放（`encryption none`）。部署前请设置密码并启用 WPA2/WPA3。
- **sysupgrade 配置保留**：实机验证均使用 `sysupgrade -n`；依赖跨 A/B UBI 槽保留配置前请先验证 keep-config 行为。
- **USB 物理口**：xHCI 控制器与 root hub 已探测，`reg_usb` 5 V 已使能，但未接 USB 外设。
- **单机数据**：MAC/SN（`product_info`）、Wi-Fi 预校准（`ART`）、原厂固件备份和凭据均为设备私有数据，不公开。

## 参考资料

- 本地移植记录与验证日志：`port-ap4220/AP4220-PORT-NOTES.md`
- [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) — ImmortalWrt fork，分支 `ap4220/immortalwrt-25.12`
- [OpenWrt PR #18211](https://github.com/openwrt/openwrt/pull/18211) — 阿里云 AP4220 移植参考（已关闭/未合并）
- [firmware_qca-wireless](https://github.com/openwrt/firmware_qca-wireless) — `board-alibaba_ap4220.qca4019` 来源
