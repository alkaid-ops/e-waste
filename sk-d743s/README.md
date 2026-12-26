# Skyworth SK-D743S

English · [简体中文](README.zh-CN.md) · [One-shot flashing](FLASHING.md) · [Manual flashing](MANUAL.md)

The Skyworth SK-D743S is a China Mobile GPON smart home gateway based on the ZXIC/Sanechips ZX279128S (dual ARMv7 Cortex-A9, soft-float). The stock firmware runs Linux 4.1.25+ (Buildroot 2017.05, software version `V1.1.0`) with a ZXIC/Skyworth bootheader + secondboot + U-Boot 2013.04 boot chain and a dual 32 MiB NAND kernel-slot layout (`kernel0`/`kernel1`).

The device has been ported to **ImmortalWrt 25.12.2 (Linux 6.12.103)** and uses an OpenWrt-only 6-MTD layout: it boots from NAND slot 0 (front of the merged `kernel` partition at `0x00200000`) with a self-contained initramfs slot image and a 164 MiB `rootfs_data` persistent UBI/UBIFS overlay. Routing/AP, dual-band Wi-Fi, 4-port Gigabit Ethernet (LAN1–3 plus LAN4 as WAN), USB xHCI, the RJ11 FXS port with Asterisk/PBX extension 2001 and persistent configuration work. The original stock `kernel1` (slot 1, `V1.1.0`) raw bytes are still preserved at `kernel+0x2000000`, but it is no longer a separate MTD/recovery slot in 6-MTD OpenWrt; full stock partition backups and migration notes are kept locally and privately. **GPON/OMCI are not implemented or enabled; the optical uplink is not used and no laser/TX or OLT registration was performed.**

> Local device secrets and per-unit data — stock backups, calibration, MAC/serial identity and SIP/PBX credentials — remain on the device and are not part of this repository.

## Hardware

| Specification | Description |
| --- | --- |
| Model | Skyworth SK-D743S |
| SoC | ZXIC/Sanechips ZX279128S / dual ARMv7 Cortex-A9 @ 1000 MHz / no VFP/NEON (soft-float userspace) / GIC, PL310 L2C-310 256 KiB, ARM global timer 500 MHz |
| DRAM | 512 MiB DDR4 (16-bit) at `0x40000000` |
| SPI NAND | Winbond W25N02KV / 256 MiB SLC / 2 KiB page / 128 B OOB / 128 KiB erase block / on-die 8-bit ECC / 50 MHz SPI |
| 2.4 GHz Wi-Fi | MediaTek MT7603EN on PCIe1 (`01:00.0`, PCI `14c3:7603`) / `mt7603e` (mt76) |
| 5 GHz Wi-Fi | MediaTek MT7613BEN on PCIe0 (`00:00.0`, PCI `14c3:7663`, handled as MT7663) / `mt7615e` (mt76) |
| Optical / GPON | ZX279128S GPON MAC/TM/NPP/PP/IDM and GN25L95 BOB at I2C `0x51` (no mainline driver; disabled) |
| Ethernet | ZX279128S Ethernet switch/GMAC with 4 internal GEPHY ports (MDIO addresses 10–13), 4×GE RJ45 |
| FXS SLIC | Silicon Labs Si3218x ProSLIC via ZX279128S SSP (`0x9a105000`) + TDM/PCM (`0x9a106000`), RJ11 port |
| USB | DWC2 HS OTG (`0x09000000`) and DWC3/xHCI (`0x09100000`, USB 3.0 SuperSpeed); xHCI works, DWC2 does not probe |
| CPU platform | `zte,zx279128s-smp` / DTS `compatible = "skyworth,sk-d743s", "zte,zx279128s"` |

Stock software versions observed: Linux `4.1.25+` (Buildroot 2017.05), softversion `V1.1.0`, hardware version `V1.0`; U-Boot reports `2013.04-svn234745` while its product version string is `U-Boot 1.0.0 20221208151158`.

## Interfaces

| Interface | Description |
| --- | --- |
| Power | DC input (exact rating is not recorded in the port notes) |
| Ethernet | 4×GE RJ45; LAN1–LAN3 are LAN, physical LAN4 is the WAN (DHCP client) in the default OpenWrt configuration |
| Fiber | 1×GPON (GN25L95 BOB); no driver and not enabled, laser/TX off by policy (no GPON OLT registration performed) |
| Phone | 1×RJ11 FXS |
| USB | xHCI host (USB 3.0 SuperSpeed + HS root hubs); DWC2 HS OTG controller present but failing probe; external port count/usage not recorded as physically tested |
| Wi-Fi | 2.4 GHz MT7603EN + 5 GHz MT7613BEN (MT7663), both APs bridged to `br-lan` by default |
| Serial | UART0 at `0x94404000`, `ttyAMA0`, 115200 8N1, 3.3 V TTL; connector location/pinout is not documented in the port notes |
| LEDs | Front panel: Power, PON registration, optical LOS, Wi-Fi (GPIO-driven) + LAN1, LAN2, LAN3, LAN4/WAN1 (hardware link-driven); three unpopulated LED footprints silkscreened `phone`/`USB1`/`USB2` |
| Buttons | Only four unconfirmed input candidates (GPIO 49/62/15/21); roles and polarities not confirmed, no button nodes enabled |

## LEDs and buttons

The front panel has eight fitted LEDs plus three unpopulated LED footprints. GPIO mapping was confirmed on the real unit on 2026-12-24 by driving the GPIOs through sysfs and checking the panel (low = lit, matching stock initialization `gpio6=0`, others high).

