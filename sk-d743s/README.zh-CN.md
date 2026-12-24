# 创维 SK-D743S

[English](README.md) · 简体中文

创维 SK-D743S 是中国移动定制的 GPON 智能家庭网关，基于 ZXIC/Sanechips ZX279128S（双核 ARMv7 Cortex-A9，软浮点）。原厂系统运行 Linux 4.1.25+（Buildroot 2017.05，软件版本 `V1.1.0`），启动链为 ZXIC/创维 bootheader + secondboot + U-Boot 2013.04，NAND 采用双 32 MiB 内核槽布局（`kernel0`/`kernel1`）。

设备已移植到 **ImmortalWrt 25.12.2（Linux 6.12.103）**，当前从 NAND 槽 0（`kernel0`）启动，使用自包含 initramfs 槽镜像和持久 UBI overlay。路由/AP、双频 Wi-Fi、4 口千兆以太网（LAN1–3，LAN4 作 WAN）、USB xHCI、RJ11 FXS 电话口（Asterisk + PBX 分机 2001）及持久化配置均可用。原厂 `kernel1`（槽 1，`V1.1.0`）保持原样作为恢复槽。**GPON/OMCI 未实现也未启用；光纤上行未使用，未进行激光/TX 开启或 OLT 注册。**

> 本机凭据与单机数据——原厂备份、校准数据、MAC/序列号身份信息及 SIP/PBX 密码——只保存在设备上，不随本仓库分发。

## 硬件

| 规格 | 描述 |
| --- | --- |
| 型号 | 创维 SK-D743S |
| SoC | ZXIC/Sanechips ZX279128S / 双核 ARMv7 Cortex-A9 @ 1000 MHz / 无 VFP/NEON（用户态软浮点）/ GIC、PL310 L2C-310 256 KiB、ARM global timer 500 MHz |
| 内存 | 512 MiB DDR4（16-bit），位于 `0x40000000` |
| SPI NAND | Winbond W25N02KV / 256 MiB SLC / 2 KiB page / 128 B OOB / 128 KiB 擦除块 / 片内 8-bit ECC / 50 MHz SPI |
| 2.4 GHz Wi-Fi | MediaTek MT7603EN，位于 PCIe1（`01:00.0`，PCI `14c3:7603`）/ `mt7603e`（mt76） |
| 5 GHz Wi-Fi | MediaTek MT7613BEN，位于 PCIe0（`00:00.0`，PCI `14c3:7663`，按 MT7663 处理）/ `mt7615e`（mt76） |
| 光模块 / GPON | ZX279128S GPON MAC/TM/NPP/PP/IDM 及 I2C `0x51` 上的 GN25L95 BOB（无主线驱动；未启用） |
| 以太网 | ZX279128S 交换/GMAC，4 个内部 GEPHY（MDIO 地址 10–13），4×GE RJ45 |
| FXS SLIC | Silicon Labs Si3218x ProSLIC，经 ZX279128S SSP（`0x9a105000`）+ TDM/PCM（`0x9a106000`）连接，RJ11 接口 |
| USB | DWC2 HS OTG（`0x09000000`）与 DWC3/xHCI（`0x09100000`，USB 3.0 SuperSpeed）；xHCI 可用，DWC2 探测失败 |
| CPU 平台 | `zte,zx279128s-smp` / DTS `compatible = "skyworth,sk-d743s", "zte,zx279128s"` |

原厂观测版本：Linux `4.1.25+`（Buildroot 2017.05）、softversion `V1.1.0`、hardversion `V1.0`；U-Boot 自报 `2013.04-svn234745`，产品版本串为 `U-Boot 1.0.0 20221208151158`。

## 接口

| 接口 | 描述 |
| --- | --- |
| 电源 | DC 输入（具体额定值未在移植记录中登记） |
| 网口 | 4×GE RJ45；物理 LAN1–LAN3 为 LAN，物理 LAN4 在 OpenWrt 默认配置中作为 WAN（DHCP 客户端） |
| 光纤 | 1×GPON（GN25L95 BOB）；无驱动且未启用，按策略关闭激光/TX（未做 GPON OLT 注册） |
| 电话 | 1×RJ11 FXS |
| USB | xHCI host（USB 3.0 SuperSpeed + HS root hub）；DWC2 HS OTG 控制器存在但探测失败；外部口数量/实插测试未见记录 |
| Wi-Fi | 2.4 GHz MT7603EN + 5 GHz MT7613BEN（MT7663），默认两个 AP 都桥接到 `br-lan` |
| 串口 | UART0 位于 `0x94404000`，`ttyAMA0`，115200 8N1，3.3 V TTL；移植记录未登记物理接口位置/线序 |
| LED | 前面板：电源、PON 注册、光信号丢失（LOS）、无线（GPIO 驱动）+ LAN1、LAN2、LAN3、LAN4/WAN1（硬件链路驱动）；另有 3 处未焊 LED 的空焊盘，丝印为 `phone`/`USB1`/`USB2` |
| 按键 | 仅有 4 个未确认的输入候选（GPIO 49/62/15/21）；功能和极性未确认，未启用按键节点 |

## LED 与按键

前面板有 8 个已焊接 LED，另有 3 处未焊 LED 空焊盘。2026-12-24 在真机上通过 sysfs 逐脚拉高/拉低并由用户确认面板灯状态，得到如下映射（低电平点亮，与原厂初始化 `gpio6=0`、其余为 1 一致）。

