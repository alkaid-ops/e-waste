# Aliyun AP4220

English · [简体中文](README.zh-CN.md) · [Manual flashing](FLASHING.md) · [手动刷机](FLASHING.zh-CN.md)

The Aliyun AP4220 is a Qualcomm IPQ4018-based dual-band Wi-Fi access point with **4 MiB SPI NOR** and **128 MiB SPI NAND** flash. It has been ported to **ImmortalWrt 25.12.2 (Linux 6.12.103)** using a dual-rootfs layout: two 48 MiB SPI NAND slots (`rootfs1`/`rootfs2`), each holding a UBI image with `kernel`, `rootfs` and `rootfs_data` volumes. The stock U-Boot is kept unchanged and selects the active slot from the `active` environment variable.

The LAN port, both Wi-Fi APs, LEDs, reset key, USB xHCI controller and UART console work; the WAN port is configured for DHCP but had no physical link partner during validation. The original stock firmware has been overwritten on the test unit and is preserved in a private full-flash backup.

> Per-unit secrets and data — stock flash backups, Wi-Fi calibration, MAC addresses, serial numbers and credentials — stay local and private. They are not part of this repository or the firmware images.

## Hardware

| Specification | Description |
| --- | --- |
| Model | Aliyun AP4220 |
| SoC | Qualcomm IPQ4018 / 4× ARMv7 (Linux reports `ARMv7 Processor rev 5 (v7l)`) |
| DRAM | 256 MiB (Linux `MemTotal` 246,124 KiB) |
| SPI NOR | 4 MiB Winbond W25Q32 |
| SPI NAND | 128 MiB Winbond W25N01GV / 2 KiB page / 128 KiB erase block |
| 2.4 GHz Wi-Fi | IPQ4018 integrated QCA4019 (ath10k-ct), 2×2 |
| 5 GHz Wi-Fi | IPQ4018 integrated QCA4019 (ath10k-ct), 2×2 |
| Ethernet | QCA8072 switch: 1× WAN (`swport4`, PoE) + 1× LAN (`swport5`) |
| USB | 1× USB 2.0 port; DWC3/xHCI controller with HS/SS PHY, 5 V `reg_usb` supply on GPIO1 |
| Serial | UART0 on GPIO60/61, 115200 8N1, 3.3 V TTL |
| LEDs | 3 green: power, 2.4 GHz WLAN, 5 GHz WLAN |
| Reset key | GPIO63, active low, `KEY_RESTART` |

## Interfaces

| Interface | Description |
| --- | --- |
| Power | PoE on the WAN port (as recorded in the port notes; exact power rating not recorded) |
| Ethernet | 1× WAN (`wan`, DHCP client, `swport4`) + 1× LAN (`lan`, static `br-lan 192.168.1.1/24`, `swport5`) |
| Wi-Fi | 2.4 GHz + 5 GHz, both bridged to `br-lan`; default open SSID `ImmortalWrt` |
| USB | 1× USB 2.0 |
| Serial | UART0 `ttyMSM0`, 115200 8N1 |
| LEDs / key | 3 green LEDs; one reset key |

## LEDs and buttons

| LED | Linux name | GPIO | Active | Default OpenWrt behavior |
| --- | --- | ---: | --- | --- |
| Power | `green:power` | GPIO5 | Low | `default-state = "on"`, steady on |
| 2.4 GHz WLAN | `green:wlan-2ghz` | GPIO3 | High | `phy0tpt` trigger |
| 5 GHz WLAN | `green:wlan-5ghz` | GPIO2 | Low | `phy1tpt` trigger |

| Button | GPIO | Active | Linux key | OpenWrt behavior |
| --- | ---: | --- | --- | --- |
| Reset | GPIO63 | Low | `KEY_RESTART` | `gpio-keys` driver bound to the DT `keys` node; `/etc/rc.button/reset` present |

LED brightness and triggers were verified through sysfs (`green:power` on; WLAN LEDs using `phy0tpt`/`phy1tpt`); a visual panel check and physical long-press reset test were not separately recorded.

## Debug UART

- **Port**: UART0 (`serial0` / `ttyMSM0`), pins GPIO60/61, 115200 8N1, 3.3 V TTL, no flow control.
- **Console**: DTS `stdout-path = "serial0:115200n8"`; the serial console works both in U-Boot and in Linux.
- **Connector location/pinout**: not documented in the port notes; verify GND/TX/RX with a meter before connecting a 3.3 V USB-serial adapter.
- **U-Boot prompt**: `(IPQ40xx) #`. Send carriage returns to interact; during the stock `Loading...` countdown, send at least **3 `@` characters** to interrupt autoboot (stock U-Boot 2012.07 key check).

