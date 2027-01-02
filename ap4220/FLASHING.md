# Aliyun AP4220 Manual Flashing

English · [简体中文](FLASHING.zh-CN.md) · [Device notes](README.md)

This guide installs **ImmortalWrt 25.12.2** on a stock **Aliyun AP4220** over the debug UART and the stock U-Boot TFTP client. It is a manual procedure only: there is no stock-Web or one-click flasher for this device, and the full stock flash backup must be stored offline before starting.

> Applies only to Aliyun AP4220 (IPQ4018, 4 MiB SPI NOR + 128 MiB SPI NAND). Keep power stable during flashing; never cut power while writing flash.

## Prerequisites

1. **Complete stock NOR+NAND flash backup stored offline** (the primary recovery path for any mistake).
2. USB-UART adapter (3.3 V TTL) connected to UART0, **115200 8N1**, no flow control; verify GND/TX/RX with a meter before connecting. Connector pinout is not documented in the port notes.
3. Ethernet cable from the host to the AP4220 **LAN** port; set the host NIC to static **`192.168.1.123/24`** (no gateway). Run a TFTP server in the directory holding the downloaded release files (UDP 69 open; no `sudo` needed unless binding port 69 requires it).
4. Download the release files from [ap4220-20270103](https://github.com/alkaid-ops/immortalwrt/releases/tag/ap4220-20270103) and verify them:

   ```bash
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin
   curl -LO https://github.com/alkaid-ops/immortalwrt/releases/download/ap4220-20270103/SHA256SUMS
   sha256sum -c SHA256SUMS --ignore-missing
   ```

   Expected:

   | File | Size | SHA-256 |
   | --- | ---: | --- |
   | `immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb` | 15,106,448 B | `8b82cfbeee8922807b3095754ee53ed6d5bf34837269298d44f090a4eaaf01a2` |
   | `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi` | 13,631,488 B | `0cf5804af75576801300d688126053d436fa156250db4fa33b2c84893d047139` |
   | `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin` | 12,831,272 B | `23647240d9739e9ae34888f17708b0c55cc82cfafa6365b94e77655d164faa64` |

   The sysupgrade image is for later upgrades; only the initramfs and factory UBI are needed for the initial install.

## 1. Boot the initramfs from stock U-Boot

Open the serial console, power-cycle the AP4220, and when the stock U-Boot prints `Loading...`, send **at least 3 `@` characters** to interrupt autoboot. You should land at the `(IPQ40xx) #` prompt.

Set RAM-only networking (do **not** run `saveenv`):

```text
setenv ipaddr 192.168.1.12
setenv serverip 192.168.1.123
setenv netmask 255.255.255.0
```

Load the initramfs over TFTP and boot it:

```text
tftpboot 0x84000000 immortalwrt-ipq40xx-generic-aliyun_ap4220-initramfs-uImage.itb
setenv bootargs console=ttyMSM0,115200n8
bootm 0x84000000
```

The FIT image has two configurations; `bootm` picks the default **`config@ap.dk01.1-c2`**. (The stock `cfgsel` only accepts `config@5` or `config@ap.dk01.1-c2`, which is why the persisted `boot5` below calls `bootm 0x84000000` directly.)

## 2. Write the UBI image and persist U-Boot settings

After the initramfs finishes booting, its LAN interface should come up at `192.168.1.1/24`. From the host (still in the same subnet) copy the factory UBI to `/tmp` and verify its hash:

```bash
scp immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-factory.ubi root@192.168.1.1:/tmp/ap4220-factory.ubi
```

On the device serial console:

```sh
sha256sum /tmp/ap4220-factory.ubi
# must match 0cf5804af75576801300d688126053d436fa156250db4fa33b2c84893d047139

ubiformat /dev/mtd13 -f /tmp/ap4220-factory.ubi -y

fw_setenv active 1
fw_setenv boot5 'bootm 0x84000000'
fw_setenv bootcmd 'run setup && run bootlinux'
fw_setenv args_common 'root=mtd:ubi_rootfs rootfstype=squashfs'
fw_printenv active boot5 bootcmd args_common

sync
reboot
```

`mtd13` is `rootfs1`. The `fw_setenv` values live in NOR `APPSBLENV` (`mtd5`) and are required so the stock U-Boot boots our FIT image from the UBI `kernel` volume and selects the active rootfs slot. After reboot `/proc/cmdline` should contain `ubi.mtd=rootfs1 root=mtd:ubi_rootfs rootfstype=squashfs root=/dev/ubiblock0_1`.

## 3. Post-boot access and verification

Set the host NIC to `192.168.1.2/24` (or DHCP from the AP). Open **LuCI** at `http://192.168.1.1/` or SSH as `root@192.168.1.1` (empty root password by default). **Set a root password and enable WPA2/WPA3 immediately** — the default 2.4/5 GHz APs use open SSID `ImmortalWrt`.

```sh
ssh root@192.168.1.1
cat /proc/cmdline
fw_printenv active boot5
ubinfo -a
iw dev
df -h /overlay
```

Expected: `active=1`, `boot5=bootm 0x84000000`, cmdline `ubi.mtd=rootfs1`, UBI volumes `kernel` (FIT 5,206,016 B), `rootfs` (7,745,536 B), `rootfs_data` (32,759,808 B), UBIFS `/overlay` mounted, and two AP interfaces `phy0-ap0` (2.4 GHz) / `phy1-ap0` (5 GHz).

## 4. Later upgrades (dual-rootfs sysupgrade)

Upload `immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin` in LuCI **System → Backup / Flash Firmware**, or copy it to the device and run:

```sh
scp immortalwrt-ipq40xx-generic-aliyun_ap4220-squashfs-sysupgrade.bin root@192.168.1.1:/tmp/ap4220-sysupgrade.bin
ssh root@192.168.1.1 'sysupgrade -n /tmp/ap4220-sysupgrade.bin'
```

`platform.sh` sets `active` to the other slot and writes the new image there; the device reboots into `rootfs2` (then alternates back to `rootfs1` on the next upgrade). Each slot has its own `rootfs_data` volume, so `-n` was used for all hardware validation; back up `/etc/config` before upgrading if you rely on configuration and verify it after reboot.

## 5. Recovery

1. Interrupt stock U-Boot over UART (`@` burst during `Loading...`), load `initramfs-uImage.itb` via TFTP to `0x84000000`, and `bootm 0x84000000`.
2. In the initramfs, `ubiformat` the damaged slot with `squashfs-factory.ubi`: `/dev/mtd13` for `rootfs1`, `/dev/mtd14` for `rootfs2`.
3. Confirm `fw_printenv active` matches the slot you wrote, then `sync; reboot`.

Never write NOR `SBL1`/`MIBIB`/`QSEE`/`CDT`/`DDRPARAMS`/`APPSBL`, `ART` or `product_info`. There is no public stock firmware image: restore the original firmware only from your own full flash backup (a damaged bootloader needs an external SPI programmer and that backup).

Release assets and checksums are listed in [README.md](README.md#firmware-artifacts).