| 面板标识 | GPIO（bank/line） | Linux GPIO 号 | 有效电平 | 当前状态 / OpenWrt 行为 |
| --- | --- | ---: | --- | --- |
| 电源 | GPIO6（bank0 line6） | 518 | 低电平点亮 | 已确认；初始亮。尚未写入 DTS |
| PON 注册 | GPIO40（bank2 line8） | 552 | 低电平点亮 | 已确认；初始灭。尚未写入 DTS |
| 光信号丢失（LOS） | GPIO41（bank2 line9） | 553 | 低电平点亮 | 已确认；初始灭。尚未写入 DTS |
| 无线（Wi-Fi） | GPIO53（bank3 line5） | 565 | 低电平点亮 | 已确认；初始灭。尚未写入 DTS |
| 空焊盘（丝印 `phone`/`USB1`/`USB2` 之一） | GPIO12（bank0 line12） | 524 | 低电平（候选） | 未焊 LED；三者与 GPIO12/55/61 的精确对应未确认 |
| 空焊盘（丝印 `phone`/`USB1`/`USB2` 之一） | GPIO55（bank3 line7） | 567 | 低电平（候选） | 未焊 LED；三者与 GPIO12/55/61 的精确对应未确认 |
| 空焊盘（丝印 `phone`/`USB1`/`USB2` 之一） | GPIO61（bank3 line13） | 573 | 低电平（候选） | 未焊 LED；三者与 GPIO12/55/61 的精确对应未确认 |
| LAN1、LAN2、LAN3、LAN4/WAN1 | 以太网交换/PHY 链路硬件 | — | 链路驱动 | 用户实测插入对应网口后各自均点亮；当前 WAN1 链路 up 亮，LAN1–3 无链路灭 |

LED 说明：

- **当前 DTS 中没有任何 LED 节点**，`01_leds` 也没有 SK-D743S 条目。2026-12-24 的测试是临时 sysfs 操作，测试完成后已恢复初始状态（电源亮、PON/LOS/无线灭）并 unexport 全部测试 GPIO。后续如需常驻触发器，`gpio-leds` 节点应只启用 4 个已焊接的 GPIO LED（GPIO6/40/41/53）。
- 三处空焊盘分别丝印 `phone`、`USB1`、`USB2`；因没有可观察的 LED，GPIO12/55/61 与这三个丝印的一一对应关系暂未确认。
- LAN LED 由以太网链路/交换硬件控制，不属于上述 GPIO。
- **按键**：原厂板级数据只给出 4 个输入/按键候选——GPIO62、GPIO15、GPIO21、GPIO49，功能、有效电平和上下拉均未确认。当前未启用 `gpio-keys` 节点；`gpio-zx279128s` 驱动也尚未实现 GPIO 中断，只能轮询。

## 调试串口

- **串口**：UART0 位于 `0x94404000`，ZTE PL011 兼容，`ttyAMA0`，GIC_SPI 11（Linux IRQ 43）。
- **参数**：`115200 8N1`，3.3 V TTL，无流控。主机侧实测使用 `/dev/ttyUSB0`，`115200 8N1`。
- **内核 console**：`console=ttyAMA0,115200n8 earlycon=zxuart,0x94404000 rdinit=/init`，配置 `CONFIG_CMDLINE_FORCE=y`。
- **接口位置/线序**：当前移植记录未登记物理接口位置和 TX/RX/GND 线序，接线前需用万用表确认。

串口输出覆盖 bootheader/secondboot/U-Boot 和 Linux 控制台。原厂系统启动早期会短暂出现 `skyworth login:`，启动完成后串口输入会被禁用。在 U-Boot 中，1 秒自动启动倒计时内发送回车（CR，0x0d）即可中止启动并进入无密码 `=>` 命令行；提示 `Hit 1 to upgrade software version` 在本 U-Boot 中未接线，代码只接受 CR。

## 启动与镜像格式

- **Bootloader**：未刷写替换。`mtd1`（`u-boot`，2 MiB，位于 `0x0`）包含 ZXIC bootheader、secondboot 和 **U-Boot 2013.04-svn234745**（2022-12-08）、`0x7a000` 处版本块，以及 `0x180000` 处唯一的 128 KiB U-Boot 环境块（无备份副本）。不要擦写 `mtd1`；引导区损坏只能靠外部 SPI NAND 编程器和完整备份恢复。
- **选槽**：U-Boot 以 128 KiB 步长扫描 `kernel0`（`0x00200000`）和 `kernel1`（`0x02200000`），校验槽头 magic 和 CRC32，然后读取 `others`（`mtd7`，`0x04200000`）首 4 KiB 中的 `BootImageNum=0x0000000X`。只接受 `0`（槽 0）和 `1`（槽 1）；缺失/非法时默认槽 0。
- **回退行为**：仅当槽读取错误、magic 不符、槽头 CRC 或 uImage CRC 失败时，U-Boot 会交换另一槽重试一次。**没有 bootcount/watchdog 回退**：内核能加载但 panic/挂起时不会自动切槽，必须通过串口命令行手工恢复。
- **环境块副作用**：选中槽/`BootImageNum` 变化后，U-Boot 会更新 `versioninfo` 并自动执行 `saveenv`，擦写 `0x180000–0x19ffff` 的单个 128 KiB 块。首次切槽时务必保持供电稳定；不要依赖 `/proc/skubootenv` 修改 `versioninfo`。
- **原厂升级工具提醒**：不要用原厂 `siupgrade switchver` 做最小切槽——它还会改写 `OsgiPartion`/`PhappPartion` 和 tagparam 文件。

### 内核槽头（0x1e0）+ Legacy uImage

原厂槽和 OpenWrt 槽镜像使用相同的封装头：

