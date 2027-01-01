# Mercury MW315R v3.0 One-Shot Flashing

English · [简体中文](FLASHING.zh-CN.md) · [Device notes](README.md)

This guide flashes a stock-Web **Mercury MW315R v3.0** to the eCos firmware in one step. The original MW315R has a **1 MiB GigaDevice GD25Q08B** flash; this project also supports a hardware-modified unit with an **8 MiB Winbond W25Q64BV** flash. The tool reads the SPI flash JEDEC ID and selects the matching layout. It uses the stock Web stack-overflow path (`advanced pc -set time:...`) and a TFTP second stage: it first reads and uploads the complete stock flash, validates the backup and saves it privately, and only then writes the chainloader (8 MiB only), calibration and eCos firmware with read-back verification.

> Applies only to MW315R v3.0. Check the board and flash before starting. The 8 MiB layout is validated on the hardware-modified 8 MiB unit; the 1 MiB path for the original 1 MiB flash builds and passes host tests but has **not** been run on 1 MiB hardware. Keep stable power: **never cut power during backup, erase or write**.

## Prerequisites

1. Connect a **direct Ethernet cable** from the PC to the MW315R Ethernet port. The stock LAN address is `192.168.1.1` by default; give the PC an address in `192.168.1.0/24` (static, for example `192.168.1.132/24`, or DHCP from the stock device). Using a direct cable avoids DHCP conflicts with the home network. `--router` and `--server-ip` override the defaults. The stage1 payload rejects host addresses containing bytes `00`, `09`, `20` or `2d`; if the tool reports that error, use another host address such as `192.168.1.132`.
2. Make sure the stock Web UI is reachable at `http://192.168.1.1/` and you know the stock Web admin password. If the device is in its factory default password state, the tool sets the Web password to the supplied password through the stock `code=10` flow. The password is asked once (or passed by `--password` / `MW315R_STOCK_PASSWORD`) and is never saved.
3. The tool needs a TFTP server on UDP port 69. Run as root, or have Docker available: the tool then starts a temporary `python:3-alpine` container with `--net=host`. Stop any service already using UDP 69.
4. Have at least ~30 MiB free for the temporary workspace and enough space for the private 8 MiB backup. Optional: prepare a UART (57600 8N1, 3.3 V TTL) recovery path; the pinout is not documented in this guide.
5. Release assets are downloaded automatically into the current directory if missing from the current directory or `mw315r/`; otherwise pre-download them (optional):

   ```bash
   cd mw315r
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/eCos_MW315R_3.6.49.img
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/eCos_MW315R-1M_3.6.49.img
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/mw315r-chainloader-128k-20270101.img
   curl -LO https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/download/mw315r-20270101/SHA256SUMS.txt
   sha256sum -c SHA256SUMS.txt
   cd ..
   ```

   | Asset | Purpose | Size | SHA-256 |
   | --- | --- | ---: | --- |
   | `eCos_MW315R_3.6.49.img` | 8 MiB layout firmware for modified 8 MiB flash (uImage name `zxrouter-MW315R`) | 890,192 B | `e788a6eac8088251205f1eb8ac574fcc29ed32d352a0f6c92c87ca662b5a6c23` |
   | `eCos_MW315R-1M_3.6.49.img` | 1 MiB layout firmware for original 1 MiB flash (uImage name `zxrouter-MW315R-1M`) | 889,976 B | `e821657980715088c0be5ea674f9aaa6f1dc1876c4987d81893852bc945f907c` |
   | `mw315r-chainloader-128k-20270101.img` | 8 MiB layout chainloader | 131,136 B | `f856470ab5e9b8ab1110bf12999703ff6425228708dbd658efc429dce3686e1a` |
   | `SHA256SUMS.txt` | Checksums | 284 B | — |

   Auto-downloaded or default-named assets are verified against these sizes and SHA-256. Custom images passed with `--chainloader` / `--firmware` are checked for uImage format, size and board name instead.

## One Command

From the `e-waste` repository root:

```bash
python3 mw315r/tools/oneclick_flash.py
```

Or from inside `mw315r/`:

```bash
python3 tools/oneclick_flash.py
```

The tool asks for the stock Web password and logs in (if the stock device is in its factory default password state, that login first sets its Web password), then asks for confirmation before starting TFTP and sending the stage1 payload. In a scripted run:

```bash
MW315R_STOCK_PASSWORD='<stock Web password>' python3 mw315r/tools/oneclick_flash.py --yes
```

Useful options: `--router 192.168.1.1`, `--server-ip 192.168.1.132`, `--backup-dir /path/private-backup`, `--firmware /path/image.img`, `--chainloader /path/chainloader.img`, `--flash-timeout 180`, `--docker-image python:3-alpine`, `--keep-work`. Run `--help` for the full list.

What the tool does:

