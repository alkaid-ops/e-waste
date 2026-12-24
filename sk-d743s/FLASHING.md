# Skyworth SK-D743S: Complete Stock-to-6-MTD OpenWrt Flashing Guide

English · [简体中文](FLASHING.zh-CN.md)

This guide documents the flashing route **validated on hardware on 2026-12-24** for the Skyworth SK-D743S: from stock firmware V1.1.0 (factory-reset defaults) to ImmortalWrt 25.12.2 (Linux 6.12.103) with the OpenWrt-only 6-MTD layout, without disassembly and without requiring a UART console.

> This repository contains documentation only: no firmware binaries, stock backups, device MAC/serial numbers or credentials.  
> Only use this procedure on your own device; do not arm GPON laser/TX or register with an OLT.

## One-Shot Tool (Recommended)

### Prerequisites (then it is just one command)

1. Connect the host Ethernet port to a stock SK-D743S LAN port and keep device power stable. If the host has no `192.168.1.x/24` address, no problem: when run with `sudo`, the script adds a temporary `192.168.1.132/24` and removes it automatically at the end.
2. Have a **complete stock partition backup** stored offline on the host (do not flash without one).
3. Put the verified 6-MTD slot image in the current directory as `sk-d743s-6mtd.uImage` (no binary is distributed in this repository; alternatively use `SK_IMAGE=/path/...` or `--image`; an already 128 KiB-padded `sk-d743s-6mtd-pad.bin` is also accepted).
4. Know the stock Web admin password (default account `CMCCAdmin`; if lost, do the stock factory reset in Section 3.1 first, after a complete backup).

### One Command

From the repository root or any directory (the script searches the current directory, the script directory and its parent directories for the image):

```bash
sudo python3 sk-d743s/tools/flash-sk-d743s.py
```

Or from the `e-waste` repository root directly:

```bash
sudo ./sk-d743s/tools/flash-sk-d743s.py
```

The script automatically:

- Finds and validates the image slot header/CRC/SHA-256 (defaults to the published 6-MTD image hash)
- Temporarily adds a host `192.168.1.x/24` address (and removes it at the end)
- Logs in to stock Web (prompts once for the admin password, hidden input), derives the dynamic Telnet password with a static fallback, enables LAN Telnet, logs in over Telnet and `su`-es to root (uses the admin password for `su` by default)
- Read-only preflight of the stock 15-MTD layout, `kernel0` slot header and `others` `BootImageNum=1`
- Prints the plan and counts down 5 seconds (Ctrl+C aborts before any flash write; `--yes` skips the countdown), then uploads/verifies the image, writes slot 0 and verifies from NAND, unmounts/erases the six tail partitions with full `0xff` verification, changes only byte 22 of `others` and verifies, then `sync` and reboots

Optional flags/env: `--dry-run` (image validation only), `SK_ADMIN_PASSWORD` (non-interactive password), `--root-password`/`SK_ROOT_PASSWORD` (if `su` differs), `--telnet-password`/`SK_TELNET_PASSWORD` (if Telnet password is unusual), `--image`/`SK_IMAGE`, `--host-ip`/`--iface`, `--yes`. See `--help` for all options. The tool never stores credentials; it never writes `u-boot`, `parameter_tags`, `wlan`, `usercfg` or `middleware`, and never overwrites the preserved stock slot 1 bytes at merged `kernel` +0x2000000 (only the stock layout calls that `kernel1`; 6-MTD has no separate `kernel1` partition).

> The script packages the hardware-validated command sequence from this guide; start with `--dry-run` and make sure you have a complete stock backup before using it on a device.

## 0. Read First: Risks and Irreversible Steps

1. **Have a complete stock partition backup stored offline on your host.**  
   It must include at least `u-boot`, `kernel0`, `kernel1`, `others`, `parameter_tags`, `wlan`, `usercfg`, `middleware`, and the tail partitions `phoneapp`/`phoneapp1`/`osgi`/`osgi1`/`plugin_data`/`awifi`. Do not continue without a verified backup.