| 偏移 | 字段 | 值 / 含义 |
| ---: | --- | --- |
| `0x00–0x0f` | Magic | `99999999 44444444 55555555 aaaaaaaa`（4×LE32） |
| `0x24–0x2b` | 版本串 | 原厂 `V1.0.0` / `V1.1.0`；OpenWrt 镜像使用 `OWRT` |
| `0x54` | 槽总长 | `0x1e0 + uImage 长度` |
| `0x58` | uImage 长度 | 包含 0x40 字节 Legacy uImage 头 |
| `0x5c` | uImage 偏移 | `0x1e0` |
| `0x60` | uImage CRC32 | 覆盖整个 uImage（头+数据）的 CRC32，小端 |
| `0x64` | 状态 | `0`（非 0 会让 U-Boot 报告槽状态 8） |
| `0x68` | 重复总长 | 与 `0x54` 相同 |
| `0x118` | 槽头 CRC32 | 覆盖槽头 `0x14..0x117`（260 字节）的 CRC32，小端 |
| `0x11c–0x12b` | 时间戳 | 14 位 ASCII `YYYYMMDDHHMMSS`，NUL 填充 |
| `0x12c` | flags 来源 | `0` |
| `0x130` / `0x134` | flags 来源 | `0xffffffff` / `0xffffffff` → U-Boot flags `0x83` |
| `0x138` | 模板字段 | `0x10000000`（沿用原厂模板） |

- `+0x1e0` 处的 uImage 为标准 Legacy uImage（`os=Linux`、`arch=ARM`、`type=Kernel`、`comp=none`）。普通槽 Load/Entry 为 `0x40008000`；OpenWrt initramfs RAM 启动镜像使用 **`0x48008000`**，因为加载到 `0x40008000` 会覆盖 U-Boot 在 `0x41000000`/`0x41800000` 附近的网络缓冲区。实测启动路径会把 uImage 拷到 `0x48008000`。
- `target/linux/sanechips/image/sk_slot.py` 实现 `pack`、`check`、`info`、`others-get` 和 `others-set`。OpenWrt 用原厂 `kernel1` 槽头模板生成 `OWRT` 头；用原厂 `V1.1.0` 参数重建的槽头与原 `mtd6.bin[0:0x1e0]` 逐字节一致，`others-set` 只修改 `BootImageNum` 的 8 位十六进制数字。
- 当前 `kernel0` 镜像上限为 **16 MiB**：原 32 MiB 槽 0 在 Linux 侧拆成 16 MiB `kernel0`（槽头 + initramfs uImage）和 16 MiB `kernel0_data`（UBI 持久 overlay）。原厂 U-Boot 仍扫描原始 `0x200000` 区域，不受 Linux 侧拆分影响。

### 原厂分区（15 个 Linux MTD，擦除块均为 128 KiB）

| MTD | 名称 | 偏移 | 大小 | 说明 |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `whole flash` | `0x00000000` | 256 MiB | 整片 NAND 只读线性视图（OpenWrt DTS 未描述） |
| mtd1 | `u-boot` | `0x00000000` | 2 MiB | bootheader + secondboot + U-Boot + 版本块 + env；**绝不能动** |
| mtd3 | `kernel0` | `0x00200000` | 32 MiB | 原厂 `V1.0.0`，原未激活槽；现被 OpenWrt 覆盖（前 16 MiB）+ `kernel0_data` |
| mtd6 | `kernel1` | `0x02200000` | 32 MiB | 原厂 `V1.1.0`，原激活槽；保持原样作恢复槽 |
| mtd7 | `others` | `0x04200000` | 6 MiB | ASCII 参数区（`BootImageNum`、`OsgiPartion` 等）；无 CRC/签名 |
| mtd2 | `parameter tags` | `0x04800000` | 4 MiB | 单机参数，含 `0x3c18b2` 处出厂 MAC；OpenWrt 中以只读方式保留 |
| mtd5 | `usercfg` | `0x04c00000` | 8 MiB | 原厂 JFFS2 配置（单机数据，不入库） |
| mtd4 | `middleware` | `0x05400000` | 4 MiB | 原厂 middleware JFFS2 |
| mtd8 | `wlan` | `0x05800000` | 4 MiB | 原厂 JFFS2 Wi-Fi 校准：`MT7603E.bin`（512 B）、`MT7613E_EEPROM.bin`（1536 B） |
| mtd9 | `phoneapp` | `0x05c00000` | 2 MiB | 原厂应用槽 |
| mtd13 | `phoneapp1` | `0x05e00000` | 2 MiB | 原厂升级模块 |
| mtd10 | `osgi` | `0x06000000` | 30 MiB | 原厂 OSGi 槽 |
| mtd12 | `osgi1` | `0x07e00000` | 30 MiB | 原厂 OSGi 槽 |
| mtd11 | `plugin_data` | `0x09c00000` | 96 MiB | 原厂数据/插件 JFFS2（单机数据，不入库） |
| mtd14 | `awifi` | `0x0fc00000` | 4 MiB | 原厂 awifi 分区 |

刷写前已完成过完整只读备份（两份 256 MiB 整片数据区 dump、一份 285,212,672 字节含 OOB 原始 dump 和 14 个分区 dump），与设备凭据一起保存在本地私有位置，不随本仓库分发。

### OpenWrt 布局（当前，15 个 Linux MTD）

