# 创维 SK-D743S：手动刷机流程（不使用一键脚本）

[English](MANUAL.md) · 简体中文 · [一键刷机](FLASHING.zh-CN.md)

> 这是**另一套手动命令流程**，不使用一键脚本 `tools/flash-sk-d743s.py`。原理、分区布局、手动命令、PBX 恢复、回退与排错都在本文。  
> 只想一条命令刷完请看 **[FLASHING.zh-CN.md](FLASHING.zh-CN.md)**。

## 0. 先读：风险与不可逆点

1. **必须有完整原厂分区备份，且已复制到主机离线保存。**  
   至少包含 `u-boot`、`kernel0`、`kernel1`、`others`、`parameter_tags`、`wlan`、`usercfg`、`middleware` 以及尾部 `phoneapp`/`phoneapp1`/`osgi`/`osgi1`/`plugin_data`/`awifi`。没有可验证的备份不要继续。
2. **不要写原厂 `u-boot`（`mtd1`）和原厂 `parameter_tags`、`wlan`。**  
   本流程同样不写原厂槽 1（**原厂布局**中叫 `kernel1` / `mtd6`；刷入 6-MTD 后已合并进单一 `kernel` 分区，只有原始字节留在 `kernel+0x2000000`，不再是独立分区）和 `usercfg`/`middleware`。它只写：
   - 原厂 `kernel0`（槽 0，`/dev/mtd3`）前 `0xc20000` 字节（97 个 128 KiB 擦除块）；
   - `others` 首 128 KiB 块中的**一个字节**（偏移 22，`BootImageNum` 从 `1` 改为 `0`）；
   - 原厂尾部六个应用分区（共 164 MiB），用于成为新的 `rootfs_data`。
3. **原厂尾部六分区必须真正擦空为全 `0xff`。**  
   6-MTD OpenWrt 的 preinit 只在 `rootfs_data` 开头为全 `0xff` 时自动 `ubiformat`；若残留原厂 JFFS2 数据，会拒绝格式化并保持纯 RAM overlay。
4. **首次把 `BootImageNum` 从 1 切到 0，U-Boot 会自动执行一次 `saveenv`。**  
   它会擦写 `mtd1+0x180000` 处唯一的 128 KiB env 块（无备份副本）。保证供电稳定，期间不要断电。
5. **U-Boot 没有健康回退。**  
   只有槽头的 magic/CRC 或 uImage CRC 校验失败时，U-Boot 才会交换另一槽尝试一次；内核能加载但 panic/挂起**不会**自动回切，最后救援需要串口进入 U-Boot prompt + TFTP，或外部 SPI NAND 编程器。
6. **原厂 factory reset 会改写持久分区。**  
   实测原厂恢复默认会重写 `usercfg`/`plugin_data` 等 JFFS2 内容，并使 `parameter_tags`/`wlan` 的分区哈希变化（出厂 MAC 与 WiFi 校准内容仍保持有效）。因此备份必须在 factory reset 之前完成。
7. 不要使用原厂 `siupgrade switchver`、`fw_flashing` 或原厂 Web 固件升级包；它们有额外副作用（改写 `others` 多块、分区状态、配置清理等）。不要执行 `nand scrub`。

---

## 1. 目标布局

### 1.1 原厂分区（15 个 Linux MTD，擦除块 128 KiB）

| Linux MTD | 名称 | 物理偏移 | 大小 | 本流程操作 |
| ---: | --- | ---: | ---: | --- |
| mtd1 | `u-boot` | `0x00000000` | 2 MiB | **绝不写** |
| mtd3 | `kernel0`（槽 0） | `0x00200000` | 32 MiB | 擦写前 `0xc20000` 字节，写入 6-MTD 镜像 |
| mtd6 | `kernel1`（槽 1） | `0x02200000` | 32 MiB | 不写，原厂 `V1.1.0` 原始字节保留 |
| mtd7 | `others` | `0x04200000` | 6 MiB | 只擦写首 128 KiB 块，仅改偏移 22 一字节 |
| mtd2 | `parameter tags` | `0x04800000` | 4 MiB | **不写**（含出厂 MAC） |
| mtd5 | `usercfg` | `0x04c00000` | 8 MiB | 不写 |
| mtd4 | `middleware` | `0x05400000` | 4 MiB | 不写 |
| mtd8 | `wlan` | `0x05800000` | 4 MiB | **不写**（WiFi 校准） |
| mtd9 | `phoneapp` | `0x05c00000` | 2 MiB | 卸载后擦空 |
| mtd13 | `phoneapp1` | `0x05e00000` | 2 MiB | 卸载后擦空 |
| mtd10 | `osgi` | `0x06000000` | 30 MiB | 擦空 |
| mtd12 | `osgi1` | `0x07e00000` | 30 MiB | 卸载后擦空 |
| mtd11 | `plugin_data` | `0x09c00000` | 96 MiB | 卸载后擦空 |
| mtd14 | `awifi` | `0x0fc00000` | 4 MiB | 擦空 |

> 注意：原厂 `/proc/mtd` 的编号顺序不是物理地址顺序。`kernel0` 是 `/dev/mtd3`，`others` 是 `/dev/mtd7`；务必先执行下文的核对命令。

### 1.2 刷入后的 OpenWrt 6-MTD 布局（ImmortalWrt 25.12.2）