| Panel label | GPIO (bank/line) | Linux GPIO | Active level | Current status / OpenWrt behavior |
| --- | --- | ---: | --- | --- |
| Power | GPIO6 (bank0 line6) | 518 | Low | Confirmed lit; initial state on. Not yet in DTS |
| PON registration | GPIO40 (bank2 line8) | 552 | Low | Confirmed; initial state off. Not yet in DTS |
| Optical LOS | GPIO41 (bank2 line9) | 553 | Low | Confirmed; initial state off. Not yet in DTS |
| Wi-Fi | GPIO53 (bank3 line5) | 565 | Low | Confirmed; initial state off. Not yet in DTS |
| Unpopulated pad (`phone`/`USB1`/`USB2` silkscreen) | GPIO12 (bank0 line12) | 524 | Low (candidate) | No LED soldered; exact pad-to-GPIO pairing not confirmed |
| Unpopulated pad (`phone`/`USB1`/`USB2` silkscreen) | GPIO55 (bank3 line7) | 567 | Low (candidate) | No LED soldered; exact pad-to-GPIO pairing not confirmed |
| Unpopulated pad (`phone`/`USB1`/`USB2` silkscreen) | GPIO61 (bank3 line13) | 573 | Low (candidate) | No LED soldered; exact pad-to-GPIO pairing not confirmed |
| LAN1, LAN2, LAN3, LAN4/WAN1 | Ethernet switch/PHY link hardware | — | Link-driven | Each lights when a cable is connected to the matching port (user-verified); WAN1 on with the active WAN link, LAN1–3 off while unlinked |

LED notes:

- **No LED nodes are currently defined in DTS**; `01_leds` has no SK-D743S entries. The 2026-12-24 test was manual, was reverted to the initial state (Power on; PON/LOS/Wi-Fi off), and all test GPIOs were unexported. A future `gpio-leds` node should enable only the four populated GPIO LEDs (GPIO6/40/41/53).
- The three unpopulated footprints are labelled `phone`, `USB1` and `USB2`; because no LEDs are soldered, their one-to-one assignment to GPIO12/55/61 is not confirmed.
- LAN LEDs are controlled by the Ethernet link hardware, not by these GPIOs.
- **Buttons**: stock board data exposes four input/key candidates — GPIO62, GPIO15, GPIO21 and GPIO49 — but their roles, active levels and pull configuration are unconfirmed. No `gpio-keys` nodes are enabled, and the `gpio-zx279128s` driver does not implement GPIO interrupts yet (polling only).

## Debug UART

- **UART**: UART0 at `0x94404000`, ZTE PL011-compatible, `ttyAMA0`, GIC_SPI 11 (Linux IRQ 43).
- **Parameters**: `115200 8N1`, 3.3 V TTL, no flow control. The host-side test setup used `/dev/ttyUSB0` at `115200 8N1`.
- **Kernel console**: `console=ttyAMA0,115200n8 earlycon=zxuart,0x94404000 rdinit=/init` with `CONFIG_CMDLINE_FORCE=y`.
- **Connector location/pinout**: not documented in the current port notes; verify TX/RX/GND with a meter before connecting.

The UART carries the bootheader/secondboot/U-Boot output and the Linux console. The stock firmware briefly prints `skyworth login:` during early boot and disables serial login after startup. In U-Boot, sending a carriage return (0x0d) during the 1-second autoboot countdown stops the boot and enters the passwordless `=>` CLI. The printed `Hit 1 to upgrade software version` string is unwired in this U-Boot build; only CR is accepted.

## Boot and image format

- **Bootloader**: not replaced. `mtd1` (`u-boot`, 2 MiB at `0x0`) contains the ZXIC bootheader, secondboot and **U-Boot 2013.04-svn234745** (Dec 08 2022), a version block at `0x7a000`, and a single 128 KiB U-Boot environment at offset `0x180000` with no backup copy. Never erase or overwrite `mtd1`; a damaged bootloader requires an external SPI NAND programmer and a full backup.
- **Slot selection**: U-Boot scans `kernel0` (`0x00200000`) and `kernel1` (`0x02200000`) in 128 KiB steps, validates the slot header magic and CRC32s, then reads `BootImageNum=0x0000000X` from the first 4 KiB of `others` (`mtd7`, `0x04200000`). Only `0` (slot 0) and `1` (slot 1) are accepted; missing/invalid values default to slot 0.
- **Fallback behavior**: on a slot read error, bad magic, bad header CRC or bad uImage CRC, U-Boot retries the other slot once. There is **no bootcount/watchdog fallback**: if the kernel loads but panics or hangs, U-Boot does not switch slots and manual recovery through the serial prompt is required.
- **Environment side effect**: when the selected slot/`BootImageNum` changes, U-Boot updates `versioninfo` and runs `saveenv`, erasing and rewriting the single `0x180000–0x19ffff` block. Keep stable power during the first slot switch; never rely on `/proc/skubootenv` to edit `versioninfo`.
- **Stock upgrade tooling**: do not use stock `siupgrade switchver` for minimal slot switching — it also rewrites `OsgiPartion`/`PhappPartion` and tagparam files.

### Kernel slot header (0x1e0) + Legacy uImage

Both stock slots and OpenWrt slot images use the same wrapper:

| Offset | Field | Value / meaning |
| ---: | --- | --- |
| `0x00–0x0f` | Magic | `99999999 44444444 55555555 aaaaaaaa` (4×LE32) |
| `0x24–0x2b` | Version string | Stock `V1.0.0` / `V1.1.0`; OpenWrt images use `OWRT` |
| `0x54` | Total slot length | `0x1e0 + uImage length` |
| `0x58` | uImage length | Includes the 0x40-byte Legacy uImage header |
| `0x5c` | uImage offset | `0x1e0` |
| `0x60` | uImage CRC32 | CRC32 over the complete uImage (header + payload), LE |
| `0x64` | Status | `0` (non-zero makes U-Boot report slot status 8) |
| `0x68` | Duplicate total length | Same as `0x54` |
| `0x118` | Slot header CRC32 | CRC32 over header bytes `0x14..0x117` (260 bytes), LE |
| `0x11c–0x12b` | Timestamp | 14 ASCII digits `YYYYMMDDHHMMSS`, NUL-padded |
| `0x12c` | Flag source | `0` |
| `0x130` / `0x134` | Flag source | `0xffffffff` / `0xffffffff` → U-Boot flags `0x83` |
| `0x138` | Template field | `0x10000000` (stock template; preserved) |