| MTD | 名称 | 偏移 | 大小 | 说明 |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `u-boot` | `0x00000000` | 2 MiB | 原厂引导区，只读 |
| mtd1 | `kernel0` | `0x00200000` | 16 MiB | OpenWrt 槽镜像（0x1e0 头 + initramfs uImage，当前 12,702,272 B） |
| mtd2 | `kernel0_data` | `0x01200000` | 16 MiB | UBI 分区；`rootfs_data` 卷挂载为 `/overlay` |
| mtd3 | `kernel1` | `0x02200000` | 32 MiB | 原厂 `V1.1.0` 恢复槽，未改动（SHA-256 `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9`） |
| mtd4 | `others` | `0x04200000` | 6 MiB | `BootImageNum=0x00000000`；切槽时只重写首 128 KiB 块 |
| mtd5 | `parameter_tags` | `0x04800000` | 4 MiB | `0x3c18b2` 出厂 MAC 基址（LAN）与 base+1（WAN），通过 `nvmem-layout`/`mac-base` 读取；只读 |
| mtd6 | `usercfg` | `0x04c00000` | 8 MiB | 原厂配置保留 |
| mtd7 | `middleware` | `0x05400000` | 4 MiB | 原厂 middleware 保留 |
| mtd8 | `wlan` | `0x05800000` | 4 MiB | Wi-Fi 校准源，固件 hotplug 助手按需只读挂载 |
| mtd9 | `phoneapp` | `0x05c00000` | 2 MiB | 原厂 phoneapp 保留 |
| mtd10 | `phoneapp1` | `0x05e00000` | 2 MiB | 原厂升级模块保留 |
| mtd11 | `osgi` | `0x06000000` | 30 MiB | 原厂 OSGi 保留 |
| mtd12 | `osgi1` | `0x07e00000` | 30 MiB | 原厂 OSGi 保留 |
| mtd13 | `plugin_data` | `0x09c00000` | 96 MiB | 原厂插件数据保留 |
| mtd14 | `awifi` | `0x0fc00000` | 4 MiB | 原厂 awifi 保留 |

首次启动且 `kernel0_data` 为空白分区时，`/lib/preinit/81_sk_overlay` 会执行 `ubiformat`、挂载 UBI、创建 `rootfs_data` 卷并交给 `mount_root` 挂载。若分区非空且不是 UBI，脚本会拒绝写入并保持纯 RAM 运行。实测结果：`/dev/ubi0_0` 挂载在 `/overlay`（`overlayfs:/overlay /`），卷约 10.1 MiB（文件系统 8 MiB，可用约 7 MiB）；在 `/etc` 下写入测试文件后重启仍保留。由于该阶段 `/dev` 还是 tmpfs，preinit 钩子还会手动创建相应设备节点。

## OpenWrt / ImmortalWrt 支持

当前验证平台为 **ImmortalWrt 25.12.2（`r38135-0c4cd0f9920a`），Linux 6.12.103**，target `sanechips/generic`，设备 profile `skyworth_sk-d743s`，DTS `zx279128s-skyworth-sk-d743s.dts`，`compatible = "skyworth,sk-d743s", "zte,zx279128s"`。target 使用 `CPU_TYPE:=cortex-a9`，不带 FPU 特性并启用 `CONFIG_SOFT_FLOAT=y`（CPU 无 VFP/NEON）。

| 仓库 / 分支 | 内核 | 状态 |
| --- | --- | --- |
| [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) fork 本地分支 `sk-d743s-port`（`/home/hsy/project/nas/op/sk-d743s-port`） | 6.12.103 | 已构建并在本机验证（当前设备运行此线） |

`sk-d743s-port` 分支相对 ImmortalWrt `v25.12.2`（基线提交 `4fc16f2`）的移植提交：

| 提交 | 作用 |
| --- | --- |
| `0f6c455` | 新增 ZX279128S target 与 SK-D743S 骨架 |
| `e282563` | 整合槽镜像、REA 修复和守卫式 A/B 更新 |
| `de530a6` | 修复早期 timer panic 与 ZX PL011 控制台 |
| `5fb1c4e` | 启用 devtmpfs |
| `424faf4` | 启用网络、WAN 访问与 UBI overlay |
| `af996c1` | 新增 FXS TDM/Si3218x 驱动与 Asterisk VoIP |
| `e3304ae` | 将 FXS 网关接入 PBX 分机 2001（当前） |

原型分支 `sk-d743s-slotb`（提交 `1b4e3d7`）是最初的 0x1e0 槽打包器与守卫式 A/B sysupgrade 实现，已整合进 `sk-d743s-port`。

### 驱动