| Linux MTD | 名称 | 物理偏移 | 大小 | 说明 |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `u-boot` | `0x00000000` | 2 MiB | 只读，未改写 |
| mtd1 | `kernel` | `0x00200000` | 64 MiB | 合并原 `kernel0`+`kernel1`；槽 0 镜像在头部 `+0x1e0` |
| mtd2 | `others` | `0x04200000` | 6 MiB | `BootImageNum=0x00000000` |
| mtd3 | `parameter_tags` | `0x04800000` | 4 MiB | 只读，出厂 MAC/SN |
| mtd4 | `wlan` | `0x05800000` | 4 MiB | 只读，WiFi 校准源 |
| mtd5 | `rootfs_data` | `0x05c00000` | 164 MiB | UBI + UBIFS overlay（约 139.9 MiB 可用空间） |

- 原 `usercfg`+`middleware`（`0x04c00000..0x05800000`，12 MiB）成为未映射 gap：不定义分区、不暴露给 Linux，也不主动擦除。
- 6-MTD OpenWrt 中**不存在独立的 `kernel1` 分区**：只有一个 64 MiB `kernel` 分区。自定义固件的内核槽镜像就在该分区头部（当前约 12.7 MiB）；`+0x2000000` 处只是保留的原厂槽 1 原始字节，不参与当前自定义固件启动，也不是独立 Linux MTD。
- 槽镜像必须保持在 32 MiB 以内，否则才会覆盖 `kernel+0x2000000` 起保留的原厂槽 1 字节；常规刷写只覆盖 `kernel` 前部镜像有效长度，这不是“写 `kernel1` 分区”。

---

## 2. 准备工作

### 2.1 镜像与校验

本教程使用 6-MTD 槽镜像（从 `sk-d743s-port` 分支 commit `33ecce5` 构建的 initramfs 槽镜像）：

```text
文件名（本地任选）：sk-d743s-6mtd.uImage
大小：12,706,628 B（0xc1e344）
SHA-256：f792a0990d5734f7ae33ddb2484633375a6a3290e6f358fdda32e12a8156366c
Web/LuCI 升级包：sk-d743s-6mtd-sysupgrade.bin（22,886,681 B）
  SHA-256：f4ab7cc1d433812a134415c0ef6e9d3429a32036979dd762607bf88756c724ae
```

验证槽头/CRC：

```bash
python3 target/linux/sanechips/image/sk_slot.py check sk-d743s-6mtd.uImage
# 期望：
# OK: version=OWRT timestamp=20260906080336 total=0xc1e344 uimage=0xc1e164
#     uimage_crc=0xbcfa5a04 header_crc=0x18142452 load=0x48008000 entry=0x48008000
sha256sum sk-d743s-6mtd.uImage
```

生成按 128 KiB 擦除块对齐、尾部补 `0xff` 的刷写文件（必须与镜像逐字节一致，只补尾部）：

```bash
python3 - <<'PY'
from pathlib import Path
src = Path('sk-d743s-6mtd.uImage')
b = src.read_bytes()
assert len(b) == 12706628, len(b)
assert (len(b) % 16) == 12
pad = ((len(b) + 131071) // 131072) * 131072
out = b + b'\xff' * (pad - len(b))
Path('sk-d743s-6mtd-pad.bin').write_bytes(out)
print('image', len(b), 'padded', len(out), hex(len(out)))
PY
sha256sum sk-d743s-6mtd.uImage sk-d743s-6mtd-pad.bin
# 期望：
# f792a0990d5734f7ae33ddb2484633375a6a3290e6f358fdda32e12a8156366c  sk-d743s-6mtd.uImage
# 63acabae273278960507b09d605f577633a7193a9a17772633d75c594f9177f9  sk-d743s-6mtd-pad.bin
```

