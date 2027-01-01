# 水星 MW315R v3.0

[English](README.md) · 简体中文 · [一键刷机](FLASHING.zh-CN.md) · [One-shot flashing](FLASHING.md)

水星 MW315R v3.0 是基于 MediaTek MT7628KN（MIPS 24KEc，8 MiB DDR1）的 2.4 GHz Wi-Fi 放大器。**原厂设备使用 1 MiB GigaDevice GD25Q08B Flash**，原厂 U-Boot 1.1.3 保持不变；本文记录的测试机经过硬件改装，把原 1 MiB Flash 芯片更换为 **8 MiB Winbond W25Q64BV**。原厂系统为 TP-Link PNE2.2（VxWorks，非 Linux），其 Web 升级只接受 RSA 签名的原厂包，不能直接上传 eCos 镜像。

设备已移植到 [Bettapro/mt7628-ecos-repeater](https://github.com/Bettapro/mt7628-ecos-repeater) 的替代 eCos 固件，修改位于 fork [alkaid-ops/mt7628-ecos-repeater](https://github.com/alkaid-ops/mt7628-ecos-repeater)。8 MiB 标准布局（chainloader + eCos）已在改装 8 MiB Flash 的实机上验证；面向原厂 1 MiB Flash 的 1 MiB 紧凑布局（U-Boot 直接从 `0xd000` 启动）已完成构建和主机测试，但尚未在未改装的 1 MiB 实机上验证。本设备不能运行 OpenWrt / ImmortalWrt：MT7628KN 只有 8 MiB RAM，低于官方最低 64 MiB 要求。

> 每台设备的原厂 Flash 完整备份、Wi-Fi 校准、MAC/序列号身份和凭据只保存在本地私有位置，不进入本仓库，也不包含在固件镜像中。

## 硬件

| 规格 | 描述 |
| --- | --- |
| 型号 | 水星 MW315R v3.0 |
| SoC | MediaTek MT7628KN / MIPS 24KEc / 580 MHz |
| 内存 | 8 MiB DDR1 |
| Flash | 原厂：1 MiB GigaDevice GD25Q08B（JEDEC `c8 40 14`，4 KiB 扇区，擦除命令 `0x20`）。测试机：改装为 8 MiB Winbond W25Q64BV（JEDEC `ef 40 17`） |
| Bootloader | 原厂 U-Boot 1.1.3（2016-07-04），不修改 |
| Wi-Fi | 2.4 GHz 802.11n（MT7628KN 内置射频） |
| 以太网 | 1× 10/100 Mbps RJ45 |
| 串口 | UART 57600 8N1（3.3 V TTL；本文未登记接口引脚位置） |
| 状态灯 | 单颗蓝色 LED，GPIO44，低电平点亮 |
| Reset 键 | 唯一按键，GPIO46，低电平按下 |

## LED 与按键

| 项目 | GPIO | 行为 |
| --- | ---: | --- |
| 状态灯 | GPIO44 | 低电平点亮。固件内置默认行为：启动时 1 Hz 慢闪，启动完成常亮，长按 Reset 触发恢复出厂提示时 2 Hz 快闪。启动完成后按网页配置的 LED 条目（`SYS_LED1..5`）显示；夜间关灯设置（`SYS_LED=off`）仍然生效。 |
| Reset | GPIO46 | 短按重启设备。按住 5 秒以上状态灯以 2 Hz 快闪提示，松手后恢复出厂设置并重启。 |

## Flash 布局

两种布局的原厂 U-Boot 都位于 `0x000000–0x00d000`，eCos 安装过程不写入该区域。

### 8 MiB 标准布局（板名 `MW315R`，改装 8 MiB Flash）

| 范围 | 大小 | 内容 |
| --- | ---: | --- |
| `0x000000–0x00d000` | 52 KiB | 原厂 U-Boot（未修改） |
| `0x00d000–0x030000` | 192 KiB | `0xd000` 处的 chainloader uImage（131,136 B，结束 `0x2d040`），其余擦除态 |
| `0x030000–0x040000` | 64 KiB | eCos 配置扇区（记录窗口 `0x31000–0x36000`） |
| `0x040000–0x050000` | 64 KiB | Wi-Fi 校准 / MAC 扇区（以原厂 RADIO 前 4 KiB 为底，写入 MAC 字段，其余 `0xFF`） |
| `0x050000–0x7f0000` | 7.625 MiB | eCos 固件分区（当前镜像 890,192 B，位于 `0x50000–0x129550`） |
| `0x7f0000–0x800000` | 64 KiB | 配置备份扇区 |

### 1 MiB 紧凑布局（板名 `MW315R-1M`，原厂 1 MiB Flash）

| 范围 | 大小 | 内容 |
| --- | ---: | --- |
| `0x000000–0x00d000` | 52 KiB | 原厂 U-Boot（未修改） |
| `0x00d000–0x0f4000` | 0xe7000（946,176 B） | eCos 固件分区；uImage 直接写入 `0xd000`（当前镜像 889,976 B，结束 `0xe6478`，余量 56,200 B） |
| `0x0f4000–0x0fa000` | 24 KiB | eCos 配置扇区（记录窗口 `0x0f5000–0x0fa000`，20 KiB） |
| `0x0fa000–0x0fb000` | 4 KiB | 校准 / MAC 扇区（4 KiB 擦除命令 `0x20`） |
| `0x0fb000–0x100000` | 20 KiB | 配置备份扇区（5 × 4 KiB） |

原厂 VxWorks 固件本身只使用前 1 MiB（`0x0–0x100000`），所以原厂 1 MiB Flash 和改装 8 MiB Flash 的 `CONFIG`（`0xfa000`）、`EXPLOG`（`0xfc000`）、`PROFILE`（`0xfe000`）和 `RADIO`（`0xff000`）偏移相同。

### 校准与 MAC 扇区

- 8 MiB：取原厂 `RADIO` 扇区（`0xff000`）前 4 KiB 写入 `0x40000`，其余 64 KiB 填 `0xFF`。
- 1 MiB：把原厂 4 KiB `RADIO` 直接复制到 `0xfa000`。
- 固定字段：chip id `0028 7628`；LAN MAC = 原厂 `PROFILE` 偏移 `0x28` 的前 6 字节；WAN MAC = LAN+1 写入 `0x2e`；Wi-Fi MAC = LAN−1 写入 `0x04`。
- 一键刷机工具会根据每台设备的原厂备份在本地重新生成该扇区；实际 MAC、序列号和校准数据不公开。

## 固件与发布

源码位于 fork [alkaid-ops/mt7628-ecos-repeater](https://github.com/alkaid-ops/mt7628-ecos-repeater)，基于 [Bettapro/mt7628-ecos-repeater](https://github.com/Bettapro/mt7628-ecos-repeater)。发布资产位于 [mw315r-20270101](https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/tag/mw315r-20270101)：

| 文件 | 用途 | 大小 | SHA-256 |
| --- | --- | ---: | --- |
| `eCos_MW315R_3.6.49.img` | 改装 8 MiB Flash 的 8 MiB 布局 uImage（镜像名 `zxrouter-MW315R`） | 890,192 B | `e788a6eac8088251205f1eb8ac574fcc29ed32d352a0f6c92c87ca662b5a6c23` |
| `eCos_MW315R-1M_3.6.49.img` | 原厂 1 MiB Flash 的 1 MiB 布局 uImage（镜像名 `zxrouter-MW315R-1M`） | 889,976 B | `e821657980715088c0be5ea674f9aaa6f1dc1876c4987d81893852bc945f907c` |
| `mw315r-chainloader-128k-20270101.img` | 8 MiB 布局 chainloader，写入 `0xd000` | 131,136 B | `f856470ab5e9b8ab1110bf12999703ff6425228708dbd658efc429dce3686e1a` |
| `SHA256SUMS.txt` | 上述资产的校验和 | 284 B | — |

固件默认使用纯 AP 配置：桥接 AP（`SYS_OPMODE=3`），不运行 DHCP 服务器和 NAT，管理和救援地址 `192.168.11.1/24`，mDNS 响应器默认名为 `extender`（客户端支持 mDNS 时可访问 `http://extender.local/`；可在 Web 中改名）。出厂默认：SSID `MW315R-AP`，WPA2-PSK/AES 密钥 `88888888`，信道 6，20 MHz，关闭 WPS，无 Wi-Fi uplink；Web 管理员用户名 `admin`、密码为空，Telnet 关闭。**刷机后请立即修改 Web 管理员密码和 Wi-Fi 密码。** 如果客户端没有从上游获取到 DHCP 地址，需要在 `192.168.11.0/24` 配置静态地址才能访问 `192.168.11.1`。

## 刷机与恢复

请使用[一键刷机教程](FLASHING.zh-CN.md)：从原厂系统出发，通过原厂 Web 漏洞先完整备份并校验原厂 Flash，再写入 chainloader、校准和固件，并逐字节读回校验。

手动恢复和安装：

- **Bootloader**：保留原厂 U-Boot（`0x0–0xd000`）。U-Boot 菜单 2 使用 TFTP；已实测环境中 TFTP 服务器为 `192.168.1.10`，设备为 `192.168.1.2`（以 U-Boot 提示为准）。
- **8 MiB 布局**：U-Boot 菜单 2 + TFTP 把 `mw315r-chainloader-128k-20270101.img` 写入 `0xd000–0x2d040`，chainloader 从 `0x50000` 加载 eCos uImage；日常 eCos 升级写入 `0x50000` 固件分区。
- **恢复原厂**：一键刷机工具会在私有备份目录保存 `mw315r-stock-restore.bin`（995,328 B，即原厂 `0xd000–0x100000`）和完整 Flash 备份。通过 U-Boot 菜单 2 + TFTP 写入 `mw315r-stock-restore.bin` 即可重新启动原厂 VxWorks；整片恢复使用私有完整备份和 SPI 编程器。
- **1 MiB 布局**：没有 chainloader，U-Boot 直接从 `0xd000` 启动 uImage；原厂恢复文件同样覆盖 `0xd000–0x100000`。
- **备份、擦除、写入期间严禁断电。**

串口参数为 57600 8N1；连接 3.3 V USB 串口前请先用万用表确认 GND/3.3 V/TX/RX。

## 验证状态

- **8 MiB 实机（2027-01-01，改装 8 MiB Flash）**：从原厂默认密码状态开始，一键刷机自动设置原厂 Web 密码、备份并校验 8 MiB 完整 Flash、检测 JEDEC ID `ef 40 17`，随后写入 `0xd000` chainloader、`0x40000` 64 KiB 校准和 `0x50000` eCos，读回校验通过并启动 eCos。eCos Web/API 可在 `192.168.11.1` 访问；`fw_used=890,192 B`，`fw_total=7,995,392 B`，板名 `MW315R`，默认 AP `MW315R-AP`。已实测通过 U-Boot 菜单 2 + 私有备份恢复原厂固件，再重新一键刷回 eCos；状态灯启动慢闪/就绪常亮/Reset 快闪已实现在刷入的固件中（见[LED 与按键](#led-与按键)）。
- **1 MiB 构建（面向原厂 1 MiB Flash）**：`BOARD_MW315R_1M=1` 生成的 uImage 为 889,976 B、镜像名 `zxrouter-MW315R-1M`（小于 946,176 B 分区上限），主机测试全部通过；主机侧备份校验和 4 KiB 校准生成与 8 MiB 校准前 4 KiB 一致。尚未在未改装的 1 MiB 实机（GD25Q08B、4 KiB 擦除、U-Boot 直接启动、原厂 Web 漏洞）上验证。
- **未验证**：真实 Wi-Fi 关联/吞吐及 24 小时以上稳定性。

## 限制

- 8 MiB RAM，无法运行 OpenWrt / ImmortalWrt。
- 仅支持 2.4 GHz。1 MiB 固件分区余量约 55 KiB，后续增加功能前需重新检查大小。
- 当前固件 Web 页面为英文单页，中文界面方案仍待定。
- 公开资产不包含原厂固件；恢复原厂必须保留自己的完整私有备份。

## 文档

| 文档 | 内容 |
| --- | --- |
| [FLASHING.zh-CN.md](FLASHING.zh-CN.md) | 一键刷机、资产校验、恢复与验证（中文） |
| [FLASHING.md](FLASHING.md) | One-shot stock-Web flashing, asset checks, recovery and verification |
| [固件源码](https://github.com/alkaid-ops/mt7628-ecos-repeater) | 含 MW315R 支持的 eCos fork |
| [发布 mw315r-20270101](https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/tag/mw315r-20270101) | 固件镜像、chainloader 与校验和 |