2. **Never write the stock `u-boot` (`mtd1`), `parameter_tags`, or `wlan`.**  
   This procedure also does not write stock slot 1 (called `kernel1` / `mtd6` in the **stock layout**; after upgrading it is merged into the single `kernel` partition and only its raw bytes remain at `kernel+0x2000000`, no longer a separate partition) or `usercfg`/`middleware`. It writes only:
   - the first `0xc20000` bytes (97 erase blocks of 128 KiB) of stock `kernel0` (slot 0, `/dev/mtd3`);
   - **one byte** in the first 128 KiB block of `others` (offset 22, `BootImageNum` from `1` to `0`);
   - the six stock tail application partitions (164 MiB total), which become the new `rootfs_data`.
3. **The six tail partitions must be truly erased to `0xff`.**  
   On first boot of 6-MTD OpenWrt, preinit only auto-runs `ubiformat` when the start of `rootfs_data` is all `0xff`. Residual stock JFFS2 data makes it refuse to format and stay in RAM-only mode.
4. **The first `BootImageNum` switch from 1 to 0 triggers an automatic U-Boot `saveenv`.**  
   It erases/writes the single 128 KiB env block at `mtd1+0x180000` (there is no backup copy). Keep power stable and do not interrupt it.
5. **U-Boot has no health fallback.**  
   It retries the other slot once only if the slot header magic/CRC or uImage CRC is invalid. If the kernel loads and then panics or hangs, it will **not** switch back automatically; recovery requires serial U-Boot prompt + TFTP or an external SPI NAND programmer.
6. **Stock factory reset rewrites persistent partitions.**  
   On this unit, resetting to stock defaults rewrote JFFS2 content in `usercfg`/`plugin_data` and changed the partition hashes of `parameter_tags`/`wlan` (the factory MAC and Wi-Fi calibration data remained valid). Make the backup before factory reset.
7. Do not use stock `siupgrade switchver`, `fw_flashing`, or a stock Web firmware upgrade package; they have extra side effects (rewriting multiple `others` blocks, partition status, config cleanup, etc.). Do not run `nand scrub`.

---

## 1. Target Layout

### 1.1 Stock Layout (15 Linux MTDs, 128 KiB erase blocks)

| Linux MTD | Name | Physical offset | Size | Action in this guide |
| ---: | --- | ---: | ---: | --- |
| mtd1 | `u-boot` | `0x00000000` | 2 MiB | **Never write** |
| mtd3 | `kernel0` (slot 0) | `0x00200000` | 32 MiB | Erase/write first `0xc20000` bytes with the 6-MTD image |
| mtd6 | `kernel1` (slot 1) | `0x02200000` | 32 MiB | Do not write; raw stock `V1.1.0` remains |
| mtd7 | `others` | `0x04200000` | 6 MiB | Erase/write first 128 KiB block; change only byte at offset 22 |
| mtd2 | `parameter tags` | `0x04800000` | 4 MiB | **Do not write** (factory MAC) |
| mtd5 | `usercfg` | `0x04c00000` | 8 MiB | Do not write |
| mtd4 | `middleware` | `0x05400000` | 4 MiB | Do not write |
| mtd8 | `wlan` | `0x05800000` | 4 MiB | **Do not write** (Wi-Fi calibration) |
| mtd9 | `phoneapp` | `0x05c00000` | 2 MiB | Unmount if needed, then erase |
| mtd13 | `phoneapp1` | `0x05e00000` | 2 MiB | Unmount, then erase |
| mtd10 | `osgi` | `0x06000000` | 30 MiB | Erase |
| mtd12 | `osgi1` | `0x07e00000` | 30 MiB | Unmount, then erase |
| mtd11 | `plugin_data` | `0x09c00000` | 96 MiB | Unmount, then erase |
| mtd14 | `awifi` | `0x0fc00000` | 4 MiB | Erase |

> Note: stock `/proc/mtd` numbering is not physical address order. `kernel0` is `/dev/mtd3` and `others` is `/dev/mtd7`; always run the verification commands below first.

### 1.2 Post-Flash OpenWrt 6-MTD Layout (ImmortalWrt 25.12.2)

| Linux MTD | Name | Physical offset | Size | Notes |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `u-boot` | `0x00000000` | 2 MiB | Read-only, never written |
| mtd1 | `kernel` | `0x00200000` | 64 MiB | Merged former `kernel0`+`kernel1`; slot 0 image at front `+0x1e0` |
| mtd2 | `others` | `0x04200000` | 6 MiB | `BootImageNum=0x00000000` |
| mtd3 | `parameter_tags` | `0x04800000` | 4 MiB | Read-only factory MAC/SN |
| mtd4 | `wlan` | `0x05800000` | 4 MiB | Read-only Wi-Fi calibration source |
| mtd5 | `rootfs_data` | `0x05c00000` | 164 MiB | UBI + UBIFS overlay (~139.9 MiB available) |