> 镜像二进制通过 [GitHub Releases](https://github.com/alkaid-ops/immortalwrt/releases/tag/sk-d743s-20261226) 分发：`sk-d743s-6mtd.uImage`（槽镜像）、`sk-d743s-6mtd-pad.bin`（已按 128 KiB 对齐补齐，可跳过上面的生成步骤但必须核对 SHA-256）、`sk-d743s-6mtd-sysupgrade.bin`（Web/LuCI 升级包）和 `SHA256SUMS`（`sha256sum -c SHA256SUMS`）。自行构建时请确保设备 profile 为 `skyworth_sk-d743s` 且源码包含 `33ecce5`（在 6-MTD/Web sysupgrade 基础上新增 FXS FSK Caller ID）。
> 说明：6-MTD 布局与 Web/LuCI sysupgrade 路径已于 2026-12-25 在上一构建 `1af4055` 上实机验证；当前 `33ecce5` 构建已于 2026-12-26 通过 SSH `/sbin/sysupgrade` 实机刷入并复验（6 MTD、`LAYOUT_OK`、`BootImageNum=0`、overlay/配置/PBX/FXS 保留），新增多标准 FSK Caller ID（Bell 202/V.23、MDMF/SDMF、after-ring/DT-AS/反极+DT-AS/RP-AS），飞利浦 HCD1888(31)TSD 话机已通过真实来电确认自动校时成功；V.23/SDMF 亦通过 PCM 回读逻辑验证。**槽镜像哈希不符则不要继续。**

### 2.2 主机、网络与供电

- 主机建议 Linux，具备 `python3`、`sha256sum`、`curl`、`ssh`、`telnet`（或 Python socket 脚本）、`tar`、HTTP 服务器。
- 用网线将主机接到 SK-D743S 的原厂 LAN 网口，主机默认通过 DHCP 获取同网段地址（`192.168.1.x/24`）。确认可达：

```bash
ping -c 1 192.168.1.1
curl -I --max-time 5 http://192.168.1.1/
```

若主机没有自动获取到地址，再在主机网卡上临时配置同网段静态地址（如 `192.168.1.132/24`）。

- 保证设备供电稳定。可选：连接 UART0（`115200 8N1`，3.3 V TTL）到 `/dev/ttyUSB0` 并记录串口日志，方便观察 U-Boot 与首次启动。本流程不依赖串口。
- 升级完成后 OpenWrt 的物理 LAN1–3 为 LAN（`192.168.1.1`），物理 LAN4 为 WAN DHCP 客户端；主机可改接 LAN 口或用 DHCP 侧地址访问（本次验证环境通过 WAN DHCP 得到 `192.168.31.110`）。

### 2.3 完整原厂备份（前置强制条件）

开始刷写前确认已完成并离线保存完整原厂备份（两份整片数据区 dump、OOB 原始 dump、全部分区 dump 更佳）。至少需要保留：

- 引导与槽：`mtd1`（u-boot）、`mtd3`（kernel0）、`mtd6`（kernel1）、`mtd7`（others）
- 设备身份/校准：`mtd2`（parameter tags）、`mtd8`（wlan）
- 配置/应用：`mtd4`（middleware）、`mtd5`（usercfg）、`mtd9`/`mtd13`/`mtd10`/`mtd12`/`mtd11`/`mtd14`

原厂完整备份是本流程失败时唯一可靠的回退依据。没有备份请立即停止，不要继续。

---

## 3. 获取原厂 root shell（原厂 Web → LAN Telnet）

### 3.1 原厂 Web 登录与管理员权限

原厂 Web 有两级权限：

- 设备背面标签上的普通用户账号登录后为 Right=2，只能访问普通用户页面，不能打开管理员 Telnet 配置页。
- 管理员（Right=1）才能访问 `/getpage.gch?pid=1002&nextpage=tele_sec_tserver_t.gch`。

**如果设备是原厂默认/已 factory reset 状态**：直接使用原厂默认超级管理员账号 `CMCCAdmin` 及其出厂默认口令登录（口令不写入本仓库；从设备标签/运营商默认信息或本地私有记录获取）。

**如果不知道管理员口令**：可在普通用户 Web 会话触发原厂恢复默认（**前提：已有完整备份；此操作会改写 `usercfg`/`plugin_data` 等分区**）：

```bash
BASE=http://192.168.1.1
# 先用标签普通用户账号登录（与下方管理员登录同样的 POST / 字段）
# ...
# 触发原厂 factory reset（普通用户会话可用；会立即重启）
curl -sS --max-time 8 -b /tmp/sk-user.cookies -c /tmp/sk-user.cookies \
  -X POST "$BASE/web/cmcc/gch/getpage.gch?pid=1002&nextpage=web/cmcc/gch/iot_advance_setting_t.gch" \
  --data-urlencode 'IF_ACTION=devrestoreR' --data-urlencode 'flag=2' -o /tmp/sk-reset.out
```

等待设备重启完成后再用默认管理员登录（不要提前请求，容易登录失败/锁定）。

管理员登录示例（新会话，失败 3 次可能锁定）：

```bash
BASE=http://192.168.1.1
B64=$(printf '%s' '<ADMIN_PASSWORD>' | base64 -w0)
curl -sS --max-time 5 -c /tmp/sk-admin.cookies -b /tmp/sk-admin.cookies \
  -X POST "$BASE/" \
  --data-urlencode 'action=login' \
  --data-urlencode 'username=<ADMIN_USER>' \
  --data-urlencode "logincode=$B64" \
  --data-urlencode 'Frm_Logintoken=0' \
  --data-urlencode 'ieversion=1' \
  --data-urlencode 'hidden=telnet' \
  -D /tmp/sk-admin.hdr -o /dev/null
```

### 3.2 开启 LAN Telnet（关闭 WAN Telnet）

```bash
BASE=http://192.168.1.1
TEL_URL="$BASE/getpage.gch?pid=1002&nextpage=tele_sec_tserver_t.gch"
curl -sS --max-time 6 -b /tmp/sk-admin.cookies -c /tmp/sk-admin.cookies "$TEL_URL" -o /tmp/tele.html
TOKEN=$(grep -oE 'var session_token = "[^"]+"' /tmp/tele.html | head -1 | sed 's/.*"\(.*\)"/\1/')
echo "token=$TOKEN"

curl -sS --max-time 8 -b /tmp/sk-admin.cookies -c /tmp/sk-admin.cookies \
  -X POST "$TEL_URL" \
  --data-urlencode "_SESSION_TOKEN=$TOKEN" \
  --data-urlencode 'TS_Enable=1' \
  --data-urlencode 'Wan_Enable=0' \
  --data-urlencode 'Lan_Enable=1' \
  --data-urlencode 'TS_UName=root' \
  --data-urlencode 'TS_UPwd=<TELNET_PASSWORD>' \
  --data-urlencode 'IF_ACTION=apply' \
  -o /tmp/tele-set.out
grep -oE "Transfer_meaning\('(IF_ERRORSTR|TS_Enable|Wan_Enable|Lan_Enable)','[^']*'" /tmp/tele-set.out | tail -10
timeout 2 bash -c 'echo >/dev/tcp/192.168.1.1/23' && echo 'port 23 open'
```

- 必须看到 `IF_ERRORSTR='SUCC'`、`TS_Enable='1'`、`Lan_Enable='1'`，且 TCP 23 端口开放。
- 若出现“页面已过期”，重新 GET 该页面获取新的 `session_token` 后再提交，不要复用旧 token。
- `<TELNET_PASSWORD>` 是你在 Web 表单设置的 Telnet 口令；部分原厂固件可能由平台动态口令覆盖（见下）。

### 3.3 Telnet 登录并提权到 root

```bash
telnet 192.168.1.1
```

```text
Login: root
Password: <TELNET_PASSWORD 或平台动态口令>
~ $ id
uid=108(csp) gid=110(csp) ...
~ $ su
Password: <原厂 root/su 口令>
/ # id
uid=0(root) gid=0(root) ...
```

- 原厂 `telnetd` 启动的 shell 为普通 `csp` 用户（`uid=108`），必须用 `su` 提权到 `uid=0(root)` 才能写 NAND。
- 实测原厂 `sky_pm_get_telnet_dynamic_password()` 可能覆盖 Web 中配置的静态口令，登录时以设备实际动态口令为准；相关口令请保存在本地私有记录，不要写入公开仓库。连续输错会触发 30 秒~3 分钟锁定，不要反复盲试。
- `su` 口令为原厂控制台 root 口令（出厂默认值，不写入本仓库；可在本地私有记录中查得）。如果失败，不要连续重试超过 2 次。

以下所有命令都在 `/ #`（root shell）中执行。

---

## 4. 上传 6-MTD 镜像并核对原厂环境

### 4.1 启动主机 HTTP 服务并传输镜像

在主机镜像所在目录启动 HTTP 服务（若 8000 已被占用，改用 8010）：

```bash
python3 -m http.server 8010 --bind 0.0.0.0 --directory /path/to/image
```

在设备 root shell：

```sh
rm -f /tmp/sk-slot-6mtd-pad.bin
wget -q -O /tmp/sk-slot-6mtd-pad.bin http://192.168.1.132:8010/sk-d743s-6mtd-pad.bin
ls -l /tmp/sk-slot-6mtd-pad.bin
sha256sum /tmp/sk-slot-6mtd-pad.bin
df -h /tmp
```

期望：

- 大小 `12713984` 字节
- SHA-256 `63acabae273278960507b09d605f577633a7193a9a17772633d75c594f9177f9`
- `/tmp`（tmpfs，约 80 MiB）剩余空间足够；后续及时删除回读临时文件。

> 注意：原厂 wget 即使成功也可能打印 `G.content_len=...`；不要只看 `-q` 是否报错，务必核对大小与 SHA-256。

### 4.2 只读核对原厂分区和镜像位置

```sh
cat /proc/mtd
mtd_debug info /dev/mtd3
mtd_debug info /dev/mtd7
mtd_debug read /dev/mtd3 0 64 /tmp/k0-head.bin
od -An -tx1 -v /tmp/k0-head.bin
mtd_debug read /dev/mtd7 0 64 /tmp/others-head.bin
od -An -tx1 -v /tmp/others-head.bin
rm -f /tmp/k0-head.bin
```

确认：

- `/dev/mtd3` 名称为 `kernel0`，大小 32 MiB；开头 16 字节是槽头 magic：
  `99 99 99 99 44 44 44 44 55 55 55 55 aa aa aa aa`
- `/dev/mtd7` 名称为 `others`；首部 ASCII 以 `BootImageNum=0x00000001,...` 开头。
- `/proc/mtd` 中原厂分区名/大小应与第 1 节一致。若设备布局不同，立即停止。

---

## 5. 写入槽 0（原厂 `kernel0`，`/dev/mtd3`）

只擦写镜像覆盖的 `0xc20000` 字节（97 个 128 KiB 块），不要擦整个 32 MiB 槽：

```sh
mtd_debug erase /dev/mtd3 0 0xc20000
# 期望输出：Erased 12416 kB from address 0x00000000 in flash

mtd_debug read /dev/mtd3 0 16 /tmp/k0blank.bin
od -An -tx1 -v /tmp/k0blank.bin
# 期望：16 个 ff

nandwrite -p -s 0 /dev/mtd3 /tmp/sk-slot-6mtd-pad.bin
# 期望输出：Writing at 0x00000000 ... 一直到 Writing at 0x00c20000，且无错误

mtd_debug read /dev/mtd3 0 12713984 /tmp/k0-rb.bin
sha256sum /tmp/k0-rb.bin
# 必须为：63acabae273278960507b09d605f577633a7193a9a17772633d75c594f9177f9

mtd_debug read /dev/mtd3 0 64 /tmp/k0-head2.bin
od -An -tx1 -v /tmp/k0-head2.bin
# 期望：槽头 magic + 偏移 0x24 处出现 "OWRT"（4f 57 52 54）

rm -f /tmp/k0-rb.bin /tmp/k0blank.bin /tmp/k0-head2.bin
```

- **回读哈希不一致时绝不能继续修改 `others`。**此时 `BootImageNum` 仍为 1，原厂 `kernel1`（mtd6）未动，重启仍会进入原厂固件；可重新擦写 `mtd3` 或从备份恢复后再试。

---

## 6. 卸载并擦除原厂尾部六分区（新 `rootfs_data`）

原厂运行中以下分区被挂载，必须先卸载/停止写入者，否则 JFFS2 的后台 GC/回写会在擦除后重新写入数据，导致 6-MTD 首次启动无法自动格式化：

| 路径 | 对应原厂设备 | 分区 |
| --- | --- | --- |
| `/usr/local/upgrade_module` | `/dev/mtdblock13` | phoneapp1 |
| `/usr/local/osgi` | `/dev/mtdblock12` | osgi1（ro） |
| `/usr/data` | `/dev/mtdblock11` | plugin_data（rw） |

```sh
umount /usr/local/upgrade_module
# /usr/data 可能被 java 进程占用；先找出占用者再结束它
ps | grep -e java -e osgi -e jffs2
ls -l /proc/[0-9]*/fd/* 2>/dev/null | grep -e /usr/data -e /usr/local/osgi
kill -9 <JAVA_PID>
sleep 1
umount /usr/data
umount /usr/local/osgi

# 确认这三个挂载已消失，且 mtd11/12/13 的 jffs2_gcd 线程已退出
mount | grep -e /usr/data -e /usr/local/osgi -e upgrade_module
ps | grep jffs2
```

> 只卸载这三个尾部分区挂载；**不要卸载/改动** `/tagparam`（parameter tags）、`/userconfig`（usercfg）、`/wlan` 等保留挂载。

擦除六个分区（顺序不限）：

```sh
mtd_debug erase /dev/mtd9  0 0x00200000 && echo OK9    # phoneapp     2 MiB
mtd_debug erase /dev/mtd13 0 0x00200000 && echo OK13   # phoneapp1    2 MiB
mtd_debug erase /dev/mtd10 0 0x01e00000 && echo OK10   # osgi        30 MiB
mtd_debug erase /dev/mtd12 0 0x01e00000 && echo OK12   # osgi1       30 MiB
mtd_debug erase /dev/mtd11 0 0x06000000 && echo OK11   # plugin_data 96 MiB
mtd_debug erase /dev/mtd14 0 0x00400000 && echo OK14   # awifi        4 MiB
```

回读校验全部为 `0xff`（每 2 MiB 计算一次 SHA-256，全 `0xff` 的 2,097,152 字节 SHA-256 为 `4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5`）：

```sh
EXP=4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5
check_blank() {
  dev="$1"; size="$2"; i=0; bad=0
  while [ $((i * 2097152)) -lt "$size" ]; do
    off=$((i * 2097152))
    mtd_debug read "$dev" "$off" 2097152 /tmp/c.bin >/dev/null 2>&1 || bad=1
    h=$(sha256sum /tmp/c.bin); h=${h%% *}
    [ "$h" = "$EXP" ] || { echo "BAD $dev $off $h"; bad=1; }
    i=$((i + 1))
  done
  echo "CHECK $dev bad=$bad"
}
check_blank /dev/mtd9 2097152
check_blank /dev/mtd13 2097152
check_blank /dev/mtd10 31457280
check_blank /dev/mtd12 31457280
check_blank /dev/mtd11 100663296
check_blank /dev/mtd14 4194304
rm -f /tmp/c.bin
```

全部必须显示 `bad=0`。再确认 `rootfs_data` 起点（`/dev/mtd9` 开头）为全 `ff`：

```sh
mtd_debug read /dev/mtd9 0 16 /tmp/rfs-head.bin
od -An -tx1 -v /tmp/rfs-head.bin
rm -f /tmp/rfs-head.bin
```

---

## 7. 修改 `others` 的 `BootImageNum`（单字节）并重启

### 7.1 读取原块，生成仅偏移 22 改变的新文件

```sh
mtd_debug read /dev/mtd7 0 131072 /tmp/others-128k.orig
md5sum /tmp/others-128k.orig

# 原厂 BusyBox 没有 dd，用 busybox head/tail 精确拼接：
busybox head -c 22 /tmp/others-128k.orig > /tmp/others-128k.new
printf '0' >> /tmp/others-128k.new
busybox tail -c +24 /tmp/others-128k.orig >> /tmp/others-128k.new

wc -c /tmp/others-128k.new            # 必须 131072
od -An -tx1 -v -j 0 -N 32 /tmp/others-128k.new
# 期望：42 6f 6f 74 49 6d 61 67 65 4e 75 6d 3d 30 78 30
#       30 30 30 30 30 30 30 2c 44 6f 77 6e 6c 6f 61 64
# 即 BootImageNum=0x00000000,...

# 确认除偏移 22 外逐字节不变
busybox head -c 22 /tmp/others-128k.orig | sha256sum
busybox head -c 22 /tmp/others-128k.new  | sha256sum
busybox tail -c +24 /tmp/others-128k.orig | sha256sum
busybox tail -c +24 /tmp/others-128k.new  | sha256sum
md5sum /tmp/others-128k.new
```

期望：

- 前 22 字节和后 131050 字节的 SHA-256 分别一致。
- 在本次原厂默认状态下：原块 MD5 为 `74afd67f74bf5c5cbf29c670244cfa99`，修改后为 `81db26119478cc9d73ace9c3223e654e`。其他设备/状态下只需保证**只有偏移 22 从 `0x31('1')` 变为 `0x30('0')`**，其余字节不变。

### 7.2 写回 `others` 首块并回读校验

```sh
mtd_debug erase /dev/mtd7 0 0x20000
nandwrite -p -s 0 /dev/mtd7 /tmp/others-128k.new

mtd_debug read /dev/mtd7 0 131072 /tmp/others-rb.bin
md5sum /tmp/others-rb.bin /tmp/others-128k.new      # 两者必须一致
od -An -tx1 -v -j 0 -N 32 /tmp/others-rb.bin        # BootImageNum=0x00000000
rm -f /tmp/others-rb.bin
```

确认 `BootImageNum=0x00000000` 且回读 MD5 与 `/tmp/others-128k.new` 一致后：

```sh
sync
reboot
```

- 若回读 MD5 不一致，**不要重启**；重写或恢复原块后再验证。
- 重启后 U-Boot 会从槽 0 启动，并自动执行一次 `saveenv` 到 `mtd1+0x180000` 的 128 KiB env 块。保持供电稳定。

---

## 8. 首次启动与刷机后验证

### 8.1 串口期望输出（可选，但强烈建议保留日志）

```text
BootImageNum=0x00000000,0
select=0x0
...
search->result[select].entry=2001e0
## Booting kernel from Legacy Image at 440001e0 ...
   Image Name:   ARM ImmortalWrt Linux-6.12.103
   Verifying Checksum ... OK
Saving Environment to NAND...
Erasing 0x180000 - 0x1a0000:[Done]
Writing to Nand:[Done]
...
Starting kernel ...
```

首次启动内核日志应出现：

```text
ubi0: attached mtd5 (name "rootfs_data", size 164 MiB)
ubi0: good PEBs: 1312, bad PEBs: 0, corrupted PEBs: 0
UBIFS (ubi0:0): mounted UBI device 0, volume 0, name "rootfs_data"
mount_root: switching to ubifs overlay
```

如果没有串口，等待设备启动完成，从 OpenWrt WAN DHCP 地址或 LAN 口访问。本次实验环境地址为 `192.168.31.110`（主机应移除临时 `192.168.1.132/24` 或改接相应网络）。

### 8.2 通过 SSH 验证（OpenWrt 默认 root 空口令）

```sh
ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@<OPENWRT_IP>
```

进入后检查：

```sh
cat /proc/mtd
for i in 0 1 2 3 4 5; do
  echo -n "mtd$i "
  cat /sys/class/mtd/mtd$i/name /sys/class/mtd/mtd$i/offset \
      /sys/class/mtd/mtd$i/size /sys/class/mtd/mtd$i/erasesize | tr '\n' ' '
  echo
done

. /lib/functions.sh
. /lib/upgrade/platform.sh
skd_layout_check && echo LAYOUT_OK || echo LAYOUT_BAD

head -c 40 /dev/mtd2 | hexdump -C
sha256sum /dev/mtd0
dd if=/dev/mtd1 bs=1M skip=32 count=32 2>/dev/null | sha256sum
hexdump -C -n 4 /dev/mtd5
mount | grep -e overlay -e ubi
df -h /overlay
```

期望结果：

- `/proc/mtd` 恰好 6 个分区：`u-boot`、`kernel`、`others`、`parameter_tags`、`wlan`、`rootfs_data`。
- 偏移/大小：
  - `kernel` offset=2097152, size=67108864
  - `others` offset=69206016, size=6291456
  - `rootfs_data` offset=96468992, size=171966464
- `skd_layout_check` 输出 `LAYOUT_OK`（注意必须先 source `/lib/functions.sh`，否则会因缺少 `find_mtd_index` 误报 `LAYOUT_BAD`）。
- `others` 首部 `BootImageNum=0x00000000`。
- `/dev/mtd0` SHA-256 = `6a81ca600e8c9aae516f89eff234f63054c60f4c06e41c9de544b6f73aa48055`（原厂 u-boot 未写）。
- `/dev/mtd1` 的 `+32 MiB` 起 32 MiB 切片 SHA-256 = `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9`（原厂 kernel1 字节保留）。
- `/dev/mtd5` 开头 `55 42 49 23`（`UBI#`）；`/dev/ubi0_0` 挂载 `/overlay`（139.9 MiB，约 135 MiB 可用）。

其他检查：

```sh
# 验证 MAC 与标签一致、WiFi 接口已创建
ip -o link | head -20
iw dev 2>/dev/null | head -30

# 若保留/恢复了 VoIP 配置（见第 9 节）
asterisk -rx 'pjsip show registrations'
asterisk -rx 'en75xx show lines'
```

首次登录后请立刻设置 root 密码、修改默认开放 WiFi，并评估 WAN 管理访问策略（`99-sk-wan-access` 默认会开放 WAN 侧 SSH/LuCI）。

---

### 8.3 Web/LuCI 升级（已实机验证）

`platform.sh` 检查 `kernel` 64 MiB、`others`、`rootfs_data` 几何与 128 KiB 擦除块；校验槽头 magic/长度/CRC 与 uImage CRC，要求镜像 ≤32 MiB；从 sysupgrade tar 提取 `kernel` 写入单个 `kernel` 分区，NAND 回读校验；`BootImageNum` 已为 0 时不重写 `others`；`rootfs_data` overlay/配置保留。

- **Web/LuCI 升级已实机验证（2026-12-25，`1af4055` 构建）**：LuCI 上传 `sk-d743s-6mtd-sysupgrade.bin` 到 `/tmp/firmware.bin`，`sysupgrade --test` 与 `system.validate_firmware_image` 通过（`valid:true`、`allow_backup:true`），经 LuCI RPC 执行 `/sbin/sysupgrade /tmp/firmware.bin` 成功。串口输出 `SK-D743S: writing single kernel partition (12700516 bytes)`、`kernel written and verified; BootImageNum=0`；重启后 overlay 标记、Asterisk 配置哈希、PBX 2001、FXS、`LAYOUT_OK` 保持正常。入口：LuCI「系统 → 备份/升级固件」，默认勾选保留设置。
- **当前镜像升级验证（2026-12-26，`33ecce5` 构建）**：`/sbin/sysupgrade --test` 通过后执行 `/sbin/sysupgrade /tmp/firmware.bin`，串口输出 `SK-D743S: writing single kernel partition (12706628 bytes)`、`kernel written and verified; BootImageNum=0`；重启后 `LAYOUT_OK`、6 MTD、overlay/配置哈希/PBX 2001/FXS 保持，`/rom` 模块与运行版本一致；并已实机确认飞利浦话机自动校时成功。
- 无 `allow-sysupgrade` 锁；单 `kernel` 布局无 A/B/bootcount 回退。

---

## 9. 可选：恢复已有 OpenWrt overlay / PBX/FXS 配置

如果设备此前运行过 OpenWrt 并备份了旧 `/overlay`（包含 `/etc/asterisk/*`、`/etc/config/*`、固件校准/EEPROM 等），在 **6-MTD 新系统首次启动后**可以恢复：

1. 确认旧 overlay 备份 tar 的顶层是 `upper/`（`tar tf overlay.tar | head`）；**不要覆盖新系统已生成的 `uci-defaults` / `rc.d` 白化项**（旧 tar 中 BusyBox 可能把白化 char 设备存成特殊 hardlink）。建议在主机先过滤，只保留 `upper/etc/asterisk`、`upper/etc/config`、`upper/etc/dropbear`、`upper/etc/init.d`、`upper/lib/firmware` 等路径。
2. 传到设备后以 root 解包到 `/overlay`（tar 内含 `upper/` 前缀时）：

```sh
tar -xf - -C /overlay < /path/overlay-filtered.tar
sync
reboot
```

3. 重启后验证：
   - `/etc/asterisk/pjsip.conf`、`extensions.conf`、`pjsip-credentials.conf` 存在且哈希与旧配置一致；
   - `pjsip-credentials.conf` 权限为 `root:asterisk 0640`（`/etc/init.d/sk-d743s-voip` 会修正）；
   - `/etc/init.d/sk-d743s-voip enabled`；`/etc/rc.d/S99asterisk` 被白化禁用（只保留 `sk-d743s-voip` 管理 Asterisk）；
   - 防火墙 WAN zone 允许访问（`uci get firewall.@zone[1].input` 为 `ACCEPT`）或已配置 PBX/RTP 放行规则；
   - `asterisk -rx 'pjsip show registrations'` 显示 `reg-2001 ... Registered`；
   - `asterisk -rx 'en75xx show lines'` 显示 `/dev/en75xx-fxs0 Si3218x ... idle` 且 overruns/underruns/dma errors 为 0。

PBX 真实密码只保存在设备本地 `/etc/asterisk/pjsip-credentials.conf`，不要复制到仓库或公开日志。

---

## 10. 回退 / 恢复原厂

- **在修改 `others` 之前失败**：`BootImageNum` 仍为 1，U-Boot 仍从原厂 `kernel1`（槽 1）启动；重启应回到原厂系统。可以重新擦写槽 0 或从备份恢复 `mtd3`。
- **修改 `others` 之后槽 0 无法启动**：U-Boot 仅在槽 0 的槽头/uImage CRC 无效时会自动尝试槽 1；若内核加载后 panic/挂起，需要串口救援：
  1. 串口 `/dev/ttyUSB0` 115200 8N1，重启并在 U-Boot 1 秒倒计时内发送 CR（`0x0d`）进入无密码 `=>` prompt。
  2. 在 U-Boot 中临时设置 IP/TFTP 服务器，可通过 TFTP 启动 RAM initramfs 或恢复 helper 镜像（不要随意 `saveenv`；`mtd1` env 单副本）。
  3. 用本地保存的原厂完整备份逐分区写回（在临时 helper/原厂布局环境中写回 `kernel0`、`kernel1`、`others`、`usercfg`、`middleware`、`phoneapp`、`phoneapp1`、`osgi`、`osgi1`、`plugin_data`、`awifi`），恢复 `others` 的 `BootImageNum=0x00000001`，回读校验后重启。
- 原厂恢复 helper 镜像与完整分区备份不随本仓库分发，见本地私有 `port-sk-d743s/PORT-PLAN.md`、`logs/flash/13*`、`14*`。
- **只把 `BootImageNum` 改回 1 不足以完整恢复原厂**：它会让 U-Boot 选中仍保留在槽 1 的原厂 `kernel1` 原始字节，但原厂尾部应用/数据分区已被擦除并成为 `rootfs_data`，需要同时写回备份的数据分区。
- `platform.sh` 的 6-MTD sysupgrade/Web 升级已实机验证；单 `kernel` 布局无 OpenWrt A/B 或健康回退，更新需谨慎。

---

## 11. 常见问题与排错

| 现象 | 原因 / 处理 |
| --- | --- |
| `/sbin/flash_eraseall` 报 `flash_erase: not found` | 原厂脚本只是转发到不存在的 `flash_erase`；改用 `mtd_debug erase <dev> <offset> <len>`。 |
| 原厂 shell 没有 `dd` | 原厂 BusyBox 未编入 `dd`；用 `mtd_debug read/write`、`od`、`busybox head/tail` 完成读写和拼接。 |
| `nandwrite` 输出很多 `Writing at 0x...` | 正常，它按擦除块打印写入进度；最后应到 `0x00c20000` 且无错误。 |
| `umount /usr/data` 报 busy | 原厂 java（OSGi）打开 `/usr/data` 下文件；先 `kill -9` 该 java 进程再 umount，并确认 `jffs2_gcd_mtd11/12/13` 已退出。 |
| 首次启动 OpenWrt 停在 RAM-only / overlay 未挂载 | `rootfs_data` 首块不是全 `0xff` 或不是 UBI（preinit 日志 `neither blank nor UBI`）；说明尾部未擦干净或仍有 JFFS2 回写，需回到原厂/恢复环境重新擦除尾部六分区。 |
| `skd_layout_check` 返回 `LAYOUT_BAD` 但 `/proc/mtd` 看起来正确 | 独立执行时未 source `/lib/functions.sh`，缺少 `find_mtd_index`；用 `. /lib/functions.sh; . /lib/upgrade/platform.sh; skd_layout_check`。 |
| Web 开 Telnet 返回页面过期 | 重新 GET 页面取最新 `_SESSION_TOKEN`；确保用管理员（Right=1）会话；端口 23 需要用 `/dev/tcp` 或 `nc` 实测。 |
| Telnet 静态口令登录失败 | 平台动态口令可能覆盖 `TS_UPwd`；使用设备实际动态口令（观测方式见本地私有记录），避免连续错误锁定。 |
| 上传镜像失败或大小不对 | 检查主机防火墙/端口（8010 是否被占用）、URL 路径；设备 `wget` 后用 `ls -l` 与 `sha256sum` 双重确认。 |
| factory reset 后 `parameter_tags`/`wlan` 哈希和旧备份不同 | 原厂系统把二者作为 JFFS2 rw 挂载，恢复默认会重写文件系统元数据/内容；核验出厂 MAC 偏移 `0x3c18b2` 与 WiFi EEPROM 仍有效。原始备份保留在本地私有目录。 |
| 6-MTD 后 root 密码空、WiFi 开放 | 这是镜像默认值；立即设置 root 密码、启用 WPA2/3 并检查 `99-sk-wan-access` 的 WAN 管理访问策略。 |

---

## 12. 附录：分区与校验值速查

- 6-MTD 槽镜像：`sk-d743s-6mtd.uImage`，12,706,628 B，SHA-256 `f792a0990d5734f7ae33ddb2484633375a6a3290e6f358fdda32e12a8156366c`
- 槽镜像填充至 `0xc20000`（12,713,984 B）：SHA-256 `63acabae273278960507b09d605f577633a7193a9a17772633d75c594f9177f9`
- Web/LuCI sysupgrade 包：`sk-d743s-6mtd-sysupgrade.bin`，22,886,681 B，SHA-256 `f4ab7cc1d433812a134415c0ef6e9d3429a32036979dd762607bf88756c724ae`
- 原厂 U-Boot：`/dev/mtd0`（6-MTD 下），SHA-256 `6a81ca600e8c9aae516f89eff234f63054c60f4c06e41c9de544b6f73aa48055`
- 原厂 `kernel1` 原始字节切片（合并 `kernel` 分区 `+0x2000000`，32 MiB）：SHA-256 `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9`
- 全 `0xff` 的 2 MiB 块 SHA-256：`4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5`
- 本流程验证日志（本地私有库，不在本仓库）：`port-sk-d743s/logs/flash/15-stock-to-custom-upgrade.log`、`15b-stock-to-custom-serial-boot.log`、`16`–`18`；研究与记录见 `port-sk-d743s/STOCK-TO-CUSTOM-UPGRADE.md`、`port-sk-d743s/PORT-PLAN.md`。

参考：

- [设备概览](README.zh-CN.md)
- 本地私有项目文档（不在本仓库）：`port-sk-d743s/BACKUP-AND-IMAGE.md`、`PORT-PLAN.md`、`STOCK-TO-CUSTOM-UPGRADE.md`、`logs/flash/`
