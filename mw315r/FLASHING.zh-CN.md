# 水星 MW315R v3.0 一键刷机

[English](FLASHING.md) · 简体中文 · [设备说明](README.zh-CN.md)

本教程用于把原厂 Web 固件的水星 **MW315R v3.0** 一次性刷成 eCos 固件。原厂 MW315R 使用 **1 MiB GigaDevice GD25Q08B** Flash；本项目也支持硬件改装为 **8 MiB Winbond W25Q64BV** Flash 的设备。工具会读取 SPI Flash JEDEC ID 并自动选择对应布局。工具利用原厂 Web 栈溢出路径（`advanced pc -set time:...`）和 TFTP 第二阶段：先完整读取并上传原厂 Flash，校验备份并保存到私有目录，之后才写入 chainloader（仅 8 MiB）、校准和 eCos 固件，并逐字节读回校验。

> 仅适用于 MW315R v3.0，开始前请核对主板和 Flash。8 MiB 布局已在改装 8 MiB Flash 的实机验证；面向原厂 1 MiB Flash 的 1 MiB 路径已完成构建和主机测试，但**尚未在 1 MiB 实机运行**。保持供电稳定，**备份、擦除和写入期间严禁断电**。

## 前置条件

1. 用网线把电脑**直连** MW315R 网口。原厂 LAN 默认地址为 `192.168.1.1`，给电脑配置 `192.168.1.0/24` 地址（静态，例如 `192.168.1.132/24`，或由原厂设备 DHCP 分配）。直连可避免与家用网络产生 DHCP 冲突；可用 `--router`、`--server-ip` 覆盖默认值。stage1 payload 不接受含 `00`、`09`、`20`、`2d` 字节的主机地址；如果工具报该错误，请换用其它地址（例如 `192.168.1.132`）。
2. 确认原厂 Web 可访问 `http://192.168.1.1/`，并知道原厂 Web 管理员密码。如果设备处于出厂默认密码状态，工具会通过原厂 `code=10` 流程把 Web 密码设置为命令行提供的密码。密码只会在本机内存中使用一次（`--password`、环境变量 `MW315R_STOCK_PASSWORD` 或交互输入），不会保存。
3. 工具需要 UDP 69 端口运行 TFTP 服务。以 root 运行即可直接绑定；否则需要 Docker，工具会自动用 `--net=host` 启动临时 `python:3-alpine` 容器。请先停止占用 UDP 69 的服务。
4. 预留约 30 MiB 临时空间，以及保存 8 MiB 私有备份的空间。可选：准备 3.3 V TTL 串口（57600 8N1）恢复手段；本文未登记串口引脚位置。
5. 如果当前目录或 `mw315r/` 中已有发布资产，工具会自动使用并校验；否则自动从 GitHub Releases 下载到当前目录。也可以提前下载（可选）：

   ```bash
   cd mw315r
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/eCos_MW315R_3.6.49.img
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/eCos_MW315R-1M_3.6.49.img
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/mw315r-chainloader-128k-20270101.img
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/SHA256SUMS.txt
   sha256sum -c SHA256SUMS.txt
   cd ..
   ```

   | 文件 | 用途 | 大小 | SHA-256 |
   | --- | --- | ---: | --- |
   | `eCos_MW315R_3.6.49.img` | 改装 8 MiB Flash 的 8 MiB 布局固件（镜像名 `zxrouter-MW315R`） | 890,192 B | `e788a6eac8088251205f1eb8ac574fcc29ed32d352a0f6c92c87ca662b5a6c23` |
   | `eCos_MW315R-1M_3.6.49.img` | 原厂 1 MiB Flash 的 1 MiB 布局固件（镜像名 `zxrouter-MW315R-1M`） | 889,976 B | `e821657980715088c0be5ea674f9aaa6f1dc1876c4987d81893852bc945f907c` |
   | `mw315r-chainloader-128k-20270101.img` | 8 MiB 布局 chainloader | 131,136 B | `f856470ab5e9b8ab1110bf12999703ff6425228708dbd658efc429dce3686e1a` |
   | `SHA256SUMS.txt` | 校验清单 | 284 B | — |

   自动下载或按默认文件名找到的资产会按上表大小和 SHA-256 校验；通过 `--chainloader` / `--firmware` 显式传入的自定义镜像则校验 uImage 格式、大小和板名。