- The former `usercfg`+`middleware` (`0x04c00000..0x05800000`, 12 MiB) is an unmapped gap: no partition is defined, Linux cannot see it, and it is not actively erased.
- 6-MTD OpenWrt has **no separate `kernel1` partition**: there is only the 64 MiB `kernel` partition. The custom firmware kernel slot image sits at its front (currently ~12.7 MiB); `+0x2000000` only holds preserved raw bytes from stock slot 1, not part of the running custom firmware and not a separate Linux MTD.
- The slot image must stay within 32 MiB, otherwise it would overwrite the preserved stock slot 1 bytes at `kernel+0x2000000`. Normal writes only cover the valid image length at the front of `kernel`; this is not a "write to kernel1 partition" operation.

---

## 2. Preparation

### 2.1 Image and Checksums

This guide uses the verified 6-MTD slot image (initramfs slot image built from `sk-d743s-port` branch commit `09268ed`):

```text
Local filename: sk-d743s-6mtd.uImage
Size: 12,699,740 B (0xc1c85c)
SHA-256: 56cce36e8355bd8ee18aae72cf8f281c201bdff9f89ab1372ecaa7f190bf172a
```

Validate the slot header and CRC32s:

```bash
python3 target/linux/sanechips/image/sk_slot.py check sk-d743s-6mtd.uImage
# Expected:
# OK: version=OWRT timestamp=20260906080336 total=0xc1c85c uimage=0xc1c67c
#     uimage_crc=0xebbbe690 header_crc=0xf22eea13 load=0x48008000 entry=0x48008000
sha256sum sk-d743s-6mtd.uImage
```

Create the write file padded with trailing `0xff` to a 128 KiB erase-block boundary:

```bash
python3 - <<'PY'
from pathlib import Path
src = Path('sk-d743s-6mtd.uImage')
b = src.read_bytes()
assert len(b) == 12699740, len(b)
assert (len(b) % 16) == 12
pad = ((len(b) + 131071) // 131072) * 131072
out = b + b'\xff' * (pad - len(b))
Path('sk-d743s-6mtd-pad.bin').write_bytes(out)
print('image', len(b), 'padded', len(out), hex(len(out)))
PY
sha256sum sk-d743s-6mtd.uImage sk-d743s-6mtd-pad.bin
# Expected:
# 56cce36e8355bd8ee18aae72cf8f281c201bdff9f89ab1372ecaa7f190bf172a  sk-d743s-6mtd.uImage
# aed1bf2f388a5d5a179bae6770876b240cb4cabd48dcb2e346eb1e90d777400f  sk-d743s-6mtd-pad.bin
```

> This repository does not distribute firmware binaries. If you build it yourself, ensure the device profile is `skyworth_sk-d743s` and the source includes the 6-MTD/single-`kernel` changes from commit `09268ed`. **Do not continue if the image hash does not match.**

### 2.2 Host, Network and Power

- Linux host with `python3`, `sha256sum`, `curl`, `ssh`, `telnet` (or a Python socket script), `tar`, and an HTTP server.
- Connect the host Ethernet port to a stock SK-D743S LAN port and temporarily add a same-subnet address, for example:

```bash
sudo ip addr add 192.168.1.132/24 dev eth0
ip -4 addr show eth0
ping -c 1 192.168.1.1
curl -I --max-time 5 http://192.168.1.1/
```

- Ensure stable device power. Optional: connect UART0 (`115200 8N1`, 3.3 V TTL) to `/dev/ttyUSB0` and capture logs to watch U-Boot and first boot. This procedure does not require serial.
- After flashing, OpenWrt physical LAN1–3 are LAN (`192.168.1.1`) and physical LAN4 is a WAN DHCP client; connect via a LAN port or the DHCP network (in the validated lab setup, the device received `192.168.31.110` via WAN DHCP).

### 2.3 Complete Stock Backup (Mandatory Prerequisite)

Before flashing, confirm a complete stock backup exists and is stored offline (two full data-area dumps, an OOB-inclusive raw dump, and all per-partition dumps are ideal). At minimum keep:

- Boot/slots: `mtd1` (u-boot), `mtd3` (kernel0), `mtd6` (kernel1), `mtd7` (others)
- Identity/calibration: `mtd2` (parameter tags), `mtd8` (wlan)
- Config/apps: `mtd4` (middleware), `mtd5` (usercfg), `mtd9`/`mtd13`/`mtd10`/`mtd12`/`mtd11`/`mtd14`

The full stock backup is the only reliable rollback basis if this procedure fails. Stop now if you do not have one.

---

## 3. Getting a Stock Root Shell (Stock Web → LAN Telnet)

### 3.1 Stock Web Login and Admin Rights

Stock Web has two privilege levels:

- The regular user account printed on the device label logs in with Right=2 and cannot open the administrator Telnet configuration page.
- Only an administrator (Right=1) can access `/getpage.gch?pid=1002&nextpage=tele_sec_tserver_t.gch`.

**If the device is at stock defaults / just factory-reset**: log in with the default super-administrator account `CMCCAdmin` and its factory-default password (the password is intentionally not included in this repository; use the device label/carrier defaults or your private notes).

**If the admin password is unknown**: you can trigger a stock factory reset from a regular-user Web session (**only after a complete backup; this rewrites `usercfg`/`plugin_data` etc.**):

```bash
BASE=http://192.168.1.1
# First log in with the label's regular user account (same POST / fields as below)
# ...
# Trigger stock factory reset (available to a regular-user session; the unit reboots)
curl -sS --max-time 8 -b /tmp/sk-user.cookies -c /tmp/sk-user.cookies \
  -X POST "$BASE/web/cmcc/gch/getpage.gch?pid=1002&nextpage=web/cmcc/gch/iot_advance_setting_t.gch" \
  --data-urlencode 'IF_ACTION=devrestoreR' --data-urlencode 'flag=2' -o /tmp/sk-reset.out
```

Wait for the reboot to finish before logging in with the default administrator (early login attempts may fail or trigger a lockout).

Administrator login example (fresh cookie jar; 3 failures may lock the account):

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

### 3.2 Enable LAN Telnet (Disable WAN Telnet)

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

- You must see `IF_ERRORSTR='SUCC'`, `TS_Enable='1'`, `Lan_Enable='1'`, and TCP port 23 open.
- If the response says the page expired, re-GET the page for a fresh `session_token` and resubmit; do not reuse the stale token.
- `<TELNET_PASSWORD>` is the Telnet password set in the Web form; some stock firmware overrides it with a platform dynamic password (see below).

### 3.3 Telnet Login and Escalation to root

```bash
telnet 192.168.1.1
```

```text
Login: root
Password: <TELNET_PASSWORD or platform dynamic password>
~ $ id
uid=108(csp) gid=110(csp) ...
~ $ su
Password: <stock root/su password>
/ # id
uid=0(root) gid=0(root) ...
```

- The shell started by stock `telnetd` runs as the unprivileged `csp` user (`uid=108`); you must use `su` to obtain `uid=0(root)` before writing NAND.
- On this unit `sky_pm_get_telnet_dynamic_password()` may override the static Web `TS_UPwd`; use the actual dynamic password from the device/private notes. Do not put credentials in public repositories. Repeated failures trigger a 30-second to 3-minute lockout; do not guess blindly.
- The `su` password is the stock console root password (factory default; kept out of this repository and recorded in private notes). Do not retry more than twice if it fails.

All commands below run in the `/ #` root shell.

---

## 4. Upload the 6-MTD Image and Check the Stock Environment

### 4.1 Start a Host HTTP Server and Fetch the Image

Start an HTTP server in the image directory on the host (use 8010 if 8000 is occupied):

```bash
python3 -m http.server 8010 --bind 0.0.0.0 --directory /path/to/image
```

In the device root shell:

```sh
rm -f /tmp/sk-slot-6mtd-pad.bin
wget -q -O /tmp/sk-slot-6mtd-pad.bin http://192.168.1.132:8010/sk-d743s-6mtd-pad.bin
ls -l /tmp/sk-slot-6mtd-pad.bin
sha256sum /tmp/sk-slot-6mtd-pad.bin
df -h /tmp
```

Expected:

- Size `12713984` bytes
- SHA-256 `aed1bf2f388a5d5a179bae6770876b240cb4cabd48dcb2e346eb1e90d777400f`
- `/tmp` (tmpfs, ~80 MiB) has enough free space; remove temporary read-back files promptly.