- The uImage at `+0x1e0` is a standard Legacy uImage (`os=Linux`, `arch=ARM`, `type=Kernel`, `comp=none`). Normal slots use Load/Entry `0x40008000`; the OpenWrt initramfs RAM-boot image uses **`0x48008000`** because loading at `0x40008000` would overwrite U-Boot network buffers around `0x41000000`/`0x41800000`. The working boot path copies the uImage to `0x48008000`.
- `target/linux/sanechips/image/sk_slot.py` implements `pack`, `check`, `info`, `others-get` and `others-set`. For OpenWrt it generates the `OWRT` header from the stock `kernel1` template; the regenerated stock `V1.1.0` header matches `mtd6.bin[0:0x1e0]` byte-for-byte, and `others-set` changes only the 8 hex digits of `BootImageNum`.
- The OpenWrt-only 6-MTD layout merges the former 32 MiB `kernel0` and 32 MiB `kernel1` into one 64 MiB `kernel` partition; U-Boot still scans raw slot 0 (`0x00200000`) and slot 1 (`0x02200000`) at their fixed offsets and reads the slot 0 image from `+0x1e0` at the partition front. The slot image must stay within 32 MiB (currently 12,706,628 B for the 6-MTD image) so it does not overwrite the preserved stock slot 1 raw bytes at `kernel+0x2000000` (called `kernel1` only in the stock layout; 6-MTD has no separate `kernel1` partition).

### Stock partitions (15 Linux MTDs, all erase blocks 128 KiB)

| MTD | Name | Offset | Size | Notes |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `whole flash` | `0x00000000` | 256 MiB | Read-only linear view across the full NAND (not described in the OpenWrt DTS) |
| mtd1 | `u-boot` | `0x00000000` | 2 MiB | bootheader + secondboot + U-Boot + version block + env; **never touch** |
| mtd3 | `kernel0` | `0x00200000` | 32 MiB | Stock `V1.0.0`, originally inactive; now front ~12.7 MiB overwritten by the OpenWrt slot 0 image |
| mtd6 | `kernel1` | `0x02200000` | 32 MiB | Stock `V1.1.0`, original active slot; raw bytes preserved at `kernel+0x2000000` in the 6-MTD merged `kernel` partition |
| mtd7 | `others` | `0x04200000` | 6 MiB | ASCII parameters (`BootImageNum`, `OsgiPartion`, …); no CRC/signature |
| mtd2 | `parameter tags` | `0x04800000` | 4 MiB | Per-unit parameters including factory MAC at `0x3c18b2`; preserved read-only in OpenWrt |
| mtd5 | `usercfg` | `0x04c00000` | 8 MiB | Stock JFFS2 config (device-specific; not in the repo) |
| mtd4 | `middleware` | `0x05400000` | 4 MiB | Stock middleware JFFS2 |
| mtd8 | `wlan` | `0x05800000` | 4 MiB | Stock JFFS2 Wi-Fi calibration: `MT7603E.bin` (512 B), `MT7613E_EEPROM.bin` (1536 B) |
| mtd9 | `phoneapp` | `0x05c00000` | 2 MiB | Stock application slot; merged into `rootfs_data` in 6-MTD OpenWrt |
| mtd13 | `phoneapp1` | `0x05e00000` | 2 MiB | Stock upgrade module; merged into `rootfs_data` in 6-MTD OpenWrt |
| mtd10 | `osgi` | `0x06000000` | 30 MiB | Stock OSGi slot; merged into `rootfs_data` in 6-MTD OpenWrt |
| mtd12 | `osgi1` | `0x07e00000` | 30 MiB | Stock OSGi slot; merged into `rootfs_data` in 6-MTD OpenWrt |
| mtd11 | `plugin_data` | `0x09c00000` | 96 MiB | Stock data/plugin JFFS2 (device-specific; not in the repo); merged into `rootfs_data` in 6-MTD OpenWrt |
| mtd14 | `awifi` | `0x0fc00000` | 4 MiB | Stock awifi partition; merged into `rootfs_data` in 6-MTD OpenWrt |

A full read-only backup (two full 256 MiB data dumps, a 285,212,672-byte OOB-inclusive raw dump and 14 per-partition dumps) was taken before any flash write and is kept private with the device's credentials. The current 6-MTD OpenWrt erased and reclaimed the six stock tail partitions `phoneapp`..`awifi` as `rootfs_data`, and no longer maps `usercfg`/`middleware`, but the stock backups remain complete.

### OpenWrt layout (current, 6 Linux MTDs, all erase blocks 128 KiB)

| MTD | Name | Offset | Size | Notes |
| ---: | --- | ---: | ---: | --- |
| mtd0 | `u-boot` | `0x00000000` | 2 MiB | Stock bootloader, read-only, never written (SHA-256 `6a81ca60...`) |
| mtd1 | `kernel` | `0x00200000` | 64 MiB | Merged former `kernel0`+`kernel1`; U-Boot still reads the slot 0 image from `+0x1e0` at the partition front (current 6-MTD image 12,706,628 B); stock `kernel1` raw bytes preserved at `+0x2000000` (SHA-256 `c920e70e...`) |
| mtd2 | `others` | `0x04200000` | 6 MiB | `BootImageNum=0x00000000`; slot switching changes only the byte at offset 22 in the first 128 KiB block |
| mtd3 | `parameter_tags` | `0x04800000` | 4 MiB | Factory MAC base at `0x3c18b2` (LAN) and base+1 (WAN) via `nvmem-layout`/`mac-base`; read-only |
| mtd4 | `wlan` | `0x05800000` | 4 MiB | Wi-Fi calibration source, mounted read-only on demand by the firmware hotplug helper |
| mtd5 | `rootfs_data` | `0x05c00000` | 164 MiB | UBI + UBIFS: `rootfs_data` volume 153.5 MiB, `/overlay` 139.9 MiB (~135 MiB free) |

