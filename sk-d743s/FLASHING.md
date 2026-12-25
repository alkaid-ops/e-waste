# Skyworth SK-D743S One-Shot Flashing

English · [简体中文](FLASHING.zh-CN.md) · [Manual procedure (separate method)](MANUAL.md)

## Prerequisites

1. Host connected to a stock SK-D743S LAN port and getting a `192.168.1.x/24` address via DHCP; stable device power.
2. Complete stock partition backup already stored offline.
3. Put the 6-MTD image in the current directory as `sk-d743s-6mtd.uImage` (or set `SK_IMAGE=/path/...`; the repo does not distribute the image).
4. Know the stock Web admin password (default account `CMCCAdmin`; if lost, do the stock factory reset first, after a complete backup).

## One Command

```bash
python3 sk-d743s/tools/flash-sk-d743s.py
```

Validate the image only:

```bash
python3 sk-d743s/tools/flash-sk-d743s.py --dry-run
```

The script detects the host IP itself (no `sudo`, no host network changes), prompts once for the admin password, enables LAN Telnet, flashes and reboots; Ctrl+C can abort during the 5-second countdown. Other flags: `--help`.

Post-boot verification:

```sh
ssh root@<OPENWRT_IP>
cat /proc/mtd
. /lib/functions.sh; . /lib/upgrade/platform.sh; skd_layout_check && echo LAYOUT_OK
head -c 40 /dev/mtd2 | hexdump -C
df -h /overlay
```

After flashing, further updates can be done from LuCI System → Backup/Flash Firmware by uploading `*-squashfs-sysupgrade.bin` (keeps config; single `kernel`, no A/B fallback).

Manual commands, principles, PBX restore, rollback and troubleshooting: **[MANUAL.md](MANUAL.md)** (separate manual procedure, no script).