> The stock wget may print `G.content_len=...` even on success. Always verify both size and SHA-256.

### 4.2 Read-Only Check of Stock Partitions and Image Location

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

Confirm:

- `/dev/mtd3` is named `kernel0`, size 32 MiB; its first 16 bytes are the slot magic:
  `99 99 99 99 44 44 44 44 55 55 55 55 aa aa aa aa`
- `/dev/mtd7` is named `others`; its start is ASCII `BootImageNum=0x00000001,...`.
- The names/sizes in `/proc/mtd` match Section 1. Stop immediately if the layout differs.

---

## 5. Write Slot 0 (Stock `kernel0`, `/dev/mtd3`)

Erase/write only the `0xc20000` bytes covered by the image (97 blocks of 128 KiB); do not erase the whole 32 MiB slot:

```sh
mtd_debug erase /dev/mtd3 0 0xc20000
# Expected: Erased 12416 kB from address 0x00000000 in flash

mtd_debug read /dev/mtd3 0 16 /tmp/k0blank.bin
od -An -tx1 -v /tmp/k0blank.bin
# Expected: sixteen ff bytes

nandwrite -p -s 0 /dev/mtd3 /tmp/sk-slot-6mtd-pad.bin
# Expected: Writing at 0x00000000 ... through Writing at 0x00c20000, no error

mtd_debug read /dev/mtd3 0 12713984 /tmp/k0-rb.bin
sha256sum /tmp/k0-rb.bin
# Must equal: aed1bf2f388a5d5a179bae6770876b240cb4cabd48dcb2e346eb1e90d777400f

mtd_debug read /dev/mtd3 0 64 /tmp/k0-head2.bin
od -An -tx1 -v /tmp/k0-head2.bin
# Expected: slot magic + "OWRT" (4f 57 52 54) at offset 0x24

rm -f /tmp/k0-rb.bin /tmp/k0blank.bin /tmp/k0-head2.bin
```

- **If the read-back hash mismatches, do not touch `others`.** At this point `BootImageNum` is still 1 and stock `kernel1` (mtd6) is untouched, so a reboot still boots stock. Retry erasing/writing `mtd3`, or restore it from backup.

---

## 6. Unmount and Erase the Six Stock Tail Partitions (New `rootfs_data`)

On stock, the following partitions are mounted and must be unmounted/stopped first; otherwise JFFS2 garbage collection/writeback can dirty blocks after erase and prevent the first 6-MTD boot from auto-formatting:

| Path | Stock device | Partition |
| --- | --- | --- |
| `/usr/local/upgrade_module` | `/dev/mtdblock13` | phoneapp1 |
| `/usr/local/osgi` | `/dev/mtdblock12` | osgi1 (ro) |
| `/usr/data` | `/dev/mtdblock11` | plugin_data (rw) |

```sh
umount /usr/local/upgrade_module
# /usr/data may be held by java; find the holder and kill it first
ps | grep -e java -e osgi -e jffs2
ls -l /proc/[0-9]*/fd/* 2>/dev/null | grep -e /usr/data -e /usr/local/osgi
kill -9 <JAVA_PID>
sleep 1
umount /usr/data
umount /usr/local/osgi

# Confirm the three mounts are gone and mtd11/12/13 jffs2_gcd threads exited
mount | grep -e /usr/data -e /usr/local/osgi -e upgrade_module
ps | grep jffs2
```

> Only unmount these three tail mounts; **do not unmount/modify** preserved mounts such as `/tagparam` (parameter tags), `/userconfig` (usercfg), `/wlan`.

Erase the six partitions (any order):

```sh
mtd_debug erase /dev/mtd9  0 0x00200000 && echo OK9    # phoneapp     2 MiB
mtd_debug erase /dev/mtd13 0 0x00200000 && echo OK13   # phoneapp1    2 MiB
mtd_debug erase /dev/mtd10 0 0x01e00000 && echo OK10   # osgi        30 MiB
mtd_debug erase /dev/mtd12 0 0x01e00000 && echo OK12   # osgi1       30 MiB
mtd_debug erase /dev/mtd11 0 0x06000000 && echo OK11   # plugin_data 96 MiB
mtd_debug erase /dev/mtd14 0 0x00400000 && echo OK14   # awifi        4 MiB
```