| 组件 | 芯片 / 硬件 | 驱动 | 状态 |
| --- | --- | --- | --- |
| CPU / SMP / GIC / L2C / timer | 双核 Cortex-A9（无 VFP/NEON）、PL310 256 KiB | ZX279128S 平台/SMP（PR #25469 回移）、软浮点 | ✅ 双核启动，L2C 与 global timer 正常 |
| 串口控制台 | ZX279128S UART0 @ `0x94404000` | ZTE PL011 `vendor_zte` + 补丁 001/029/030/031 | ✅ `earlycon` 与 `ttyAMA0` 正常 |
| 时钟 / 复位 / 重启 | topcrm、crm2、lsp0crpm、lsp1crpm | `clk-zx279128s`、`syscon-reboot` | ✅ |
| GPIO / pinctrl | 6 个 GPIO bank、pinctrl-single | `gpio-zx279128s`、`pinctrl-single` | ✅ GPIO 正常；未实现 GPIO 中断 |
| SPI NAND | Winbond W25N02KV 256 MiB | `spi-zx` + `spi-nand` + UBI/UBIFS | ✅ 15 个 MTD 分区；UBI overlay 持久化 |
| PCIe | 2 个 DWC 根端口（PCIe0/1） | `pcie-zx279128s` + `phy-zx279128s-pcie` | ✅ 双链路 up；独立低有效复位 GPIO52/54 |
| 2.4 GHz Wi-Fi | MT7603EN（`14c3:7603`） | `mt7603e` / mt76 + EEPROM 回退 | ✅ AP 工作，加载原厂校准 |
| 5 GHz Wi-Fi | MT7613BEN 按 MT7663（`14c3:7663`） | `mt7615e` / mt76 + MT7663 AP 固件 | ✅ AP 工作，加载原厂校准 |
| 以太网 / 交换 | ZX279128S switch + 4 个内部 GEPHY | `zx279128s-eth`（phylink/switchdev）+ `mdio-zx279128s` | ✅ LAN1–3 + WAN（LAN4），1 Gbps 链路与 DHCP |
| USB xHCI | DWC3/xHCI @ `0x09100000` | `dwc3-of-simple`（补丁 025）+ `xhci-plat` | ✅ root hub 注册（USB 3.0 SuperSpeed）；未见外接设备测试 |
| USB DWC2 | HS OTG @ `0x09000000` | `dwc2` | ⬜ 探测失败：`Bad value for GSNPSID: 0x00000000` |
| FXS | Si3218x ProSLIC + ZX279128S SSP/TDM | `kmod-sk-fxs`（`package/kernel/sk-fxs`） | ✅ 线路/语音/FXS 正常 |
| VoIP 用户态 | — | Asterisk 23.1.0 + `asterisk-chan-en75xx` + `sk-d743s-voip` | ✅ 本地测试与 PBX 分机 2001 正常 |
| 2.4/5 GHz 校准 | 原厂 `wlan` JFFS2 文件 | `11-mt76-caldata` + mt76 补丁 102 + mt76 补丁 101 | ✅ 只读提取 `MT7603E.bin`/`MT7613E_EEPROM.bin`；保持原厂 BSSID |
| GPON MAC / TM / NPP / PP / IDM | ZX279128S GPON 模块 | 无 | ⬜ 仅有 disabled 占位 |
| 光模块 BOB | GN25L95 @ I2C `0x51` | 无（I2C 控制器驱动也缺失） | ⬜ 未实现；激光/TX 未开启 |
| OMCI | — | 无 | ⬜ 未实现 |
| LED | GPIO（4 个已焊 LED + 3 处空焊盘） | 包内有 gpio-leds；无板级节点 | 🟡 2026-12-24 已确认映射；尚未写入 DTS/常驻触发器 |
| 按键 | 4 个输入候选 | 无板级节点；未接 gpio-keys-polled | ⬜ 功能/极性未确认 |
| I2C / 温度 / 看门狗 | ZX279128S I2C、温度、WDT | 无（重启用 syscon-reboot；WDT 未启用） | ⬜ 仅 disabled 占位 |
| sysupgrade | — | `platform.sh` SK-D743S 守卫 + `sk_slot.py` | 🟡 守卫式更新已实现但默认锁定；布局检查已在真机验证，守卫写入路径未启用 |

### 关键板级修复

- **ARM global timer panic**：`CONFIG_ARM_GT_INITIAL_PRESCALER_VAL=0` 导致 `time_init` 中 `global_timer_of_register` 执行 `udf` 除零 panic；改为 `1`（`de530a6`）。
- **ZX PL011 控制台静音**：打印 `printk: legacy console [ttyAMA0] enabled` 后，`pl011_console_write()` 关闭 ZX UART 工作时钟导致输出停止。补丁 031 让 `vendor_zte` 控制台保持时钟开启（setup 时 `clk_enable()` 一次，写入不再 toggle），补丁 030 增加 TX 等待超时，补丁 029 增加 `earlycon=zxuart,0x94404000`；`CONFIG_CMDLINE_FORCE=y` 固定控制台和 `rdinit=/init` 参数。
- **必须启用 devtmpfs**：target 配置和构建配置强制 `CONFIG_DEVTMPFS=y`、`CONFIG_DEVTMPFS_MOUNT=y`（`5fb1c4e`），否则无法正常启动和运行 ubusd。
- **rootfs 文件权限**：tracked 文件须保持 0644/0755（umask 0022）。曾因 0066 umask 签出导致 `/etc/passwd`/`/etc/group` 为 0600，`ubusd` 无法读取用户/组数据库，procd 卡在 `- ubus -`。
- **PCIe 复位模型**：原厂 `wifi_pcie_reset()` 对 PCIe0/MT7613 使用 GPIO52（`gpio3` line4）、对 PCIe1/MT7603 使用 GPIO54（`gpio3` line6）各自做独立低有效脉冲，无单独 enable 线。DWC 驱动从 H3600 的共享 reset+enable 模型改为逐控制器 reset GPIO。
- **L2C/PCIe 死锁**：`CONFIG_CACHE_L2X0_IO_LOCK=y` 配合 mt76 补丁 101，将 PCIe 寄存器读与 outer cache 维护串行化，避免 ZX279128S L2C-310 死锁。
- **Wi-Fi 校准**：原厂 `wlan` JFFS2 分区包含 `MT7603E.bin`（512 B，magic `0376`）和 `MT7613E_EEPROM.bin`（1536 B，magic `6376`）。固件 hotplug 助手 `11-mt76-caldata` 只读挂载 `wlan`，提取到 `/lib/firmware/mediatek/mt7603_eeprom.bin` 和 `mt7663_eeprom.bin`；mt76 补丁 102 在无有效 DT EEPROM 时通过 `request_firmware()` 回退加载。两个射频均使用原厂校准和 BSSID。
- **USB xHCI glue**：6.12 没有 `dwc3-generic-plat`；补丁 025 给 `dwc3-of-simple` 增加 `zte,zx279128s-dwc3`，DTS 使用 vendor 风格父/子节点和 topcrm 时钟/复位。
- **以太网 MAC 与 WAN 角色**：出厂 MAC 基址从 `parameter_tags` 偏移 `0x3c18b2` 经 `nvmem-layout`/`mac-base` 读取；LAN 用基址，WAN 用 base+1。port 3（物理 LAN4）配置为 WAN DHCP；`02_network` 设置 `lan1 lan2 lan3` + `wan`。
- **WAN 管理访问**：`99-sk-wan-access` 打开防火墙 WAN zone input、去掉 dropbear 仅监听 LAN 的限制，并设置 `uhttpd` `rfc1918_filter=0`；实测可经 WAN 地址访问 HTTP/LuCI 和 SSH。这是实验环境有意开放，部署前应限制并设置 root 密码。
- **持久 overlay**：`/lib/preinit/81_sk_overlay` 将空白的 `kernel0_data`（16 MiB）格式化为 UBI、attach、创建 `rootfs_data`、补齐 `/dev` 节点后交给 `mount_root`；已有 UBI/卷则直接复用，不重复格式化。
- **FXS PCM 标定**：必须使用 `ProSLIC_PCMTimeSlotSetup(ch, 1, 1)`（TDM 帧起点后 1 个 PCLK 偏置）才能得到正确的 16-bit 线性 PCM；TDM 时隙按大端存储，驱动在 8 kHz / 10 ms 帧中转换为小端有符号 16-bit 单声道。数字回环逐样本一致，overruns/underruns/DMA errors 均为 0。
- **FXS 启动竞态**：`sk-d743s-voip.init` 等待 `/dev/en75xx-fxs0` 出现，修正权限为 `root:asterisk 0660`，启动 Asterisk 并重试 `module load chan_en75xx.so`，直到 `en75xx show lines` 有响应。