## 一条命令

在 `e-waste` 仓库根目录运行：

```bash
python3 mw315r/tools/oneclick_flash.py
```

或在 `mw315r/` 目录内运行：

```bash
python3 tools/oneclick_flash.py
```

工具会询问原厂 Web 密码并登录（如果原厂处于出厂默认密码状态，登录时会先设置 Web 密码），随后在启动 TFTP 和发送 stage1 payload 前让用户确认。脚本化运行：

```bash
MW315R_STOCK_PASSWORD='<原厂 Web 密码>' python3 mw315r/tools/oneclick_flash.py --yes
```

常用参数：`--router 192.168.1.1`、`--server-ip 192.168.1.132`、`--backup-dir /path/private-backup`、`--firmware /path/image.img`、`--chainloader /path/chainloader.img`、`--flash-timeout 180`、`--docker-image python:3-alpine`、`--keep-work`。完整列表见 `--help`。

工具流程：

1. 探测原厂 MW315R Web 并登录（若处于出厂默认密码状态，先通过原厂 `code=10` 设置密码）。
2. 发送 stage1 payload（`advanced pc -set time:...`）；stage2 读取 SPI Flash JEDEC ID，通过 TFTP 上传完整原厂 Flash：8 MiB W25Q64BV（`ef 40 17`）为 `bk0.bin..bk7.bin` 加 `bkdone.bin`，1 MiB GD25Q08B（`c8 40 14`）为一个分块；随后复位。
3. 在写入任何数据前校验完整备份：长度、`0xd000` 处 `IMG0`、`0xfa000` 处 `SDMP-CONFIG`、U-Boot 区与原厂固件区 SHA-256、PROFILE LAN MAC、非空 RADIO 扇区；生成本机校准镜像（8 MiB 为 64 KiB，1 MiB 为 4 KiB），以 700/600 权限保存私有备份和 `manifest.json`，等待原厂 Web 恢复。
4. 解析对应布局的固件（8 MiB 还需要 chainloader），启动第二阶段：stage2 通过 TFTP 获取文件，用原厂底层 SPI 函数擦除、写入并逐字节读回校验，上传 `fldone.bin`（`FLOK`）后复位进入 eCos。
   - 8 MiB：chainloader 写 `0xd000`，64 KiB 校准写 `0x40000`，eCos 写 `0x50000`；配置与备份扇区擦除。
   - 1 MiB：eCos 直接写 `0xd000`（U-Boot 直接启动），4 KiB 校准写 `0xfa000`；配置与备份扇区擦除。
5. 私有备份默认保存在 `e-waste` 仓库目录外的 `backup-mw315r-<时间>`（可用 `--backup-dir` 指定），包含 `mw315r-full-8mb.bin` 或 `mw315r-full-1mb.bin`、`mw315r-stock-restore.bin`（995,328 B，原厂 `0xd000–0x100000`）、`mw315r-calibration-standard.bin`（64 KiB 或 4 KiB）和 `manifest.json`。**请离线私有保存**；它包含本机 MAC/校准数据，也是恢复原厂所必需的。

如果工具在备份完成后、刷写前停止，原厂设备已正常重启且备份已保存；排查原因后重新运行即可，或按下文恢复原厂。如果刷写过程中停止，不要断电，按恢复步骤处理。

## 刷机后验证