## Boot and image format

- **Bootloader**: not replaced. The stock U-Boot 2012.07 lives in NOR `APPSBL` (`mtd6`, read-only). The U-Boot environment is stored in `APPSBLENV` (`mtd5`, 64 KiB); `fw_env.config` uses `/dev/mtd5 0x0 0x10000 0x10000`. Never erase the NOR boot partitions.
- **Slot selection**: `active` (`1` or `2`) selects `rootfs1` or `rootfs2`. The stock environment contains `bootcmd=run setup && run bootlinux`; `setup1`/`setup2` set `bootargs=ubi.mtd=rootfs${partname} ${args_common}` and `args_common=root=mtd:ubi_rootfs rootfstype=squashfs`.
- **Required `boot5`**: `boot5=bootm 0x84000000`. After `ubi read 84000000 kernel` loads the FIT image, `bootm` boots its default configuration **`config@ap.dk01.1-c2`**. The stock `cfgsel` (machid `0x9000010`) only accepts `config@5` or `config@ap.dk01.1-c2`; direct `bootm` avoids relying on it.
- **U-Boot networking**: stock defaults observed are `ipaddr=192.168.1.12` and `serverip=192.168.1.123`; both can be changed with `setenv` in RAM for TFTP.
- **FIT image**: `initramfs-uImage.itb` is an ARM FIT image (kernel + DTB, default config `config@ap.dk01.1-c2`). Load it over TFTP to `0x84000000` and run `bootm 0x84000000`.
- **UBI slot image**: `squashfs-factory.ubi` is written to one NAND slot with `ubiformat /dev/mtd13 -f ... -y` (`rootfs1`) or `/dev/mtd14` (`rootfs2`). It contains UBI volumes `kernel` (FIT, 5,206,016 B), `rootfs` (7,745,536 B) and `rootfs_data` (32,759,808 B).
- **sysupgrade image**: `squashfs-sysupgrade.bin` is the standard OpenWrt sysupgrade tar. `platform.sh` toggles `active` with `fw_setenv` and writes the other slot with `nand_do_upgrade` (`CI_UBIPART=rootfs2`/`rootfs1`).

### Stock flash layout

SPI NOR (4 MiB, `mtd0`–`mtd12`):

| MTD | Name | Offset | Size | Notes |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `SBL1` | `0x00000000` | 256 KiB | Read-only |
| mtd1 | `MIBIB` | `0x00040000` | 128 KiB | Read-only |
| mtd2 | `QSEE` | `0x00060000` | 384 KiB | Read-only |
| mtd3 | `CDT` | `0x000c0000` | 64 KiB | Read-only |
| mtd4 | `DDRPARAMS` | `0x000d0000` | 64 KiB | Read-only |
| mtd5 | `APPSBLENV` | `0x000e0000` | 64 KiB | U-Boot environment (`fw_printenv`/`fw_setenv`) |
| mtd6 | `APPSBL` | `0x000f0000` | 512 KiB | Stock U-Boot 2012.07, read-only |
| mtd7 | `ART` | `0x00170000` | 64 KiB | Wi-Fi pre-calibration (`0x1000` 2.4 GHz, `0x5000` 5 GHz), read-only |
| mtd8 | `product_info` | `0x00180000` | 64 KiB | Factory MAC key `product.mac`, read-only |
| mtd9 | `mtdoops` | `0x00190000` | 128 KiB | Writable |
| mtd10 | `priv_data1` | `0x001b0000` | 64 KiB | Read-only |
| mtd11 | `priv_data2` | `0x001c0000` | 64 KiB | Read-only |
| mtd12 | `priv_data3` | `0x001d0000` | 192 KiB (`0x30000`) | Read-only; the old OpenWrt patch used `0x200000`, which overlapped the unpartitioned all-FF tail |

The remaining 2 MiB of the 4 MiB NOR (`0x00200000`–`0x003fffff`) is unpartitioned.

SPI NAND (128 MiB, `mtd13`–`mtd15`):

| MTD | Name | NAND offset | Size | Notes |
| ---: | --- | ---: | ---: | --- |
| mtd13 | `rootfs1` | `0x00000000` | 48 MiB | UBI slot A (`kernel` + `rootfs` + `rootfs_data`) |
| mtd14 | `rootfs2` | `0x03000000` | 48 MiB | UBI slot B |
| mtd15 | `usrdata` | `0x06000000` | 32 MiB | Not used by the current image |