1. Detects the stock MW315R Web UI and logs in with the stock password (setting it first through `code=10` when the stock device is in the factory default state).
2. Sends the stage1 payload via `advanced pc -set time:...`; stage2 reads the SPI chip JEDEC ID and uploads the entire stock flash over TFTP as 1 MiB chunks (`bk0.bin..bk7.bin` for 8 MiB W25Q64BV `ef 40 17`, one chunk for 1 MiB GD25Q08B `c8 40 14`) plus `bkdone.bin`, then resets.
3. Validates the complete backup before any write: length, `IMG0` at `0xd000`, `SDMP-CONFIG` at `0xfa000`, SHA-256 of the U-Boot and stock firmware regions, valid PROFILE LAN MAC, non-empty RADIO sector. It builds the per-unit calibration image (64 KiB for 8 MiB, 4 KiB for 1 MiB), writes a private backup and `manifest.json` with mode 700/600, then waits for the stock Web UI to return.
4. Resolves the layout-specific firmware (and the chainloader for 8 MiB), starts the second stage; stage2 fetches the files over TFTP, erases and writes them with the stock low-level SPI routines, verifies every byte by readback, uploads `fldone.bin` (`FLOK`) and resets into eCos.
   - 8 MiB: chainloader at `0xd000`, 64 KiB calibration at `0x40000`, eCos at `0x50000`; configuration and backup sectors are erased.
   - 1 MiB: eCos directly at `0xd000` (U-Boot boots it), 4 KiB calibration at `0xfa000`; configuration and backup sectors are erased.
5. The private backup directory defaults to `backup-mw315r-<time>` next to the `e-waste` checkout (outside the repository); override with `--backup-dir`. It contains `mw315r-full-8mb.bin` or `mw315r-full-1mb.bin`, `mw315r-stock-restore.bin` (995,328 B, stock `0xd000–0x100000`), `mw315r-calibration-standard.bin` (64 KiB or 4 KiB) and `manifest.json`. **Keep it private and offline**; it holds per-unit MAC/calibration and is needed to restore the stock firmware.

If the tool stops after the backup but before flashing, the stock device has rebooted normally and the backup is already saved; fix the cause and run again, or restore the stock firmware as below. If the process stops during a flash write, do not power off; use the recovery steps below.

## Post-Boot Verification

The device resets into eCos. The default pure AP profile has no DHCP server: set a client address to a static `192.168.11.10/24` (no gateway) on the direct Ethernet cable, or connect to the default AP `MW315R-AP` (WPA2-PSK `88888888`) and use a static address in `192.168.11.0/24` if no upstream DHCP lease is available. Then open `http://192.168.11.1/` (or `http://extender.local/` on clients that resolve mDNS).

```bash
curl -s http://192.168.11.1/device_state.html
curl -s http://192.168.11.1/wifi_state.html
```

Expected: `board` is `MW315R` (modified 8 MiB flash) or `MW315R-1M` (original 1 MiB flash), `mode` is `ap`, `ssid` is `MW315R-AP`, `device_security` is `wpa2`, `fw_total` is `7,995,392` (8 MiB) or `946,176` (1 MiB), and `fw_used` matches the image size (890,192 or 889,976). The status LED slow-blinks while booting and stays on when ready; holding Reset for 5 seconds starts the 2 Hz fast-blink warning. The Web admin user is `admin` with an empty password and Wi-Fi key is `88888888` by default: **change both immediately** (and set an admin password before enabling Telnet or exposing the Web UI beyond the isolated LAN).

## Recovery

- **Restore stock firmware**: in the private backup directory, serve `mw315r-stock-restore.bin` with a TFTP server (for example `_misc/tools/tftpd.py` from the eCos repository). Enter stock U-Boot menu 2, set the PC/TFTP server address (`192.168.1.10` in the validated setup) and device address (`192.168.1.2`), and write the 995,328 B file at `0xd000–0x100000`. Do not cut power; the stock VxWorks firmware boots after the write. This restores both the modified 8 MiB flash and the original 1 MiB flash because their stock layout occupies the same first 1 MiB.
- **Re-install eCos from stock**: after restoring stock, run the one-shot flasher again (it will create a new backup first).
- **8 MiB chainloader only**: if stock U-Boot still works, U-Boot menu 2 + TFTP can write `mw315r-chainloader-128k-20270101.img` to `0xd000`; the chainloader loads the eCos uImage at `0x50000`.
- **Damaged U-Boot / full restore**: use the private full-flash backup (`mw315r-full-8mb.bin` / `mw315r-full-1mb.bin`) with an external SPI flash programmer. Do not erase the U-Boot region otherwise.
- **Never** restore from public assets: they contain no per-unit stock firmware, calibration or MAC data.

## Validation Status

- **8 MiB end-to-end (2027-01-01, hardware-modified 8 MiB flash unit)**: from the stock factory-default password state, the flow backed up and validated the 8 MiB flash (`ef 40 17`), saved the private backup, wrote chainloader/calibration/eCos with byte readback, booted eCos at `192.168.11.1`, and was verified to restore stock via U-Boot menu 2 and flash back again. The status LED boot/ready/reset behavior is implemented in the flashed firmware; see the [device notes](README.md#leds-and-buttons) for expected states. The e-waste copy adds automatic release-asset download with SHA-256 checks and English messages; the flashing core and stage1/stage2 payloads are the validated ones.
- **1 MiB (original 1 MiB flash)**: build, host test suite, backup layout parsing and 4 KiB calibration generation passed on the host; no unmodified 1 MiB hardware unit has been flashed yet. Treat the 1 MiB path as unverified on hardware.
- **Not tested**: Wi-Fi association/throughput, long-run stability, non-192.168.1.1 stock LAN addresses beyond using `--router`/`--server-ip`.