Verify everything is `0xff` (SHA-256 of 2,097,152 bytes of `0xff` is `4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5`):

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

Every line must report `bad=0`. Then confirm the start of `rootfs_data` (`/dev/mtd9` start) is all `ff`:

```sh
mtd_debug read /dev/mtd9 0 16 /tmp/rfs-head.bin
od -An -tx1 -v /tmp/rfs-head.bin
rm -f /tmp/rfs-head.bin
```

---

## 7. Change `BootImageNum` in `others` (One Byte) and Reboot

### 7.1 Read the Original Block and Create the Modified File

```sh
mtd_debug read /dev/mtd7 0 131072 /tmp/others-128k.orig
md5sum /tmp/others-128k.orig

# Stock BusyBox has no dd; use busybox head/tail to splice exactly:
busybox head -c 22 /tmp/others-128k.orig > /tmp/others-128k.new
printf '0' >> /tmp/others-128k.new
busybox tail -c +24 /tmp/others-128k.orig >> /tmp/others-128k.new

wc -c /tmp/others-128k.new            # must be 131072
od -An -tx1 -v -j 0 -N 32 /tmp/others-128k.new
# Expected: 42 6f 6f 74 49 6d 61 67 65 4e 75 6d 3d 30 78 30
#           30 30 30 30 30 30 30 2c 44 6f 77 6e 6c 6f 61 64
# i.e. BootImageNum=0x00000000,...

# Verify every byte except offset 22 is unchanged
busybox head -c 22 /tmp/others-128k.orig | sha256sum
busybox head -c 22 /tmp/others-128k.new  | sha256sum
busybox tail -c +24 /tmp/others-128k.orig | sha256sum
busybox tail -c +24 /tmp/others-128k.new  | sha256sum
md5sum /tmp/others-128k.new
```

Expected:

- The SHA-256 of the first 22 bytes and the last 131050 bytes must match pairwise.
- In this unit's stock default state, the original block MD5 was `74afd67f74bf5c5cbf29c670244cfa99` and the modified file MD5 was `81db26119478cc9d73ace9c3223e654e`. On other states/devices, only require that **only offset 22 changes from `0x31('1')` to `0x30('0')`** and every other byte stays the same.

### 7.2 Write Back the First Block of `others` and Verify

```sh
mtd_debug erase /dev/mtd7 0 0x20000
nandwrite -p -s 0 /dev/mtd7 /tmp/others-128k.new

mtd_debug read /dev/mtd7 0 131072 /tmp/others-rb.bin
md5sum /tmp/others-rb.bin /tmp/others-128k.new      # must match
od -An -tx1 -v -j 0 -N 32 /tmp/others-rb.bin        # BootImageNum=0x00000000
rm -f /tmp/others-rb.bin
```

After confirming `BootImageNum=0x00000000` and that the read-back MD5 matches `/tmp/others-128k.new`:

```sh
sync
reboot
```

- If the read-back MD5 mismatches, **do not reboot**; rewrite or restore the original block and reverify.
- On reboot U-Boot boots from slot 0 and automatically runs one `saveenv` into the single 128 KiB env block at `mtd1+0x180000`. Keep power stable.

---

## 8. First Boot and Post-Flash Verification

### 8.1 Expected Serial Output (Optional, but Recommended)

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

Expected kernel log during first boot:

```text
ubi0: attached mtd5 (name "rootfs_data", size 164 MiB)
ubi0: good PEBs: 1312, bad PEBs: 0, corrupted PEBs: 0
UBIFS (ubi0:0): mounted UBI device 0, volume 0, name "rootfs_data"
mount_root: switching to ubifs overlay
```

Without serial, wait for boot and access the device via its OpenWrt WAN DHCP address or a LAN port. In the validated lab setup this was `192.168.31.110` (remove the temporary host `192.168.1.132/24` or connect to the appropriate network).

### 8.2 Verification over SSH (OpenWrt Default: Empty root Password)

```sh
ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@<OPENWRT_IP>
```

Then run:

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

Expected:

- `/proc/mtd` has exactly 6 partitions: `u-boot`, `kernel`, `others`, `parameter_tags`, `wlan`, `rootfs_data`.
- Offsets/sizes:
  - `kernel` offset=2097152, size=67108864
  - `others` offset=69206016, size=6291456
  - `rootfs_data` offset=96468992, size=171966464