### Wi-Fi calibration and MAC addresses

- `ART` holds the 2.4 GHz pre-calibration at `0x1000` and the 5 GHz pre-calibration at `0x5000`, `0x2f20` bytes (12,064 B) each. The firmware hotplug helper extracts them to `/lib/firmware/ath10k/pre-cal-ahb-a000000.wifi.bin` and `pre-cal-ahb-a800000.wifi.bin`.
- The board data file is supplied by package `ipq-wifi-alibaba_ap4220` (24,316 B, variant `Alibaba-AP4220`, board IDs 20/21), matching the DTS `qcom,ath10k-calibration-variant = "Alibaba-AP4220"`.
- The base MAC is read from the `product.mac` key in the tab-separated `product_info` partition. WAN uses the product MAC, LAN uses product+1, 2.4 GHz uses product+2, and 5 GHz uses product+3. Actual device MACs are not published.

## OpenWrt / ImmortalWrt support

The validated platform is **ImmortalWrt 25.12.2 (`r38135-0c4cd0f9920a`), Linux 6.12.103**, target `ipq40xx/generic`, device profile `aliyun_ap4220`, DTS `qcom-ipq4018-ap4220.dts`, with `compatible = "aliyun,ap4220", "qcom,ipq4019"`.

| Repository / branch | Kernel | Status |
| --- | --- | --- |
| [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) branch [`ap4220/immortalwrt-25.12`](https://github.com/alkaid-ops/immortalwrt/tree/ap4220/immortalwrt-25.12) | 6.12.103 | Built and validated on this unit (currently running) |

Port commit history on `ap4220/immortalwrt-25.12` (above base ImmortalWrt `v25.12.2`, commit `4fc16f2`):

| Commit | Purpose |
| --- | --- |
| `a85d7a7` | Add Aliyun AP4220 DTS, image profile, board network/MAC, ath10k caldata, uboot-envtools and dual-rootfs sysupgrade support |
| `8b40a7b` | Use stock U-Boot FIT configuration name `config@ap.dk01.1-c2` so images pass the stock `cfgsel` |
| `38713da` | Enable `&blsp_dma` for SPI NAND probing on Linux 6.12 |

### Source changes (7 files)

Ported from the OpenWrt AP4220 commit by Willem Lee (`1980490718/openwrt` main `901be81149fd7c97fb5c7fdabe6e05e470fada00`, OpenWrt PR #18211, closed/not merged), adapted to this ImmortalWrt tree:

1. `target/linux/ipq40xx/files-6.12/arch/arm/boot/dts/qcom/qcom-ipq4018-ap4220.dts`
   - Modern 6.12 node style (`nand@1`, `GPIO_ACTIVE_LOW` SPI CS, `serial0` alias).
   - `&blsp_dma { status = "okay"; }` so the SPI NAND W25N01GV probes reliably; without it the kernel saw NOR only and `rootfs1`/`rootfs2` never appeared.
   - NOR partitions match the stock DT, including `ART`, `product_info`, `mtdoops`, `priv_data1..3`; `priv_data3` corrected to `0x30000`.
   - NAND: `rootfs1` 48M at 0, `rootfs2` 48M at `0x3000000`, `usrdata` 32M at `0x6000000`.
   - Wi-Fi calibration variant `Alibaba-AP4220`.
2. `target/linux/ipq40xx/image/generic.mk`
   - `Device/aliyun_ap4220` with `FitImage` + `UbiFit`, `SOC := qcom-ipq4018`, `DEVICE_DTS_CONFIG := config@ap.dk01.1-c2`, `DEVICE_PACKAGES := ipq-wifi-alibaba_ap4220`.
3. `package/firmware/ipq-wifi/Makefile`
   - Added `alibaba_ap4220` (not `aliyun_ap4220`; the pinned `firmware_qca-wireless` source only contains `board-alibaba_ap4220.qca4019`).
4. `target/linux/ipq40xx/base-files/etc/board.d/02_network`
   - `aliyun,ap4220`: `lan`/`wan` from `swport5`/`swport4`; MAC parsed from the `product.mac` key in `product_info` (WAN = product MAC, LAN = +1, label = WAN).
5. `target/linux/ipq40xx/base-files/etc/hotplug.d/firmware/11-ath10k-caldata`
   - Extract 2.4 GHz/5 GHz pre-calibration from `ART` `0x1000`/`0x5000`; patch MACs with product MAC +2/+3.
6. `target/linux/ipq40xx/base-files/lib/upgrade/platform.sh`
   - Dual-rootfs sysupgrade path shared with `alfa-network,ap120c-ac`: `fw_setenv active 2`/`1` and `CI_UBIPART=rootfs2`/`rootfs1`.
7. `package/boot/uboot-tools/uboot-envtools/files/ipq40xx`
   - AP4220 uses `/dev/mtd5` (`APPSBLENV`) at `0x0`, size `0x10000`.

### Peripheral status

- ✅ Works
- 🟡 Partial / limited validation
- ⬜ Not implemented / disabled

| Peripheral | Status | Notes |
| --- | --- | --- |
| CPU / 256 MiB RAM | ✅ | 4× ARMv7 CPUs up under Linux 6.12.103; `MemTotal` 246,124 KiB |
| SPI NOR (13 partitions) | ✅ | All stock NOR partitions visible via MTD |
| SPI NAND / UBI / UBIFS | ✅ | W25N01GV probes with `&blsp_dma`; `rootfs1`/`rootfs2` dual UBI; `/overlay` UBIFS mounted and writable |
| Ethernet LAN | ✅ | `lan` -> `br-lan 192.168.1.1/24`; ping/SSH/HTTP/LuCI verified from host |
| Ethernet WAN | 🟡 | `wan` configured for DHCP with product MAC; no WAN cable/link partner attached (`NO-CARRIER`), so no uplink/DHCP test |
| 2.4 GHz Wi-Fi | ✅ | `phy0-ap0` AP up, channel 1, VHT20, open SSID `ImmortalWrt`; BDF board-id 20; pre-cal extracted and MAC patched; client association/throughput not measured |
| 5 GHz Wi-Fi | ✅ | `phy1-ap0` AP up, channel 36 / 80 MHz, open SSID `ImmortalWrt`; BDF board-id 21; pre-cal extracted and MAC patched; client association/throughput not measured |
| LEDs | ✅ | `green:power` on; `green:wlan-2ghz` trigger `phy0tpt`; `green:wlan-5ghz` trigger `phy1tpt` (sysfs verified) |
| Reset key | ✅ | `gpio-keys` platform driver bound to DT `keys` node; `/etc/rc.button/reset` present (physical long-press not separately recorded) |
| USB xHCI | ✅ | DWC3/xHCI root hubs 1/2 probed (host supports USB 3.0 SuperSpeed); `reg_usb` 5 V enabled; no external USB device attached |
| UART console | ✅ | U-Boot and Linux root console work at 115200 8N1 |
| sysupgrade | ✅ | `sysupgrade -n` switched `rootfs1 -> rootfs2 -> rootfs1`; each boot matched `fw_printenv active` and `/proc/cmdline` |

## Firmware artifacts

Release: [ap4220-20270103](https://github.com/alkaid-ops/immortalwrt/releases/tag/ap4220-20270103), built from branch `ap4220/immortalwrt-25.12` commit `38713da1567bdfa7f8817014d1582d0680fc0927`.

| File | Purpose | Size | SHA-256 |
| --- | --- | ---: | --- |
| `immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb` | RAM-boot initramfs FIT image for TFTP installation/recovery | 15,106,448 B | `8b82cfbeee8922807b3095754ee53ed6d5bf34837269298d44f090a4eaaf01a2` |
| `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi` | UBI rootfs-slot image written with `ubiformat` (first install / recovery) | 13,631,488 B | `0cf5804af75576801300d688126053d436fa156250db4fa33b2c84893d047139` |
| `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin` | LuCI / SSH `sysupgrade` image for the other rootfs slot | 12,831,272 B | `23647240d9739e9ae34888f17708b0c55cc82cfafa6365b94e77655d164faa64` |
| `SHA256SUMS` | Checksums for the three images (`sha256sum -c SHA256SUMS --ignore-missing`) | 390 B | — |

The manifest contains `ipq-wifi-alibaba_ap4220`, `kmod-ath10k-ct` and `uboot-envtools`. Release assets contain no per-unit MACs, calibration data, credentials or stock backups.

## Flashing and recovery

> **Manual flashing guide**: **[FLASHING.md](FLASHING.md)** / **[FLASHING.zh-CN.md](FLASHING.zh-CN.md)**. There is no one-shot stock-Web flashing tool for this device; first installation uses UART + stock U-Boot TFTP + initramfs.

### Initial installation summary (validated on hardware)

1. Take and store a complete stock NOR+NAND flash backup offline before writing anything. Connect a 3.3 V USB-UART adapter (115200 8N1) and an Ethernet cable from the host to the AP4220 **LAN** port; give the host `192.168.1.123/24` and serve the release files over TFTP.
2. Cold power-cycle the device and interrupt the stock U-Boot by sending at least 3 `@` characters during the `Loading...` countdown. In the `(IPQ40xx) #` prompt configure RAM-only networking (`setenv ipaddr 192.168.1.12`, `setenv serverip 192.168.1.123`, `setenv netmask 255.255.255.0`).
3. Load and boot the initramfs: `tftpboot 0x84000000 immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb`, then `bootm 0x84000000` (the default FIT config is `config@ap.dk01.1-c2`).
4. In the initramfs, transfer `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi` to `/tmp`, verify its SHA-256, and write slot 1:
   `ubiformat /dev/mtd13 -f /tmp/immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi -y`.
5. Persist the U-Boot environment with OpenWrt `fw_setenv` (`active=1`, `boot5=bootm 0x84000000`, `bootcmd=run setup && run bootlinux`, `args_common=root=mtd:ubi_rootfs rootfstype=squashfs`), run `sync; reboot`, and let the device boot from `rootfs1` (kernel cmdline `ubi.mtd=rootfs1 root=mtd:ubi_rootfs rootfstype=squashfs root=/dev/ubiblock0_1`).
6. After boot, connect the host to `br-lan 192.168.1.1/24` and open LuCI (`http://192.168.1.1/`) or SSH (`root@192.168.1.1`, empty root password by default). Set a root password and configure Wi-Fi security immediately; default APs are open SSID `ImmortalWrt`.

### sysupgrade (dual-rootfs)

- `squashfs-sysupgrade.bin` is validated with `sysupgrade -n` on real hardware: two consecutive upgrades switched `rootfs1 -> rootfs2 -> rootfs1`, rebooted successfully, and `fw_printenv active` matched the booted slot each time.
- `platform.sh` detects the current slot from `ubi.mtd=` in `/proc/cmdline`, sets `active` to the other slot, and writes the new UBI image there. Each slot carries its own `rootfs_data` volume in the UBI image, so configuration preservation across slot switches was not validated (all hardware tests used `-n`); back up `/etc/config` before upgrading and verify after reboot.

### Recovery

- **Booting initramfs for recovery**: interrupt U-Boot with UART + `@` burst, run `tftpboot`/`bootm` with `initramfs-uImage.itb`, then `ubiformat` the damaged slot (`/dev/mtd13` for `rootfs1`, `/dev/mtd14` for `rootfs2`) with `squashfs-factory.ubi` and confirm `fw_printenv active`.
- **Never write** the NOR bootloader/kernel partitions (`SBL1`, `MIBIB`, `QSEE`, `CDT`, `DDRPARAMS`, `APPSBL`), `ART` or `product_info`; the stock U-Boot is intentionally not replaced. A corrupted bootloader requires an external SPI programmer and the private full-flash backup.
- **Stock restore**: no public stock firmware image is provided; restore from your own complete stock backup.
- **Safety**: keep power stable during `ubiformat`, `fw_setenv` and sysupgrade; never cut power mid-write.

## Issues and unimplemented features

- **WAN not physically tested**: during validation no WAN cable/link partner was attached, so `wan` stayed `NO-CARRIER`; only the port configuration, MAC and DHCP client setup were verified.
- **Wi-Fi link validation**: both APs start with valid BDF/pre-cal and hostapd, but real client association, roaming and throughput were not measured.
- **Open default security**: root password is empty and the default `ImmortalWrt` 2.4/5 GHz APs are open (`encryption none`). Set passwords and WPA2/WPA3 before deployment.
- **Config preservation across sysupgrade**: hardware validation used `sysupgrade -n`; verify keep-config behavior before relying on it across the A/B UBI slots.
- **USB physical port**: the xHCI controller and root hubs probe and `reg_usb` 5 V is enabled, but no USB peripheral was attached.
- **Per-unit data**: MAC/SN (`product_info`), Wi-Fi pre-cal (`ART`), stock firmware backup and credentials are device-specific and never published.

## References

- Local port notes and validation log: `port-ap4220/AP4220-PORT-NOTES.md`
- [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) — ImmortalWrt fork, branch `ap4220/immortalwrt-25.12`
- [OpenWrt PR #18211](https://github.com/openwrt/openwrt/pull/18211) — Aliyun AP4220 port reference (closed/not merged)
- [firmware_qca-wireless](https://github.com/openwrt/firmware_qca-wireless) — source of `board-alibaba_ap4220.qca4019`