设备复位进入 eCos。默认纯 AP 配置不运行 DHCP 服务器：把直连电脑设为静态 `192.168.11.10/24`（无网关），或连接默认 AP `MW315R-AP`（WPA2-PSK `88888888`）；没有上游 DHCP 租约时也需把客户端设为 `192.168.11.0/24` 静态地址。然后访问 `http://192.168.11.1/`（支持 mDNS 的客户端可用 `http://extender.local/`）。

```bash
curl -s http://192.168.11.1/device_state.html
curl -s http://192.168.11.1/wifi_state.html
```

预期：`board` 为 `MW315R`（改装 8 MiB Flash）或 `MW315R-1M`（原厂 1 MiB Flash），`mode` 为 `ap`，`ssid` 为 `MW315R-AP`，`device_security` 为 `wpa2`，`fw_total` 为 `7,995,392`（8 MiB）或 `946,176`（1 MiB），`fw_used` 与镜像大小一致（890,192 或 889,976）。状态灯启动时 1 Hz 慢闪，启动完成常亮；长按 Reset 5 秒进入 2 Hz 快闪提示。Web 管理员默认用户 `admin`、空密码，Wi-Fi 默认密钥 `88888888`：**请立即修改两者**（并在启用 Telnet 或把 Web 暴露到隔离 LAN 之外前设置管理员密码）。

## 恢复

- **恢复原厂固件**：在私有备份目录中用 TFTP 服务提供 `mw315r-stock-restore.bin`（例如 eCos 仓库的 `_misc/tools/tftpd.py`）。进入原厂 U-Boot 菜单 2，设置电脑/TFTP 服务器地址（实测环境为 `192.168.1.10`）和设备地址（`192.168.1.2`），把 995,328 B 文件写入 `0xd000–0x100000`。写入期间不要断电，完成后启动原厂 VxWorks。改装 8 MiB Flash 与原厂 1 MiB Flash 的原厂固件布局都位于前 1 MiB，所以同一个恢复文件对两者都适用。
- **从原厂重新安装 eCos**：恢复原厂后重新运行一键刷机工具（会先重新做一次完整备份）。
- **仅 8 MiB chainloader 恢复**：若原厂 U-Boot 仍可用，可通过 U-Boot 菜单 2 + TFTP 把 `mw315r-chainloader-128k-20270101.img` 写入 `0xd000`；chainloader 会从 `0x50000` 加载 eCos uImage。
- **U-Boot 损坏 / 整片恢复**：使用私有完整 Flash 备份（`mw315r-full-8mb.bin` / `mw315r-full-1mb.bin`）和外部 SPI Flash 编程器恢复；不要擦除 U-Boot 区。
- **不要**尝试从公开资产恢复原厂：公开资产不包含每台设备的原厂固件、校准和 MAC 数据。

## 验证状态

- **8 MiB 端到端（2027-01-01，改装 8 MiB Flash 实机）**：从原厂出厂默认密码状态开始，工具完成 8 MiB 完整备份校验（`ef 40 17`）、保存私有备份、写入 chainloader/校准/eCos 并逐字节读回，启动 eCos 后在 `192.168.11.1` 正常访问；并已实测通过 U-Boot 菜单 2 恢复原厂、再次一键刷回 eCos。状态灯启动慢闪/就绪常亮/Reset 快闪已实现在刷入的固件中，预期状态见[设备说明](README.zh-CN.md#led-与按键)。e-waste 中的工具在已验证核心流程上增加了带 SHA-256 校验的发布资产自动下载和英文提示；stage1/stage2 payload 与已验证版本相同。
- **1 MiB（原厂 1 MiB Flash）**：构建、主机测试、备份布局解析和 4 KiB 校准生成已在主机侧通过；尚未刷入任何未改装的 1 MiB 实机，按硬件未验证对待。
- **未验证**：Wi-Fi 关联/吞吐、长时间稳定性，以及非 `192.168.1.1` 的原厂 LAN 地址（需配合 `--router`/`--server-ip`）。