- `skd_layout_check` prints `LAYOUT_OK` (you must source `/lib/functions.sh` first; otherwise it falsely reports `LAYOUT_BAD` because `find_mtd_index` is missing).
- `others` starts with `BootImageNum=0x00000000`.
- `/dev/mtd0` SHA-256 = `6a81ca600e8c9aae516f89eff234f63054c60f4c06e41c9de544b6f73aa48055` (stock u-boot untouched).
- The 32 MiB slice of `/dev/mtd1` starting at `+32 MiB` has SHA-256 `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9` (stock kernel1 bytes preserved).
- `/dev/mtd5` starts with `55 42 49 23` (`UBI#`); `/dev/ubi0_0` is mounted at `/overlay` (139.9 MiB, ~135 MiB free).

Additional checks:

```sh
# Verify MAC matches the label and Wi-Fi interfaces exist
ip -o link | head -20
iw dev 2>/dev/null | head -30

# If VoIP config was restored (see Section 9)
asterisk -rx 'pjsip show registrations'
asterisk -rx 'en75xx show lines'
```

After first login, immediately set a root password, secure the default open Wi-Fi APs, and review WAN management exposure (`99-sk-wan-access` exposes SSH/LuCI on WAN by default in this image).

---

## 9. Optional: Restore an Existing OpenWrt Overlay / PBX/FXS Config

If the device previously ran OpenWrt and you backed up its old `/overlay` (containing `/etc/asterisk/*`, `/etc/config/*`, firmware calibration/EEPROM files, etc.), restore it **after the first boot of the new 6-MTD system**:

1. Confirm the old overlay backup tar has a top-level `upper/` (or check with `tar tf overlay.tar | head`). **Do not overwrite the new system's generated `uci-defaults` / `rc.d` whiteouts** (BusyBox may have serialized old whiteout character devices as special hardlinks). On the host, filter the tar to keep only useful paths such as `upper/etc/asterisk`, `upper/etc/config`, `upper/etc/dropbear`, `upper/etc/init.d`, `upper/lib/firmware`.
2. Copy it to the device and unpack as root with `upper/` relative to `/overlay`:

```sh
tar -xf - -C /overlay < /path/overlay-filtered.tar
sync
reboot
```

3. After reboot verify:
   - `/etc/asterisk/pjsip.conf`, `extensions.conf`, `pjsip-credentials.conf` exist with expected hashes;
   - `pjsip-credentials.conf` is `root:asterisk 0640` (`/etc/init.d/sk-d743s-voip` fixes it);
   - `/etc/init.d/sk-d743s-voip enabled`; `/etc/rc.d/S99asterisk` is whited out (only `sk-d743s-voip` manages Asterisk);
   - firewall WAN zone allows access (`uci get firewall.@zone[1].input` is `ACCEPT`) or explicit PBX/RTP rules are present;
   - `asterisk -rx 'pjsip show registrations'` shows `reg-2001 ... Registered`;
   - `asterisk -rx 'en75xx show lines'` shows `/dev/en75xx-fxs0 Si3218x ... idle` with zero overruns/underruns/dma errors.

Real PBX credentials belong only on the device in `/etc/asterisk/pjsip-credentials.conf`; never copy them to a repository or public logs.

---

## 10. Rollback / Restoring Stock Firmware

- **Failure before modifying `others`**: `BootImageNum` is still 1, so U-Boot still boots stock `kernel1` (slot 1); a reboot should return to stock. You can retry writing slot 0 or restore `mtd3` from backup.
- **After modifying `others`, if slot 0 cannot boot**: U-Boot automatically tries slot 1 only if slot 0's header/uImage CRC is invalid. If the kernel loads and panics/hangs, serial recovery is required:
  1. Serial `/dev/ttyUSB0` 115200 8N1, reboot and send CR (`0x0d`) during the 1-second U-Boot countdown to enter the passwordless `=>` prompt.
  2. Set temporary IP/TFTP settings in U-Boot and TFTP-boot a RAM initramfs or restore-helper image (do not blindly `saveenv`; `mtd1` env has a single copy).
  3. Using the locally saved complete stock backup, write back `kernel0`, `kernel1`, `others`, `usercfg`, `middleware`, `phoneapp`, `phoneapp1`, `osgi`, `osgi1`, `plugin_data`, `awifi` from a temporary helper/stock-layout environment, restore `BootImageNum=0x00000001` in `others`, verify by read-back, then reboot.