- The former `phoneapp`/`phoneapp1`/`osgi`/`osgi1`/`plugin_data`/`awifi` (164 MiB total) were erased and merged into the `rootfs_data` UBI partition; full stock backups remain in local private storage.
- The former `usercfg`+`middleware` region `0x04c00000..0x05800000` (12 MiB) is an unmapped gap: no partition is defined, Linux cannot see it, and it is not actively erased.
- 6-MTD OpenWrt has **no separate `kernel1` partition**: there is only the 64 MiB `kernel` partition, and the current custom firmware slot image occupies only its front ~12.7 MiB; `kernel+0x2000000` holds only preserved raw bytes from stock slot 1 (not used by the running firmware and not a Linux MTD).
- The slot image must stay within 32 MiB; otherwise it would overwrite the preserved stock slot 1 bytes at `kernel+0x2000000`. Normal flashing/updates only cover the valid image range at the front of `kernel`.
- On first boot with `rootfs_data` starting empty (all `0xff`), `/lib/preinit/81_sk_overlay` runs `ubiformat`, attaches UBI, creates the `rootfs_data` volume and mounts it through `mount_root`. Untouched non-blank, non-UBI data (no `UBI#` magic) makes it refuse to write and stay RAM-only, so stock tail partitions must be erased before upgrading from stock. Verified result: `/dev/ubi0_0` mounted at `/overlay` (`overlayfs:/overlay /`), 153.5 MiB volume and 139.9 MiB UBIFS overlay (135.1 MiB free); files written under `/etc` persist across reboot. The preinit hook creates UBI device nodes manually because `/dev` is a tmpfs at that stage.

## OpenWrt / ImmortalWrt support

The validated platform is **ImmortalWrt 25.12.2 (`r38135-0c4cd0f9920a`), Linux 6.12.103**, target `sanechips/generic`, device profile `skyworth_sk-d743s`, DTS `zx279128s-skyworth-sk-d743s.dts`, with `compatible = "skyworth,sk-d743s", "zte,zx279128s"`. The target uses `CPU_TYPE:=cortex-a9`, no FPU feature and `CONFIG_SOFT_FLOAT=y` (CPU has no VFP/NEON).

| Repository / branch | Kernel | Status |
| --- | --- | --- |
| [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) fork; local branch `sk-d743s-port` (`/home/hsy/project/nas/op/sk-d743s-port`) | 6.12.103 | Built and validated on this unit (currently running) |

Port commit history on `sk-d743s-port` (above base ImmortalWrt `v25.12.2`, commit `4fc16f2`):

| Commit | Purpose |
| --- | --- |
| `0f6c455` | Add ZX279128S target and SK-D743S skeleton |
| `e282563` | Integrate slot image, REA fixes and guarded A/B update |
| `de530a6` | Fix early timer panic and ZX PL011 console |
| `5fb1c4e` | Enable devtmpfs |
| `424faf4` | Enable network, WAN access and UBI overlay |
| `af996c1` | Add FXS TDM/Si3218x driver and Asterisk VoIP |
| `e3304ae` | Register FXS gateway to PBX extension 2001 |
| `adcb90d` | Phase 1: OpenWrt-only 7-MTD layout, tail merged into 164 MiB UBI `rootfs_data` |
| `09268ed` | Phase 2: merge `kernel0`+`kernel1` into 64 MiB `kernel`, final 6-MTD layout |
| `1af4055` | Enable 6-MTD sysupgrade and LuCI Web upgrade |
| `33ecce5` | FXS FSK Caller ID after first ring (current) |

A prototype branch `sk-d743s-slotb` (`1b4e3d7`) contains the original 0x1e0 slot packer and guarded A/B sysupgrade logic; it was integrated into `sk-d743s-port`.

### Drivers