### 外设状态

- ✅ 正常
- 🟡 部分可用 / 有限验证
- ⬜ 未实现 / 未启用

| 外设 | 状态 | 备注 |
| --- | --- | --- |
| CPU / 512 MiB DDR4 | ✅ | 双核 Cortex-A9 SMP、软浮点用户态，L2C 和 global timer 正常 |
| SPI NAND / MTD / UBI | ✅ | W25N02KV、15 个 MTD 分区，UBIFS overlay 重启后仍保留 |
| 4×GE 网口 | ✅ | LAN1–3 + LAN4/WAN，1 Gbps 全双工、WAN DHCP、MAC 稳定 |
| 2.4 GHz Wi-Fi | ✅ | MT7603E AP 桥接 `br-lan`，加载 `wlan` 原厂校准，默认开放 SSID `ImmortalWrt` |
| 5 GHz Wi-Fi | ✅ | MT7613BEN/MT7663 AP 桥接 `br-lan`，原厂校准，默认开放 SSID `ImmortalWrt` |
| LAN LED | ✅ | 硬件链路驱动；用户实测 LAN1–LAN4/WAN1 各自插线后点亮 |
| GPIO LED | 🟡 | GPIO6/40/41/53 映射已确认并手动测试；尚未写入 DTS |
| LED 触发器配置 | ⬜ | 尚无 `gpio-leds` 或 UCI LED 触发器；3 处空焊盘未用 |
| 按键 | ⬜ | 4 个输入候选（GPIO49/62/15/21）未确认；无按键节点 |
| USB xHCI | ✅ | host 控制器与 root hub（USB 3.0 SuperSpeed/HS）注册；未见外接设备测试 |
| USB DWC2 | ⬜ | 探测失败 `Bad value for GSNPSID: 0x00000000` |
| FXS 电话口 | ✅ | Si3218x ProSLIC 初始化成功（`ProSLIC_Init ret=0`，VBAT 约 58.6–58.7 V），`/dev/en75xx-fxs0` 摘挂机/ring 状态切换正常，DMA 错误为 0；用户已确认实体模拟话机实测通过 |
| Asterisk / VoIP | ✅ | 本地 600 Echo、601/700 路由、SIP PBX 分机 2001 已注册；呼入/呼出信令及 150/150 包 Echo RTP 验证通过 |
| LuCI / uhttpd / SSH | ✅ | HTTP/LuCI 登录页和 SSH 可通过 WAN 访问；root 密码默认空 |
| 持久 overlay（`/overlay`） | ✅ | `kernel0_data` UBI `rootfs_data`，首次启动自动创建，写入数据跨重启保留 |
| sysupgrade | 🟡 | 守卫式更新已实现（`allow-sysupgrade`、原厂 `kernel1` 保护）；默认禁用，尚未在真机执行守卫路径 |
| GPON 光模块 / BOB | ⬜ | I2C `0x51` 的 GN25L95 无驱动；I2C 控制器驱动也缺失 |
| GPON MAC / 上行 | ⬜ | 无 GPON MAC/TM/NPP/PP/IDM 驱动；光纤上行未启用 |
| OMCI | ⬜ | 未实现；不创建 POTS UNI |
| 温度 / 看门狗 / I2C | ⬜ | 节点保持 disabled；重启使用 `syscon-reboot`，未启用硬件看门狗 |

### 固件产物（2026-12-23，ImmortalWrt 25.12.2）

```text
immortalwrt-sanechips-generic-skyworth_sk-d743s-initramfs.uImage
  12,702,272 B  sha256 eb8fb186ed0c21ff4708bc81c9ebf50e9092e8aa40472740375995e4c6a47739
immortalwrt-sanechips-generic-skyworth_sk-d743s-squashfs-sysupgrade.bin
  22,876,441 B  sha256 627d568a397db04cf31dde8557a9e51aa410738eb4978b65fadbecbf6e72769d
```

