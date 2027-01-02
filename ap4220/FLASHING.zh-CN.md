# 阿里云 AP4220 手动刷机

[English](FLASHING.md) · 简体中文 · [设备说明](README.zh-CN.md)

本指南通过调试串口和原厂 U-Boot 的 TFTP 客户端，把 ImmortalWrt 25.12.2 安装到原厂阿里云 AP4220。此设备没有原厂 Web 或一键刷机工具，只能手动操作；开始前必须把原厂整片 Flash 备份保存到离线位置。

> 仅适用于阿里云 AP4220（IPQ4018，4 MiB SPI NOR + 128 MiB SPI NAND）。刷机期间必须保持供电稳定，写入 Flash 时严禁断电。

## 前置条件

1. **已完成原厂 NOR+NAND 整片 Flash 备份并离线保存**（任何失误的主要恢复手段）。
2. 3.3 V TTL USB 转串口接到 UART0，**115200 8N1**，无流控；连接前先用万用表确认 GND/TX/RX。移植记录未登记接口引脚位置。
3. 主机网线接到 AP4220 的 **LAN** 口；主机网卡设为静态 **`192.168.1.123/24`**（无网关）。在存放下载文件的目录启动 TFTP 服务器（开放 UDP 69；如绑定 69 端口需要权限则用 `sudo`）。
4. 从 [ap4220-20270103](https://github.com/alkaid-ops/immortalwrt/releases/tag/ap4220-20270103) 下载发布文件并校验：

   ```bash
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/SHA256SUMS
   sha256sum -c SHA256SUMS --ignore-missing
   ```

   预期：

   | 文件 | 大小 | SHA-256 |
   | --- | ---: | --- |
   | `immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb` | 15,106,448 B | `8b82cfbeee8922807b3095754ee53ed6d5bf34837269298d44f090a4eaaf01a2` |
   | `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi` | 13,631,488 B | `0cf5804af75576801300d688126053d436fa156250db4fa33b2c84893d047139` |
   | `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin` | 12,831,272 B | `23647240d9739e9ae34888f17708b0c55cc82cfafa6365b94e77655d164faa64` |

   sysupgrade 镜像用于后续升级；首次安装只需要 initramfs 和 factory UBI。

## 1. 从原厂 U-Boot 启动 initramfs

打开串口控制台，给 AP4220 重新上电；在 stock U-Boot 输出 `Loading...` 倒计时期间连续发送至少 **3 个 `@`** 中断自动启动，进入 `(IPQ40xx) #` 提示符。

配置仅内存生效的网络（**不要**执行 `saveenv`）：

```text
setenv ipaddr 192.168.1.12
setenv serverip 192.168.1.123
setenv netmask 255.255.255.0
```

通过 TFTP 加载 initramfs 并启动：

```text
tftpboot 0x84000000 immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb
setenv bootargs console=ttyMSM0,115200n8
bootm 0x84000000
```

FIT 镜像包含两个配置；`bootm` 会选择默认的 **`config@ap.dk01.1-c2`**。（原厂 `cfgsel` 只接受 `config@5` 或 `config@ap.dk01.1-c2`，所以下面持久化的 `boot5` 直接调用 `bootm 0x84000000`。）

## 2. 写入 UBI 镜像并持久化 U-Boot 环境

initramfs 启动完成后，其 LAN 接口默认应为 `192.168.1.1/24`。从主机（仍处于同一网段）把 factory UBI 复制到 `/tmp` 并核对哈希：

```bash
scp immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi root@192.168.1.1:/tmp/ap4220-factory.ubi
```

在设备串口控制台执行：

```sh
sha256sum /tmp/ap4220-factory.ubi
# 必须匹配 0cf5804af75576801300d688126053d436fa156250db4fa33b2c84893d047139

ubiformat /dev/mtd13 -f /tmp/ap4220-factory.ubi -y

fw_setenv active 1
fw_setenv boot5 'bootm 0x84000000'
fw_setenv bootcmd 'run setup && run bootlinux'
fw_setenv args_common 'root=mtd:ubi_rootfs rootfstype=squashfs'
fw_printenv active boot5 bootcmd args_common

sync
reboot
```

`mtd13` 是 `rootfs1`。`fw_setenv` 写入 NOR `APPSBLENV`（`mtd5`），这些变量让原厂 U-Boot 从 UBI `kernel` 卷启动我们的 FIT 镜像并选择当前 rootfs 槽。重启后 `/proc/cmdline` 应包含 `ubi.mtd=rootfs1 root=mtd:ubi_rootfs rootfstype=squashfs root=/dev/ubiblock0_1`。

## 3. 启动后访问与验证

把主机网卡设为 `192.168.1.2/24`（或从 AP 获取 DHCP）。打开 **LuCI** `http://192.168.1.1/`，或用 `root@192.168.1.1` SSH 登录（默认 root 密码为空）。**请立即设置 root 密码并启用 WPA2/WPA3**——默认 2.4/5 GHz AP 为开放 SSID `ImmortalWrt`。

```sh
ssh root@192.168.1.1
cat /proc/cmdline
fw_printenv active boot5
ubinfo -a
iw dev
df -h /overlay
```

预期：`active=1`、`boot5=bootm 0x84000000`、cmdline `ubi.mtd=rootfs1`，UBI 卷 `kernel`（FIT 5,206,016 B）、`rootfs`（7,745,536 B）、`rootfs_data`（32,759,808 B），UBIFS `/overlay` 已挂载，两个 AP 接口 `phy0-ap0`（2.4 GHz）/`phy1-ap0`（5 GHz）已启动。

## 4. 后续升级（双 rootfs sysupgrade）

在 LuCI **System → Backup / Flash Firmware** 上传 `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin`，或复制到设备后执行：

```sh
scp immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin root@192.168.1.1:/tmp/ap4220-sysupgrade.bin
ssh root@192.168.1.1 'sysupgrade -n /tmp/ap4220-sysupgrade.bin'
```

`platform.sh` 会把 `active` 切到另一个槽并把新镜像写入该槽；设备重启进入 `rootfs2`（下次升级再切回 `rootfs1`）。每个槽都有独立的 `rootfs_data` 卷，实机验证均使用 `-n`；如果依赖保留配置，升级前请备份 `/etc/config` 并在重启后核对。

## 5. 恢复

1. 通过 UART 在 `Loading...` 期间连续发送 `@` 中断原厂 U-Boot，TFTP 加载 `initramfs-uImage.itb` 到 `0x84000000`，执行 `bootm 0x84000000`。
2. 在 initramfs 中对损坏的槽执行 `ubiformat` 写入 `squashfs-factory.ubi`：`rootfs1` 用 `/dev/mtd13`，`rootfs2` 用 `/dev/mtd14`。
3. 确认 `fw_printenv active` 与刚写入的槽一致，然后 `sync; reboot`。

切勿写入 NOR 的 `SBL1`/`MIBIB`/`QSEE`/`CDT`/`DDRPARAMS`/`APPSBL`、`ART` 或 `product_info`。本仓库不提供原厂固件镜像：只能从自己的整片备份恢复原厂系统（bootloader 损坏时需外部 SPI 编程器和该备份）。

发布文件与校验和列表见 [README.zh-CN.md](README.zh-CN.md#固件产物)。
