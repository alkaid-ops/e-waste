# Nokia G-1425-MB One-Shot Flashing

English · [简体中文](FLASHING.zh-CN.md) · [Device notes](README.md) · [Manual procedure, principles and recovery](README.md#flashing-and-recovery)

This guide flashes a stock-Web **Nokia G-1425-MB** (`stock A`) to **OpenWrt / ImmortalWrt 25.12 single-A** in one step. The flash uploads an HDR3 intermediate package through the stock Web upgrade endpoint `/mobile_up.cgi`; no disassembly or UART is required.

> Applies only to Nokia G-1425-MB (PCB `3FE 49990 AAAA`). The same-family G-1425G-B and other models use different partitions, image format and installers and are not compatible.

## Prerequisites

1. Ethernet cable in a stock LAN1–LAN3 port; the host gets a `192.168.1.x/24` address via DHCP. Keep the device power stable and do not power it off during flashing. If the stock IP is not `192.168.1.1`, pass `--stock-ip` (the host must still be in the same `/24`).
2. **A complete stock NAND partition backup is already stored offline.** The single-A package overwrites both stock slots A/B and removes the stock fallback; prepare a J431 UART recovery path as well (see [README.md](README.md#uart--ram-u-boot-recovery)).
3. Download the intermediate package from [GitHub Releases `g1425mb-20261226`](https://github.com/alkaid-ops/immortalwrt/releases/tag/g1425mb-20261226) (or let the script download it) and verify its SHA-256:

   ```bash
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/g1425mb-20261226/g1425mb-stock-to-single-a.bin
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/g1425mb-20261226/SHA256SUMS
   sha256sum -c SHA256SUMS --ignore-missing
   sha256sum g1425mb-stock-to-single-a.bin
   # expected: 8b58e41243eb1bf9632610419cbcee84c092c5f735eca9fb7351297751a5c87f (16,016,633 B)
   ```
4. Know the stock Web admin password (default username `user`; the password is on the device label or your own setting. If forgotten, do a stock factory reset first, after a complete backup).

## One Command

From the `e-waste` repository root:

```bash
python3 nokia-g1425-mb/tools/flash-g1425mb.py
```

Or from inside `nokia-g1425-mb/`:

```bash
python3 tools/flash-g1425mb.py
```

Validate the package and print the plan only, **without contacting the device**:

```bash
python3 nokia-g1425-mb/tools/flash-g1425mb.py --dry-run
```

If you already have the package locally, pass `--package /path/g1425mb-stock-to-single-a.bin`; the script also looks for `g1425mb-stock-to-single-a.bin` in the current directory/repository and otherwise downloads it from the GitHub Release above (`--no-download` disables downloading). Other flags: `--help`.

What the script does and its safety limits:

- Verifies package size `< 17 MiB`, SHA-256, HDR3/CRC structure and embedded tool (static MIPS helper, single-A `meta.env`, restored install header CRC) before continuing; any mismatch aborts.
- Detects the host address in `192.168.1.x/24` itself; **no host network changes and no `sudo`**.
- Prompts once for the stock Web admin password (hidden, never saved). Uses the stock Web protocol: `GET /` for the per-boot RSA public key → `POST /login.cgi` with AES-CBC + RSA encrypted login for `sid`/`lsid` cookies → `GET /mobile_up.cgi` for `csrf_token`.
- Runs read-only preflight first: stock login page + RSA key, login success, `/mobile_up.cgi` upgrade page + `csrf_token`, stock-firmware confirmation, package size `< 17 MiB`; then prints the plan showing that stock slots A/B are overwritten and bootloader/BMT/BBT/`bosa`/`ri`/`config`/`wifi_cal` are preserved.
- A 5-second countdown can be aborted with **Ctrl+C** (nothing uploaded/written yet). Then uploads a multipart POST to `/mobile_up.cgi` with the `csrf_token` field first and the file field second.
- **Never writes** u-boot/bootloader, BMT/BBT, `parameter_tags` or `wlan`, and never performs any UART/TFTP operation. Credentials are never saved.

> **Validation status**: the stock Web manual upload path was validated on hardware on 2026-12-21 and booted into OpenWrt single-A. The current `g1425mb-20261226` release package is built from the latest image and passed offline SHA-256/structure checks; **this one-shot script has not yet been run end-to-end against a stock unit**. Watch the UART or verify device state on first use.

## Post-Boot Verification

After upload the device runs the static helper, writes the image and reboots automatically. Keep power on and wait about 1–2 minutes. OpenWrt defaults to LAN `192.168.1.1` (LuCI/SSH root password empty; set one on first login; LAN4 is WAN DHCP):

```sh
ssh root@192.168.1.1
cat /proc/mtd
. /lib/functions.sh; . /lib/upgrade/platform.sh; single_a_layout && echo LAYOUT_OK
df -h /overlay /data
```

`/proc/mtd` should show `kernel_a`, `ubi_a` and `openwrt_data`; `/data` is formatted and mounted automatically on first boot. Further updates can be done from LuCI System → Backup/Flash Firmware or SSH `sysupgrade` with `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-sysupgrade.bin` from the same Release (keeps config and `/data`).

## Release Assets (`g1425mb-20261226`)

| File | Purpose | Size | SHA-256 |
| --- | --- | ---: | --- |
| `g1425mb-stock-to-single-a.bin` | Stock Web upgrade intermediate package (one-shot script / manual upload) | 16,016,633 B | `8b58e41243eb1bf9632610419cbcee84c092c5f735eca9fb7351297751a5c87f` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-sysupgrade.bin` | LuCI/SSH sysupgrade after flashing | 13,773,117 B | `4218f78c83da419217b7b6bf591a0ae1f765898b514c22197e94f721c4d16b80` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-slot_a_install.bin` | Single-A full install image (UART/RAM U-Boot recovery/manual install) | 15,990,784 B | `60858ec92fd90dfa45aefff4f68426bcec760c1bb060fca2e19783eee08027a7` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-squashfs-ubi.bin` | Single-A UBI image | 11,665,408 B | `471f7921d9f48a53126bf0ed3d1d8e1fb91251a4d77803be6fccd554fd1af7c7` |
| `immortalwrt-econet-en7528-nokia_g1425-mb-single-a-kernel.bin` | Single-A kernel HDR3 image | 3,430,158 B | `e6b4ecb674d7133535757060e09c4590ad7423b3fb15936ddc2e320e6163fc15` |
| `SHA256SUMS` | Checksum list (`sha256sum -c SHA256SUMS --ignore-missing`) | 640 B | — |

## Manual Procedure and Recovery

Manual upload steps without the script, principles, UART + RAM U-Boot recovery and notes: **[README.md](README.md#flashing-and-recovery)**.