- The stock recovery-helper image and full partition backups are not distributed in this repository; see private local `port-sk-d743s/PORT-PLAN.md`, `logs/flash/13*`, `14*`.
- **Changing only `BootImageNum` back to 1 is not a complete stock restore**: it makes U-Boot select the stock `kernel1` raw bytes still in slot 1, but the stock tail application/data partitions were erased and became `rootfs_data`; you must also restore the data partitions from backup.
- `platform.sh` guarded sysupgrade is locked by default (refuses without `/etc/sk-d743s/allow-sysupgrade`); the single-`kernel` layout has no OpenWrt A/B or health fallback, so exercise caution for future updates.

---

## 11. FAQ and Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `/sbin/flash_eraseall` says `flash_erase: not found` | The stock script forwards to a missing `flash_erase`; use `mtd_debug erase <dev> <offset> <len>`. |
| No `dd` in the stock shell | Stock BusyBox does not include `dd`; use `mtd_debug read/write`, `od`, and `busybox head/tail`. |
| `nandwrite` prints many `Writing at 0x...` lines | Normal; it prints progress per erase block. The last should be `0x00c20000` with no error. |
| `umount /usr/data` reports busy | Stock java (OSGi) holds files under `/usr/data`; `kill -9` that java PID, then unmount, and ensure `jffs2_gcd_mtd11/12/13` exited. |
| First OpenWrt boot stays RAM-only / no overlay | `rootfs_data` start is not `0xff` or not UBI (preinit logs `neither blank nor UBI`); the tail was not fully erased or JFFS2 wrote back. Re-erase the six tail partitions from stock/helper. |
| `skd_layout_check` returns `LAYOUT_BAD` although `/proc/mtd` looks right | Missing helper when sourced standalone; run `. /lib/functions.sh; . /lib/upgrade/platform.sh; skd_layout_check`. |
| Web Telnet form returns page expired | Re-GET the page for a fresh `_SESSION_TOKEN`; ensure an admin (Right=1) session; verify TCP 23 with `/dev/tcp` or `nc`. |
| Static Telnet password rejected | A platform dynamic password may override `TS_UPwd`; use the actual dynamic password (see private notes) and avoid repeated failed attempts that trigger lockout. |
| Image upload fails or wrong size | Check host firewall/port (8010 may be occupied) and URL path; verify with `ls -l` and `sha256sum` on device. |
| After stock factory reset, `parameter_tags`/`wlan` hashes differ from old backup | Stock mounts them as JFFS2 rw and reset rewrites filesystem metadata/content; confirm factory MAC at `0x3c18b2` and Wi-Fi EEPROM still work. The original backup remains in private storage. |
| After 6-MTD, root password is empty and Wi-Fi is open | Image defaults; immediately set root password, enable WPA2/3, and review `99-sk-wan-access` WAN management policy. |

---

## 12. Appendix: Partition and Checksum Quick Reference

- 6-MTD slot image: `sk-d743s-6mtd.uImage`, 12,699,740 B, SHA-256 `56cce36e8355bd8ee18aae72cf8f281c201bdff9f89ab1372ecaa7f190bf172a`
- Slot image padded to `0xc20000` (12,713,984 B): SHA-256 `aed1bf2f388a5d5a179bae6770876b240cb4cabd48dcb2e346eb1e90d777400f`
- Stock U-Boot (`/dev/mtd0` in 6-MTD): SHA-256 `6a81ca600e8c9aae516f89eff234f63054c60f4c06e41c9de544b6f73aa48055`
- Stock `kernel1` raw slice (merged `kernel` `+0x2000000`, 32 MiB): SHA-256 `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9`
- SHA-256 of a 2 MiB all-`0xff` block: `4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5`
- Validation logs (private local workspace, not in this repo): `port-sk-d743s/logs/flash/15-stock-to-custom-upgrade.log`, `15b-stock-to-custom-serial-boot.log`, `16`–`18`; notes in `port-sk-d743s/STOCK-TO-CUSTOM-UPGRADE.md` and `port-sk-d743s/PORT-PLAN.md`.

References:

- [Device overview](README.md)
- Private local project docs (not in this repo): `port-sk-d743s/BACKUP-AND-IMAGE.md`, `PORT-PLAN.md`, `STOCK-TO-CUSTOM-UPGRADE.md`, `logs/flash/`