| Component | Chip / hardware | Driver | Status |
| --- | --- | --- | --- |
| CPU / SMP / GIC / L2C / timer | 2× Cortex-A9 (no VFP/NEON), PL310 256 KiB | ZX279128S platform/SMP (PR #25469 backport), soft-float | ✅ 2 CPUs up, L2C and global timer work |
| UART console | ZX279128S UART0 @ `0x94404000` | ZTE PL011 `vendor_zte` + patches 001/029/030/031 | ✅ `earlycon` and `ttyAMA0` work |
| Clock / reset / reboot | topcrm, crm2, lsp0crpm, lsp1crpm | `clk-zx279128s`, `syscon-reboot` | ✅ |
| GPIO / pinctrl | 6 GPIO banks, pinctrl-single | `gpio-zx279128s`, `pinctrl-single` | ✅ GPIOs work; GPIO interrupts not implemented |
| SPI NAND | Winbond W25N02KV 256 MiB | `spi-zx` + `spi-nand` + UBI/UBIFS | ✅ 6 MTD partitions (validated via 7-MTD intermediate); persistent UBI overlay |
| PCIe | 2 DWC root ports (PCIe0/1) | `pcie-zx279128s` + `phy-zx279128s-pcie` | ✅ Both links up; independent active-low reset GPIO52/54 |
| 2.4 GHz Wi-Fi | MT7603EN (`14c3:7603`) | `mt7603e` / mt76 + EEPROM fallback | ✅ AP up, stock calibration loaded |
| 5 GHz Wi-Fi | MT7613BEN as MT7663 (`14c3:7663`) | `mt7615e` / mt76 + MT7663 AP firmware | ✅ AP up, stock calibration loaded |
| Ethernet / switch | ZX279128S switch + 4 internal GEPHY | `zx279128s-eth` (phylink/switchdev) + `mdio-zx279128s` | ✅ LAN1–3 + WAN (LAN4), 1 Gbps link and DHCP |
| USB xHCI | DWC3/xHCI @ `0x09100000` | `dwc3-of-simple` (patch 025) + `xhci-plat` | ✅ Root hubs register (USB 3.0 SuperSpeed); physical device test not recorded |
| USB DWC2 | HS OTG @ `0x09000000` | `dwc2` | ⬜ Probe fails: `Bad value for GSNPSID: 0x00000000` |
| FXS | Si3218x ProSLIC + ZX279128S SSP/TDM | `kmod-sk-fxs` (`package/kernel/sk-fxs`) | ✅ Line/voice/FXS works |
| VoIP userspace | — | Asterisk 23.1.0 + `asterisk-chan-en75xx` + `sk-d743s-voip` | ✅ Local tests and PBX extension 2001 work |
| 2.4/5 GHz calibration | Stock `wlan` JFFS2 files | `11-mt76-caldata` + mt76 patch 102 + mt76 patch 101 | ✅ `MT7603E.bin`/`MT7613E_EEPROM.bin` extracted read-only; stock BSSIDs preserved |
| GPON MAC / TM / NPP / PP / IDM | ZX279128S GPON block | None | ⬜ Disabled placeholders only |
| Optical BOB | GN25L95 @ I2C `0x51` | None (I2C controller driver also missing) | ⬜ Not implemented; laser/TX not enabled |
| OMCI | — | None | ⬜ Not implemented |
| LEDs | GPIO (4 fitted LEDs + 3 pads) | gpio-leds package present; no board nodes | 🟡 Mapping confirmed 2026-12-24; not yet in DTS/persistent triggers |
| Buttons | 4 input candidates | No board nodes; gpio-keys-polled not wired | ⬜ Roles/polarities unconfirmed |
| I2C / temperature / watchdog | ZX279128S I2C, temp sensor, WDT | None (syscon-reboot used; WDT disabled) | ⬜ Disabled placeholders |
| sysupgrade | — | `platform.sh` SK-D743S validation + `sk_slot.py` | ✅ Single-`kernel` sysupgrade and LuCI Web upgrade verified on hardware (layout/CRC/read-back, keeps `BootImageNum=0`) |

### Key board-level fixes

- **ARM global timer panic**: `CONFIG_ARM_GT_INITIAL_PRESCALER_VAL=0` caused a `udf` divide-by-zero panic in `time_init` (`global_timer_of_register`). Fixed by setting it to `1` (`de530a6`).
- **ZX PL011 console silence**: after `printk: legacy console [ttyAMA0] enabled`, `pl011_console_write()` disabled the ZX UART working clock and output stopped. Patch 031 keeps the `vendor_zte` console clock enabled (one `clk_enable()` in setup, no per-write toggling), patch 030 adds TX wait timeouts, and patch 029 adds `earlycon=zxuart,0x94404000`; `CONFIG_CMDLINE_FORCE=y` sets the console/`rdinit=/init` cmdline.
- **devtmpfs required**: `CONFIG_DEVTMPFS=y` and `CONFIG_DEVTMPFS_MOUNT=y` are forced in the target config and build config (`5fb1c4e`); boot and ubusd require it.
- **Rootfs permissions**: keep tracked files at 0644/0755 (umask 0022). A 0066 umask checkout produced 0600 `/etc/passwd`/`/etc/group`, making `ubusd` fail and stalling procd at `- ubus -`.
- **PCIe reset model**: stock `wifi_pcie_reset()` uses independent active-low pulses on GPIO52 (`gpio3` line4) for PCIe0/MT7613 and GPIO54 (`gpio3` line6) for PCIe1/MT7603, with no separate enable line. The DWC driver was adapted from the H3600 shared reset+enable model to per-controller reset GPIOs.
- **L2C/PCIe deadlock**: `CONFIG_CACHE_L2X0_IO_LOCK=y` plus mt76 patch 101 serialize PCIe register reads with outer-cache maintenance to avoid ZX279128S L2C-310 deadlocks.
- **Wi-Fi calibration**: the stock `wlan` JFFS2 partition holds `MT7603E.bin` (512 B, magic `0376`) and `MT7613E_EEPROM.bin` (1536 B, magic `6376`). The firmware hotplug helper `11-mt76-caldata` mounts `wlan` read-only and extracts them to `/lib/firmware/mediatek/mt7603_eeprom.bin` and `mt7663_eeprom.bin`; mt76 patch 102 provides a `request_firmware()` fallback when no valid DT EEPROM is present. Both radios come up with the stock calibration and BSSID.
- **USB xHCI glue**: 6.12 has no `dwc3-generic-plat`; patch 025 adds `zte,zx279128s-dwc3` to `dwc3-of-simple`, with a vendor-style parent/child DTS node and topcrm clocks/resets.
- **Ethernet MAC and WAN role**: factory base MAC is read from `parameter_tags` offset `0x3c18b2` via `nvmem-layout`/`mac-base`; LAN uses base, WAN uses base+1. Port 3 (physical LAN4) is configured as WAN with DHCP; `02_network` sets `lan1 lan2 lan3` + `wan`.
- **WAN management**: `99-sk-wan-access` opens the firewall WAN zone input, removes the dropbear LAN-only bind, and sets `uhttpd` `rfc1918_filter=0`; HTTP/LuCI and SSH were verified reachable via the WAN address. This is intentional for lab management — restrict it and set a root password for deployment.
- **Persistent overlay**: `/lib/preinit/81_sk_overlay` formats a blank `rootfs_data` (164 MiB) as UBI, attaches it, creates the `rootfs_data` volume, creates the required `/dev` nodes and hands off to `mount_root`; existing UBI volumes are reused without reformatting.
- **FXS PCM calibration**: `ProSLIC_PCMTimeSlotSetup(ch, 1, 1)` (1 PCLK skew after the TDM frame start) is required for correct 16-bit linear PCM; TDM timeslot words are big-endian and the driver swaps them to little-endian signed 16-bit mono at 8 kHz in 10 ms frames. Digital loopback matched samples exactly with zero overruns/underruns/DMA errors.
- **FXS boot race**: `sk-d743s-voip.init` waits for `/dev/en75xx-fxs0`, fixes permissions `root:asterisk 0660`, starts Asterisk and retries `module load chan_en75xx.so` until `en75xx show lines` responds.

### Peripheral status

- ✅ Works
- 🟡 Partial / limited validation
- ⬜ Not implemented / disabled

| Peripheral | Status | Notes |
| --- | --- | --- |
| CPU / 512 MiB DDR4 | ✅ | Dual Cortex-A9 SMP, soft-float userspace, L2C and global timer work |
| SPI NAND / MTD / UBI | ✅ | W25N02KV, 6 MTD partitions (validated via 7-MTD intermediate), 139.9 MiB UBIFS overlay persists across reboot |
| 4×GE ports | ✅ | LAN1–3 + LAN4/WAN, 1 Gbps full duplex, WAN DHCP, stable MAC |
| 2.4 GHz Wi-Fi | ✅ | MT7603E AP on `br-lan`, stock calibration from `wlan`, default open SSID `ImmortalWrt` |
| 5 GHz Wi-Fi | ✅ | MT7613BEN/MT7663 AP on `br-lan`, stock calibration, default open SSID `ImmortalWrt` |
| LAN LEDs | ✅ | Hardware link-driven; user verified each of LAN1–LAN4/WAN1 lights when connected |
| GPIO LEDs | 🟡 | GPIO6/40/41/53 mapping confirmed and tested manually; not yet in DTS |
| LED trigger config | ⬜ | No `gpio-leds` or UCI LED triggers defined yet; 3 pads unused |
| Buttons | ⬜ | Four input candidates (GPIO49/62/15/21) unconfirmed; no key nodes |
| USB xHCI | ✅ | Host controller and root hubs (USB 3.0 SuperSpeed/HS) register; no physical device test recorded |
| USB DWC2 | ⬜ | Probe fails with `Bad value for GSNPSID: 0x00000000` |
| FXS phone port | ✅ | Si3218x ProSLIC initialized (`ProSLIC_Init ret=0`, VBAT ~58.6–58.7 V), `/dev/en75xx-fxs0` idle/ring transitions, zero DMA errors; user confirmed the physical analog handset test passed |
| Asterisk / VoIP | ✅ | Local 600 Echo, 601/700 routes, SIP PBX extension 2001 Registered; inbound/outbound signaling and 150/150 packet Echo RTP verified |
| LuCI / uhttpd / SSH | ✅ | HTTP/LuCI login page and SSH reachable over WAN; root password is empty by default |
| Persistent overlay (`/overlay`) | ✅ | 164 MiB `rootfs_data` UBI/UBIFS, auto-ubiformat on first boot (153.5 MiB UBI volume, 139.9 MiB overlay), writes survive reboot |
| sysupgrade | ✅ | Verified 2026-12-25 via LuCI upload of `squashfs-sysupgrade.bin` → `--test` → actual flash/reboot; overlay/config/PBX preserved, `BootImageNum=0`; single `kernel` has no A/B fallback |
| GPON optical / BOB | ⬜ | GN25L95 at I2C `0x51` has no driver; I2C controller driver absent |
| GPON MAC / uplink | ⬜ | No GPON MAC/TM/NPP/PP/IDM driver; optical uplink not enabled |
| OMCI | ⬜ | Not implemented; no POTS UNI creation |
| Temperature / watchdog / I2C | ⬜ | Nodes kept disabled; `syscon-reboot` used for reset; no hardware watchdog |

### Firmware artifacts (2026-12-26, ImmortalWrt 25.12.2, 6-MTD)

```text
sk-d743s-6mtd.uImage (6-MTD slot image)
  12,706,628 B  sha256 f792a0990d5734f7ae33ddb2484633375a6a3290e6f358fdda32e12a8156366c
sk-d743s-6mtd-sysupgrade.bin (Web/LuCI sysupgrade tar)
  22,886,681 B  sha256 f4ab7cc1d433812a134415c0ef6e9d3429a32036979dd762607bf88756c724ae
```

- `sk_slot.py check`: `OK: version=OWRT timestamp=20260906080336 total=0xc1e344 uimage=0xc1e164 uimage_crc=0xbcfa5a04 header_crc=0x18142452 load=0x48008000 entry=0x48008000`.
- The 6-MTD + Web/LuCI sysupgrade path has been verified on hardware: on 2026-12-25 via full LuCI Web upgrade with the `1af4055` build, and on 2026-12-26 with the current `33ecce5` build (12,706,628 B, `f792a099...`) via SSH `/sbin/sysupgrade /tmp/firmware.bin` (serial: `SK-D743S: writing single kernel partition (12706628 bytes)`, `SK-D743S: kernel written and verified; BootImageNum=0`). After reboot `LAYOUT_OK`, 6 MTDs, `BootImageNum=0`, overlay/config/Asterisk config hashes/PBX extension 2001/FXS were preserved and `/rom` matched running module hashes. This build adds multi-standard FSK Caller ID: Bell 202 (Bellcore/China), V.23 (ETSI/BT), MDMF/SDMF, and after-ring / DT-AS / line-reversal+DT-AS / RP-AS timing selectable via `cid_standard` in `/etc/asterisk/en75xx.conf` (see `en75xx.conf.sample`). Auto time correction was confirmed on a real Philips HCD1888(31)TSD phone via incoming calls (2026-12-26 12:41 and 12:45 after flashing this image); V.23/SDMF waveforms were also verified by PCM RX logic.
- The `squashfs-sysupgrade.bin` tar contains `sysupgrade-skyworth_sk-d743s/{CONTROL,kernel,root}`. Its `kernel` member is byte-identical to the standalone initramfs slot image (SHA-256 `f792a099...`); the squashfs `root` member is carried but not mounted by the U-Boot boot path (persistence comes from the `rootfs_data` UBI overlay). Web upgrade entry: LuCI System → Backup/Flash Firmware, keep-settings checked by default.
- Stock `kernel1` raw bytes remain byte-identical at the merged `kernel` partition `+0x2000000` (SHA-256 `c920e70ee15aa5df98ace09db9586b075e884697b647f7017e5b30e290dfebc9`), but it is no longer a separate MTD/recovery slot; `others` holds `BootImageNum=0x00000000`.

## Flashing and recovery

> One-shot flashing: **[FLASHING.md](FLASHING.md)**. Manual commands, principles, PBX restore and troubleshooting: **[MANUAL.md](MANUAL.md)** (separate manual procedure, no script).

### Stock-to-custom zero-disassembly upgrade path (validated on hardware 2026-12-24)

Upgrading from the stock firmware to 6-MTD OpenWrt has been validated end-to-end via route A, without relying on the stock Web firmware-upgrade package and without rewriting the stock U-Boot:

1. In a stock Web administrator session, submit the Telnet configuration page to enable LAN Telnet (LAN port 23 only, WAN Telnet off); log in to the stock shell over Telnet and escalate to root.
2. Transfer the 6-MTD slot image, padded to a 128 KiB erase-block boundary, to `/tmp` on the device and verify its SHA-256.
3. On the stock `kernel0` (raw slot 0 at `0x00200000`), erase/write only the blocks covered by the image (currently 97 blocks = `0xc20000` bytes), then read back and verify SHA-256/slot header.
4. Unmount the stock JFFS2 mounts on the tail partitions first, then erase the six stock partitions `phoneapp`, `phoneapp1`, `osgi`, `osgi1`, `plugin_data` and `awifi` (164 MiB total) and confirm the whole range is `0xff`, so the first OpenWrt boot's preinit can auto-`ubiformat` the 164 MiB `rootfs_data`.
5. Read the first 128 KiB of `others`, change **only** the `BootImageNum` byte at offset 22 from `'1'` to `'0'`, write the block back, verify it, then `sync; reboot`.
6. U-Boot loads 6-MTD OpenWrt from slot 0 and runs one automatic `saveenv` into the single 128 KiB env block at `mtd1+0x180000`. The first boot formats `rootfs_data` as UBI/UBIFS; to keep existing OpenWrt configuration/PBX credentials, restore the old overlay's configs, credentials and firmware files into the new `/overlay` and reboot.

This path only writes the `kernel0` slot (front ~12.7 MiB of `kernel`), the first block of `others`, and the stock tail application partitions; it does not write `u-boot`, `parameter_tags`, or `wlan`, and keeps the stock slot 1 raw bytes at `kernel+0x2000000` (stock-layout name `kernel1`). The full research notes, commands and logs live locally under `port-sk-d743s/STOCK-TO-CUSTOM-UPGRADE.md` and `logs/flash/15*–18*` (not part of this public repository).

### Alternative installation flow (UART / U-Boot / TFTP)

1. Connect the UART (`115200 8N1`), power-cycle, and send **CR** during the 1-second U-Boot countdown to enter the passwordless `=>` prompt. Set networking in RAM only and do **not** `saveenv()`: `setenv ipaddr <device-ip>`, `setenv serverip <tftp-server-ip>`, `setenv netmask 255.255.255.0`.
2. Load the slot image into RAM over TFTP and boot it without writing flash: `tftp 0x44000000 <uImage>` then `bootm 0x440001e0` (slot images carry their own `+0x1e0` uImage).
3. From the RAM-booted OpenWrt initramfs, verify that a full stock backup is available. For the 6-MTD layout, write the 6-MTD image to the front of slot 0 (the 64 MiB `kernel` partition or the start of stock `kernel0`); the image must be ≤32 MiB. Erase the stock tail partitions so `rootfs_data` is blank and preinit can auto-format it.
4. Change `BootImageNum` to `0` in the first 128 KiB block of `others` (only the last hex digit byte at offset 22), verify the read-back and reboot. The first slot switch triggers a one-time `saveenv` in the single 128 KiB env block, so keep power stable. On first boot, `/lib/preinit/81_sk_overlay` formats blank `rootfs_data` (164 MiB) as UBI and mounts `/overlay`.

### sysupgrade / Web upgrade (verified on hardware)

`target/linux/sanechips/base-files/lib/upgrade/platform.sh` implements the SK-D743S 6-MTD upgrade logic: check `kernel` 64 MiB, `others`, and `rootfs_data` geometry plus 128 KiB erase block; validate slot header magic/length/header CRC/uImage CRC and require slot image total ≤32 MiB; extract the `kernel` member from the sysupgrade tar, write it to the single `kernel` partition, verify by reading back from NAND, rewrite `others` only if `BootImageNum` is not already 0, then reboot. The `rootfs_data` overlay is untouched, preserving configuration.

- **Web/LuCI upgrade verified on hardware (2026-12-25, `1af4055` build)**: upload `sk-d743s-6mtd-sysupgrade.bin` via LuCI to `/tmp/firmware.bin`; `sysupgrade --test` and `system.validate_firmware_image` via `/cgi-bin/luci/admin/ubus` pass (`valid:true`, `allow_backup:true`), then actual `/sbin/sysupgrade /tmp/firmware.bin` via the same LuCI RPC endpoint succeeds. Serial confirmed `SK-D743S: writing single kernel partition (12700516 bytes)` and `kernel written and verified; BootImageNum=0`; after reboot the overlay marker, Asterisk config hashes, PBX extension 2001, FXS, 6-MTD layout and `LAYOUT_OK` all persisted/worked.
- **Current image upgrade verified again (2026-12-26, `33ecce5` build)**: `/sbin/sysupgrade --test /tmp/firmware.bin` passed and `/sbin/sysupgrade /tmp/firmware.bin` succeeded; serial confirmed `SK-D743S: writing single kernel partition (12706628 bytes)` and `kernel written and verified; BootImageNum=0`. After reboot `LAYOUT_OK`, 6 MTDs, overlay/Asterisk config hashes/PBX 2001/FXS persisted, `/rom` matched running modules, and the Philips phone auto-time-sync was confirmed on hardware.
- No `allow-sysupgrade` lock; validated 6-MTD sysupgrade images are accepted directly.
- The single-`kernel` layout has no OpenWrt dual-slot A/B or bootcount/health fallback; U-Boot only retries the other slot once on invalid header/uImage CRC, so a hung/panicking kernel still requires serial recovery.

### Recovery

- **Enter U-Boot CLI**: serial 115200 8N1, send CR within the 1-second countdown. There is no password.
- **RAM-boot without writing flash**: `tftp 0x44000000 <slot-image-or-stock-slot1-image>` then `bootm 0x440001e0` (slot images carry their own `+0x1e0` uImage). A read-only `mtddebug read other` was verified in the U-Boot CLI (write syntax was not exercised).
- **Returning to stock**: a complete stock restore requires writing back stock `kernel0`/`kernel1`/`others` plus the `usercfg`/`middleware`/`phoneapp`/`osgi`/`plugin_data`/`awifi` data partitions (full stock backups are kept locally and privately); a temporary recovery-helper image was used on hardware to restore every partition. Only changing `BootImageNum` back to `1` makes U-Boot select the stock `kernel1` bytes still present in slot 1, but because 6-MTD OpenWrt reclaimed the tail application/data partitions as `rootfs_data`, that alone does not restore the complete stock application data.
- **Safety limits**: `mtd1`/bootloader is never written by this port and must not be erased (corruption requires an external SPI NAND programmer and the offline backup). The U-Boot environment is a single 128 KiB block with no backup; avoid power loss during the first `saveenv` and keep `mtd1` backed up. Do not use `nand scrub`; avoid stock upgrade commands with side effects (`siupgrade switchver`, `fw_flashing`).

## Issues and unimplemented features

- **GPON / OMCI / laser**: the ZX279128S GPON MAC/TM/NPP/PP/IDM, OMCI and GN25L95 BOB (I2C `0x51`, no I2C driver either) are not implemented. GPON is disabled by policy, the optical uplink is not used, and no laser/TX arm or OLT registration was performed. The gateway currently routes through LAN4-as-WAN only.
- **Stock-to-custom upgrade**: route A was validated on hardware on 2026-12-24; before upgrading directly from stock, the stock tail partitions must be unmounted/erased so `rootfs_data` is blank, otherwise 6-MTD preinit will not auto-format it. The first slot switch still carries the single env-block `saveenv` power-loss risk.
- **USB DWC2**: probe fails with `Bad value for GSNPSID: 0x00000000` (clock/reset/PHY investigation pending). xHCI root hubs register, but no USB peripheral/U-disk test is recorded.
- **LEDs not persisted**: the GPIO mapping is confirmed (2026-12-24), but no `gpio-leds` node or default trigger configuration exists in DTS/board.d yet. Only GPIO6/40/41/53 are fitted LEDs; the `phone`/`USB1`/`USB2` pads are unpopulated and their exact GPIO pairing is unknown.
- **Buttons**: four input GPIO candidates (49/62/15/21) are unconfirmed in role/polarity; the GPIO driver supports no interrupts, so any future key support must be polled.
- **sysupgrade has no A/B fallback**: Web/LuCI and CLI sysupgrade are verified; the single-`kernel` layout has no OpenWrt dual-slot A/B or bootcount/health fallback, so kernel hang/panic recovery remains manual via UART.
- **Security defaults**: root password is empty (OpenWrt default) and the default Wi-Fi APs (`ImmortalWrt`) are open. `99-sk-wan-access` intentionally exposes SSH/LuCI on the WAN interface. Set a root password, enable WPA2/3 and restrict WAN management before deployment.
- **VoIP/PBX credentials**: real PBX credentials are device-local in `/etc/asterisk/pjsip-credentials.conf` (`root:asterisk 0640`, included by `/etc/asterisk/pjsip.conf`), preserved by `keep.d`; the repository package ships only a placeholder file and must never contain real credentials. The local softphone endpoint 1001 and PBX extension 2001 exist; change default local credentials and configure any external SIP trunk separately. The PBX's `*43` feature returned an immediate `BYE` (cause 16) during testing, so sustained PBX echo media was not validated; registration, Digest auth, outbound INVITE/ACK, inbound `2001` ringing, local 600 Echo RTP (150/150 matched) and the user's real-handset FXS test passed.
- **Other unimplemented peripherals**: I2C controllers, temperature sensor and watchdog remain disabled/absent; `syscon-reboot` handles reboot.
- **Per-unit data**: MAC/serial (`parameter_tags`, `ri` if present elsewhere), Wi-Fi calibration (`wlan`), stock config (`usercfg`, `plugin_data`) and all SIP credentials are device-specific. Backups, firmware binaries and credentials must stay out of this public repository.

## References

- Local project documentation (workspace, outside this repository):
  - `port-sk-d743s/BACKUP-AND-IMAGE.md` — stock boot log analysis, MTD layout, backup and installation design
  - `port-sk-d743s/DRIVERS.md` — ZX279128S driver bring-up, DTS and kernel config notes
  - `port-sk-d743s/SLOT-B-PRELIM.md` — initial slot header/U-Boot evidence
  - `port-sk-d743s/SLOT-B-SAFE-BOOT.md` — slot format, safe A/B analysis and recovery
  - `port-sk-d743s/rea/REA-FINDINGS.md`, `port-sk-d743s/rea/CONSOLE-REA.md` — reverse-engineering evidence and console fix analysis
  - `port-sk-d743s/STOCK-TO-CUSTOM-UPGRADE.md` — stock Web/Telnet zero-disassembly upgrade route research and risk review
  - `port-sk-d743s/PORT-PLAN.md` — porting log, including network/UBI overlay, FXS/PBX extension 2001, 7/6-MTD re-layout, stock restore and the 2026-12-24 LED confirmation
  - `sk-d743s-port` — current build tree (`sk-d743s-port` branch, commits through `33ecce5`); `sk-d743s-slotb` — prototype branch (`1b4e3d7`)
- [alkaid-ops/immortalwrt](https://github.com/alkaid-ops/immortalwrt) — ImmortalWrt fork base
- [OpenWrt PR #25469 — ZTE ZX279128S target and drivers](https://github.com/openwrt/openwrt/pull/25469) — ZX279128S platform/clock/GPIO/PCIe/SPI/Ethernet reference
- [Zlion-Y/zte-e2631-openwrt](https://github.com/Zlion-Y/zte-e2631-openwrt) — same-SoC reference port and 6.12 backport notes
- [Zlion-Y/e2631-mainline-zx279128s](https://github.com/Zlion-Y/e2631-mainline-zx279128s) — same-SoC mainline bring-up reference
- [Sirherobrine23/airoha_voip](https://github.com/Sirherobrine23/airoha_voip) — `en75xx_voice` UAPI/character-device core reused by `kmod-sk-fxs`