- initramfs 镜像的 `sk_slot.py check`：`OK: version=OWRT timestamp=20260906080336 total=0xc1d240 uimage=0xc1d060 uimage_crc=0xd5ae76c4 header_crc=0x2fe6e6f3 load/entry=0x48008000`。
- 该镜像写入 `kernel0` 后 `mtd verify` 实机通过（`Success`，MD5 `6176427541337293397e033080cd5953`），重启后正常从槽 0 启动。
- `squashfs-sysupgrade.bin` tar 内含 `sysupgrade-skyworth_sk-d743s/{CONTROL,kernel,root}`；其中 `kernel` 成员与独立 initramfs 槽镜像逐字节一致，squashfs `root` 成员只是随 tar 携带，原厂 U-Boot 启动路径不会挂载它（持久化由 `kernel0_data` UBI overlay 提供）。
- 全程原厂 `kernel1` 保持逐字节未变（`/dev/mtd3` SHA-256 `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9`）；`others` 中 `BootImageNum=0x00000000`。

## 刷机与恢复

### 原厂免拆无损升级路径

从原厂固件无损/免拆机升级（例如通过原厂 Web UI）的路径**仍在研究，尚未形成文档或验证结论**（本地 `port-sk-d743s/STOCK-TO-CUSTOM-UPGRADE.md` 研究笔记尚未完成）。不要假设原厂 Web 升级可以接受 OpenWrt 镜像，也不要直接使用 `siupgrade`。目前唯一确认可用的安装路径是下面的 UART/U-Boot/TFTP 流程。

### 已实机验证的安装流程（槽 0）

1. 连接串口（`115200 8N1`），断电重启，在 U-Boot 1 秒倒计时内发送 **CR** 进入无密码 `=>` 命令行。在原厂 U-Boot 中只在 RAM 里临时设置网络，**不要 `saveenv()`**：
   - `setenv ipaddr <设备IP>`、`setenv serverip <TFTP服务器IP>`、`setenv netmask 255.255.255.0`
2. 经 TFTP 把槽镜像加载到 RAM 并启动，不写 flash：
   - `tftp 0x44000000 immortalwrt-sanechips-generic-skyworth_sk-d743s-initramfs.uImage`
   - `bootm 0x440001e0`
   该 RAM 启动路径已用最终镜像和原厂 `kernel1` 槽镜像验证。
3. 在运行中的 Linux 环境（RAM 启动的 OpenWrt initramfs）里校验镜像，并确保已有完整原厂备份；确认 `kernel1`（`/dev/mtd3`）仍匹配原厂哈希。
4. 将校验过的槽镜像写入未激活的槽 0：
   - `mtd write <镜像> kernel0`
   - `mtd verify` 必须成功（当前镜像 MD5 `6176427541337293397e033080cd5953`）。
5. **只更新 `others` 的首个 128 KiB 块**：把 `BootImageNum=0x00000001` 的 8 位十六进制数字改为 `0x00000000`，其余字节全部保持不变；将该块写回 `others` 并回读确认。不要调用原厂 `siupgrade switchver`，不要触碰 `u-boot`、`kernel1`、`parameter_tags`、`wlan` 及其它校准/配置分区。
6. 重启。U-Boot 选择槽 0；首次切槽会自动执行 `saveenv` 擦写 `mtd1+0x180000` 处的单一 128 KiB env 块，请确保供电稳定。首次启动时 `/lib/preinit/81_sk_overlay` 会将空白的 `kernel0_data` 格式化为 UBI 并挂载 `/overlay`。

### 守卫式 sysupgrade（已实现但默认禁用）

`target/linux/sanechips/base-files/lib/upgrade/platform.sh` 实现 SK-D743S 守卫逻辑：MTD 布局检查（`kernel0`、`kernel0_data`、`kernel1`、`others`）、槽头/uImage CRC 校验、镜像 U-Boot 的当前槽/回退槽选择、只写非活动槽、写入后从 `/dev/mtdX` 完整回读校验，最后只更新 `others` 首 128 KiB 块中的 `BootImageNum`。

- 默认**锁定禁止刷写**：不存在 `/etc/sk-d743s/allow-sysupgrade` 时，`platform_check_image` 返回 `74`（不能用 `-F` 强制），`platform_do_upgrade` 拒绝执行且不写 flash。
- 若目标是原厂 `kernel1` 回退槽，还必须存在 `/etc/sk-d743s/allow-overwrite-stock`，否则即使总开关存在也会拒绝覆盖。
- 布局守卫已在真机上验证（`LAYOUT_OK`），但守卫式写入/切槽路径**尚未启用，也未在真机端到端执行**；当前槽 0 更新均通过上面的手动 `mtd` 流程完成。
- 即使打开守卫，也没有 bootcount/panic 回退；magic/CRC 坏时 U-Boot 只自动重试另一槽一次，内核挂起/panic 仍需串口恢复。

### 恢复

- **进入 U-Boot CLI**：串口 115200 8N1，在 1 秒倒计时内发送 CR；无密码。
- **不写 flash 的 RAM 启动**：`tftp 0x44000000 <槽镜像或槽1镜像>` 然后 `bootm 0x440001e0`（槽镜像自带 `+0x1e0` uImage）。恢复时也可把原厂 `kernel1` 读到 RAM 启动；U-Boot CLI 中已实测 `help mtddebug` 与只读的 `mtddebug read other`（未实测写命令语法）。
- **切回原厂槽 1**：把 `others` 首 128 KiB 块写回 `BootImageNum=0x00000001`（来自离线备份或用 `sk_slot.py others-set` 生成），或恢复整个 `others` 分区后复位；原厂 `kernel1` 分区仍然完整。
- **安全边界**：本移植从不写 `mtd1`/bootloader，也绝不能擦除它（损坏后需要外部 SPI NAND 编程器和离线备份）。U-Boot 环境为单个 128 KiB 块且无备份；首次 `saveenv` 期间避免掉电，并保留 `mtd1` 备份。不要用 `nand scrub`；不要使用带副作用的原厂升级工具（`siupgrade switchver`、`fw_flashing`）。

