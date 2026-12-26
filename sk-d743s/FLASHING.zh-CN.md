# 创维 SK-D743S 一键刷机

[English](FLASHING.md) · 简体中文 · [手动流程（另一套方法）](MANUAL.zh-CN.md)

## 前置条件

1. 网线接设备原厂 LAN 口，主机通过 DHCP 获取原厂网段 `192.168.1.x/24` 地址；设备供电稳定。
2. 已有完整原厂分区备份。
3. 从 [GitHub Releases](https://github.com/alkaid-ops/immortalwrt/releases/tag/sk-d743s-20261226) 下载 `sk-d743s-6mtd.uImage` 放到当前目录（或用 `SK_IMAGE=/path/...` 指定）：

   ```bash
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/sk-d743s-20261226/sk-d743s-6mtd.uImage
   sha256sum sk-d743s-6mtd.uImage
   # 期望：f792a0990d5734f7ae33ddb2484633375a6a3290e6f358fdda32e12a8156366c
   ```
4. 知道原厂 Web 管理员口令（默认账号 `CMCCAdmin`；忘了先原厂恢复默认，务必先备份）。

## 一条命令

```bash
python3 sk-d743s/tools/flash-sk-d743s.py
```

只校验镜像、不碰设备：

```bash
python3 sk-d743s/tools/flash-sk-d743s.py --dry-run
```

脚本自动检测主机 IP，无需 `sudo`、不改主机网络；只提示输入一次管理员口令，然后开 LAN Telnet、刷写并重启；5 秒倒计时可按 Ctrl+C 中止。其他参数见 `--help`。

启动后验证：

```sh
ssh root@<OPENWRT_IP>
cat /proc/mtd
. /lib/functions.sh; . /lib/upgrade/platform.sh; skd_layout_check && echo LAYOUT_OK
head -c 40 /dev/mtd2 | hexdump -C
df -h /overlay
```

刷入后可在 LuCI「系统 → 备份/升级固件」上传同一 Releases 的 `sk-d743s-6mtd-sysupgrade.bin` 做 Web 升级（保留配置；单 `kernel` 无 A/B 回退）。

手动命令、原理、PBX 配置恢复、回退与排错见 **[MANUAL.zh-CN.md](MANUAL.zh-CN.md)**（另一套手动流程，不使用脚本）。
