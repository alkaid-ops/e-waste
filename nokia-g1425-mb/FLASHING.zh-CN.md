# Nokia G-1425-MB 一键刷机

[English](FLASHING.md) · 简体中文 · [设备说明](README.zh-CN.md) · [手动流程、原理与恢复](README.zh-CN.md#刷机与恢复)

本教程用于把 **原厂 Web 固件（stock A）** 的 Nokia G-1425-MB 一次性刷成 **OpenWrt / ImmortalWrt 25.12 单 A 布局**。刷机通过原厂 Web 升级接口 `/mobile_up.cgi` 上传 HDR3 中转包完成，无需拆机或 UART。

> 仅适用于 Nokia G-1425-MB（主板 `3FE 49990 AAAA`）。同系列 G-1425G-B 等其他型号的分区、镜像格式和安装器均不通用。

## 前置条件

1. 网线接设备原厂 LAN1–LAN3 口，主机通过 DHCP 获取原厂网段 `192.168.1.x/24` 地址；设备供电稳定，刷机期间不要断电。若原厂 IP 不是 `192.168.1.1`，用 `--stock-ip` 指定（主机仍需与设备同 `/24`）。
2. **已有完整原厂 NAND 分区备份并离线保存**。单 A 中转包会覆盖原厂 A/B 两个槽并移除原厂回退；建议同时准备好 J431 UART 恢复手段（见 [README.zh-CN.md](README.zh-CN.md#uart--ram-u-boot-恢复)）。
3. 从 [GitHub Releases `g1425mb-20261226`](https://github.com/alkaid-ops/immortalwrt/releases/tag/g1425mb-20261226) 下载中转包（或让脚本自动下载）并核对 SHA-256：

   ```bash
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/g1425mb-20261226/g1425mb-stock-to-single-a.bin
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/g1425mb-20261226/SHA256SUMS
   sha256sum -c SHA256SUMS --ignore-missing
   sha256sum g1425mb-stock-to-single-a.bin
   # 期望：8b58e41243eb1bf9632610419cbcee84c092c5f735eca9fb7351297751a5c87f（16,016,633 B）
   ```
4. 知道原厂 Web 管理员口令（默认用户名 `user`；口令见设备背面标签或你的设置。忘记口令需先原厂恢复默认，且务必先做完整备份）。

## 一条命令

在 `e-waste` 仓库根目录运行：

```bash
python3 nokia-g1425-mb/tools/flash-g1425mb.py
```

或在 `nokia-g1425-mb/` 目录内运行：

```bash
python3 tools/flash-g1425mb.py
```

只校验中转包并查看刷机计划、**不接触设备**：

```bash
python3 nokia-g1425-mb/tools/flash-g1425mb.py --dry-run
```

本地已有中转包时可加 `--package /path/g1425mb-stock-to-single-a.bin`；脚本也会在当前目录/仓库目录自动查找 `g1425mb-stock-to-single-a.bin`，找不到时从上述 GitHub Release 下载（`--no-download` 可禁止联网下载）。其他参数见 `--help`。

脚本流程与安全限制：

- 先校验中转包大小 `< 17 MiB`、SHA-256，以及 HDR3/CRC、嵌入工具（静态 MIPS 助手、single-A `meta.env`、恢复后的安装镜像头 CRC）结构；校验失败直接退出。
- 自动检测主机在 `192.168.1.x/24` 的地址；**不改主机网络、不用 `sudo`**。
- 交互提示一次原厂 Web 管理员口令（不回显、不保存）。复用原厂 Web 协议：`GET /` 取本次启动生成的 RSA 公钥 → `POST /login.cgi` 用 AES-CBC + RSA 加密登录获取 `sid`/`lsid` → `GET /mobile_up.cgi` 取 `csrf_token`。
- 先做只读预检：确认原厂登录页与 RSA 公钥、登录成功、`/mobile_up.cgi` 升级页与 `csrf_token`、设备当前为原厂固件、包大小 `< 17 MiB`；随后打印会覆盖原厂 A/B 两槽并保留 bootloader/BMT/BBT/`bosa`/`ri`/`config`/`wifi_cal` 的计划提示。
- 5 秒倒计时可按 **Ctrl+C** 中止（中止时尚未上传/写入）。之后按 multipart 顺序先发 `csrf_token` 字段、再发文件字段上传到 `/mobile_up.cgi`。
- 工具**不会写入** u-boot/bootloader、BMT/BBT、`parameter_tags`、`wlan`，也不自动执行任何 UART/TFTP 操作；不保存任何凭据。

> **验证状态**：原厂 Web 手动上传路径已于 2026-12-21 在实机验证通过，可重启进入 OpenWrt 单 A。当前 `g1425mb-20261226` Release 中转包由最新镜像生成并通过离线 SHA-256/结构校验；**本一键脚本尚未在原厂状态实机端到端运行验证**，首次使用时请全程观察串口或确认设备启动状态。

## 刷机后验证

上传完成后设备会执行静态助手、写入并自动重启。保持供电等待约 1–2 分钟，OpenWrt 默认 LAN 为 `192.168.1.1`（LuCI/SSH root 空密码，首次登录后请设置密码；LAN4 为 WAN DHCP）：

```sh
ssh root@192.168.1.1
cat /proc/mtd
. /lib/functions.sh; . /lib/upgrade/platform.sh; single_a_layout && echo LAYOUT_OK
df -h /overlay /data
```

`/proc/mtd` 应出现 `kernel_a`、`ubi_a`、`openwrt_data`；首次启动会自动格式化并挂载 `/data`。之后可通过 LuCI「系统 → 备份/升级固件」或 SSH `sysupgrade` 上传同一 Release 的 `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-sysupgrade.bin` 升级（保留配置与 `/data`）。

## Release 附件（`g1425mb-20261226`）

| 文件 | 用途 | 大小 | SHA-256 |
| --- | --- | ---: | --- |
| `g1425mb-stock-to-single-a.bin` | 原厂 Web 升级中转包（一键脚本/手动上传用） | 16,016,633 B | `8b58e41243eb1bf9632610419cbcee84c092c5f735eca9fb7351297751a5c87f` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-sysupgrade.bin` | 刷入后 LuCI/SSH sysupgrade 升级 | 13,773,117 B | `4218f78c83da419217b7b6bf591a0ae1f765898b514c22197e94f721c4d16b80` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-slot_a_install.bin` | 单 A 完整安装镜像（UART/RAM U-Boot 恢复/手动安装） | 15,990,784 B | `60858ec92fd90dfa45aefff4f68426bcec760c1bb060fca2e19783eee08027a7` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-ubi.bin` | 单 A UBI 镜像 | 11,665,408 B | `471f7921d9f48a53126bf0ed3d1d8e1fb91251a4d77803be6fccd554fd1af7c7` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-kernel.bin` | 单 A 内核 HDR3 镜像 | 3,430,158 B | `e6b4ecb674d7133535757060e09c4590ad7423b3fb15936ddc2e320e6163fc15` |
| `SHA256SUMS` | 校验清单（`sha256sum -c SHA256SUMS --ignore-missing`） | 640 B | — |

## 手动流程与恢复

不使用脚本的手动上传步骤、原理、UART + RAM U-Boot 恢复及注意事项见 **[README.zh-CN.md](README.zh-CN.md#刷机与恢复)**。