## 问题与未实现

- **GPON / OMCI / 激光**：ZX279128S GPON MAC/TM/NPP/PP/IDM、OMCI 及 GN25L95 BOB（I2C `0x51`，I2C 控制器驱动也缺失）均未实现。按策略关闭 GPON，光纤上行未使用，未做激光/TX arm 或 OLT 注册；当前只能通过 LAN4 作 WAN 路由。
- **原厂免拆无损升级**：尚未研究/验证完成；未完成的调研不能当作可用的刷机方法。
- **USB DWC2**：探测失败 `Bad value for GSNPSID: 0x00000000`（时钟/复位/PHY 待排查）。xHCI root hub 可注册，但未记录 USB 外设/U 盘测试。
- **LED 未持久化**：GPIO 映射已确认（2026-12-24），但 DTS/board.d 中尚无 `gpio-leds` 节点或默认触发器配置。只有 GPIO6/40/41/53 是已焊 LED；`phone`/`USB1`/`USB2` 为空焊盘，与 GPIO12/55/61 的精确对应未知。
- **按键**：4 个输入 GPIO 候选（49/62/15/21）功能/极性未确认；GPIO 驱动不支持中断，未来按键支持必须用轮询。
- **守卫式 sysupgrade 默认关闭**：默认不存在 `/etc/sk-d743s/allow-sysupgrade`；覆盖原厂 `kernel1` 还需 `/etc/sk-d743s/allow-overwrite-stock`。没有双槽 OpenWrt A/B 或 bootcount/健康回退，内核挂起/panic 只能通过串口手工恢复。
- **安全默认值**：root 密码默认空（OpenWrt 默认），默认 Wi-Fi AP（`ImmortalWrt`）为开放网络；`99-sk-wan-access` 有意在 WAN 侧开放 SSH/LuCI。部署前请设置 root 密码、启用 WPA2/3 并限制 WAN 管理访问。
- **VoIP/PBX 凭据**：真实 PBX 密码只保存在设备本地 `/etc/asterisk/pjsip-credentials.conf`（`root:asterisk 0640`，由 `/etc/asterisk/pjsip.conf` include），并由 `keep.d` 跨升级保留；仓库包内只安装占位文件，绝不能包含真实凭据。本地存在分机 1001 与 PBX 分机 2001；请修改本地默认凭据，外部 SIP trunk 另行配置。测试中 PBX 的 `*43` 功能立即返回 `BYE`（cause 16），因此未验证持续的 PBX 回声媒体；注册、Digest 鉴权、外呼 INVITE/ACK、PBX 呼入 `2001` 振铃、本地 600 Echo RTP（150/150 匹配）以及用户实体模拟话机 FXS 实测均通过。
- **其它未实现外设**：I2C 控制器、温度传感器和看门狗仍为 disabled/无驱动；重启由 `syscon-reboot` 完成。
- **单机数据**：MAC/序列号（`parameter_tags` 等）、Wi-Fi 校准（`wlan`）、原厂配置（`usercfg`、`plugin_data`）及所有 SIP 凭据均属单机数据。备份、固件二进制和凭据不得进入本公开仓库。

## 参考

- 本地项目文档（工作区，位于本仓库之外）：
  - `port-sk-d743s/BACKUP-AND-IMAGE.md` — 原厂启动日志分析、MTD 布局、备份与安装设计
  - `port-sk-d743s/DRIVERS.md` — ZX279128S 驱动适配、DTS 与内核配置记录
  - `port-sk-d743s/SLOT-B-PRELIM.md` — 早期槽头与 U-Boot 证据
  - `port-sk-d743s/SLOT-B-SAFE-BOOT.md` — 槽格式、安全 A/B 分析与恢复
  - `port-sk-d743s/rea/REA-FINDINGS.md`、`port-sk-d743s/rea/CONSOLE-REA.md` — 逆向证据与控制台修复分析
  - `port-sk-d743s/PORT-PLAN.md` — 移植记录，含网络/UBI overlay、FXS/PBX 分机 2001 及 2026-12-24 LED 确认
  - `sk-d743s-port` — 当前构建树（`sk-d743s-port` 分支，提交至 `e3304ae`）；`sk-d743s-slotb` — 原型分支（`1b4e3d7`）
- [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) — ImmortalWrt fork 基线
- [OpenWrt PR #25469 — ZTE ZX279128S target/驱动](https://github.com/openwrt/openwrt/pull/25469) — ZX279128S 平台/时钟/GPIO/PCIe/SPI/以太网参考实现
- [Zlion-Y/zte-e2631-openwrt](https://github.com/Zlion-Y/zte-e2631-openwrt) — 同 SoC 参考移植与 6.12 回移记录
- [Zlion-Y/e2631-mainline-zx279128s](https://github.com/Zlion-Y/e2631-mainline-zx279128s) — 同 SoC 主线 bring-up 参考
- [Sirherobrine23/airoha_voip](https://github.com/Sirherobrine23/airoha_voip) — `kmod-sk-fxs` 复用的 `en75xx_voice` UAPI/字符设备核心
