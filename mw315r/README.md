# Mercury MW315R v3.0

English · [简体中文](README.zh-CN.md) · [One-shot flashing](FLASHING.md) · [一键刷机](FLASHING.zh-CN.md)

The Mercury MW315R v3.0 is a 2.4 GHz Wi-Fi repeater built on the MediaTek MT7628KN (MIPS 24KEc, 8 MiB DDR1). The original device has a **1 MiB GigaDevice GD25Q08B flash** and an unmodified stock U-Boot 1.1.3. The test unit documented here is hardware-modified: its 1 MiB flash chip was replaced with an **8 MiB Winbond W25Q64BV** flash. The original firmware is TP-Link PNE2.2 (VxWorks, not Linux); its Web upgrade accepts only RSA-signed stock packages, so eCos images cannot be uploaded through it.

The device has been ported to the alternative eCos firmware from [Bettapro/mt7628-ecos-repeater](https://github.com/Bettapro/mt7628-ecos-repeater) in the fork [alkaid-ops/mt7628-ecos-repeater](https://github.com/alkaid-ops/mt7628-ecos-repeater). The 8 MiB standard layout (chainloader + eCos) is validated on the hardware-modified 8 MiB unit; the 1 MiB compact layout for the original 1 MiB flash (direct U-Boot boot from `0xd000`) builds and passes host tests but has not been tested on 1 MiB hardware. OpenWrt / ImmortalWrt is not feasible on this device: MT7628KN has only 8 MiB of RAM, below the 64 MiB minimum.

> Per-unit stock flash backups, Wi-Fi calibration, MAC/serial identity and credentials stay local and private. They are not part of this repository or the firmware images.

## Hardware

| Specification | Description |
| --- | --- |
| Model | Mercury MW315R v3.0 |
| SoC | MediaTek MT7628KN / MIPS 24KEc / 580 MHz |
| DRAM | 8 MiB DDR1 |
| Flash | Original: 1 MiB GigaDevice GD25Q08B (JEDEC `c8 40 14`, 4 KiB sectors, erase opcode `0x20`). Test unit: modified to 8 MiB Winbond W25Q64BV (JEDEC `ef 40 17`) |
| Bootloader | Stock U-Boot 1.1.3 (Jul 4 2016), never modified |
| Wi-Fi | 2.4 GHz 802.11n (MT7628KN internal radio) |
| Ethernet | 1× 10/100 Mbps RJ45 |
| Serial | UART 57600 8N1 (3.3 V TTL; pinout not documented in this note) |
| Status LED | Single blue LED, GPIO44, active low |
| Reset button | Only button, GPIO46, active low |

## LEDs and buttons

| Item | GPIO | Behavior |
| --- | ---: | --- |
| Status LED | GPIO44 | Active low. Firmware-driven defaults: 1 Hz slow blink while booting, steady on when ready, 2 Hz fast blink while the Reset button is held for factory reset. The LED entries configured on the Web page (`SYS_LED1..5`) take over after boot; the night-off setting (`SYS_LED=off`) still turns the LED off. |
| Reset | GPIO46 | Short press restarts the device. Hold for 5 seconds or more; the status LED fast-blinks as a warning, and releasing the button restores factory defaults and restarts. |

## Flash layouts

The stock U-Boot occupies `0x000000–0x00d000` in both layouts and is never written by the eCos installation.

### 8 MiB standard layout (`MW315R`, modified 8 MiB flash)

| Range | Size | Content |
| --- | ---: | --- |
| `0x000000–0x00d000` | 52 KiB | Stock U-Boot (unchanged) |
| `0x00d000–0x030000` | 192 KiB | Chainloader uImage at `0xd000` (131,136 B, ends at `0x2d040`); rest erased |
| `0x030000–0x040000` | 64 KiB | eCos configuration sector (record window `0x31000–0x36000`) |
| `0x040000–0x050000` | 64 KiB | Wi-Fi calibration / MAC sector (stock RADIO 4 KiB as the base, MAC fields, rest `0xFF`) |
| `0x050000–0x7f0000` | 7.625 MiB | eCos firmware partition (current image 890,192 B at `0x50000–0x129550`) |
| `0x7f0000–0x800000` | 64 KiB | Configuration backup sector |

### 1 MiB compact layout (`MW315R-1M`, original 1 MiB flash)

| Range | Size | Content |
| --- | ---: | --- |
| `0x000000–0x00d000` | 52 KiB | Stock U-Boot (unchanged) |
| `0x00d000–0x0f4000` | 0xe7000 (946,176 B) | eCos firmware partition; the uImage is written directly to `0xd000` (current image 889,976 B, ends at `0xe6478`, 56,200 B free) |
| `0x0f4000–0x0fa000` | 24 KiB | eCos configuration sector (record window `0x0f5000–0x0fa000`, 20 KiB) |
| `0x0fa000–0x0fb000` | 4 KiB | Calibration / MAC sector (4 KiB erase opcode `0x20`) |
| `0x0fb000–0x100000` | 20 KiB | Configuration backup sector (5 × 4 KiB) |

The stock VxWorks firmware itself uses only the first 1 MiB (`0x0–0x100000`), so the original 1 MiB flash and the modified 8 MiB flash share the same stock offsets for `CONFIG` (`0xfa000`), `EXPLOG` (`0xfc000`), `PROFILE` (`0xfe000`) and `RADIO` (`0xff000`).

### Calibration and MAC sector

- 8 MiB: the first 4 KiB of the stock `RADIO` sector (`0xff000`) are placed at `0x40000`; the rest of the 64 KiB sector is `0xFF`.
- 1 MiB: the 4 KiB stock `RADIO` sector is copied to `0xfa000`.
- Fixed fields: chip ID `0028 7628`; LAN MAC = first 6 bytes of stock `PROFILE` at `0x28`; WAN MAC = LAN+1 at `0x2e`; Wi-Fi MAC = LAN−1 at `0x04`.
- The one-shot flasher rebuilds this sector locally from each unit's stock backup. The actual MAC address, serial number and calibration data are never published.

## Firmware and release

The fork source is at [alkaid-ops/mt7628-ecos-repeater](https://github.com/alkaid-ops/mt7628-ecos-repeater), based on [Bettapro/mt7628-ecos-repeater](https://github.com/Bettapro/mt7628-ecos-repeater). Release assets are published under [mw315r-20270101](https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/tag/mw315r-20270101):

| Asset | Purpose | Size | SHA-256 |
| --- | --- | ---: | --- |
| `eCos_MW315R_3.6.49.img` | 8 MiB layout uImage for modified 8 MiB flash (uImage name `zxrouter-MW315R`) | 890,192 B | `e788a6eac8088251205f1eb8ac574fcc29ed32d352a0f6c92c87ca662b5a6c23` |
| `eCos_MW315R-1M_3.6.49.img` | 1 MiB layout uImage for original 1 MiB flash (uImage name `zxrouter-MW315R-1M`) | 889,976 B | `e821657980715088c0be5ea674f9aaa6f1dc1876c4987d81893852bc945f907c` |
| `mw315r-chainloader-128k-20270101.img` | 8 MiB layout chainloader for `0xd000` | 131,136 B | `f856470ab5e9b8ab1110bf12999703ff6425228708dbd658efc429dce3686e1a` |
| `SHA256SUMS.txt` | Checksums for the assets above | 284 B | — |

The firmware defaults to a pure AP profile: bridged access point (`SYS_OPMODE=3`), no DHCP server and no NAT, management/rescue address `192.168.11.1/24`, mDNS responder with default name `extender` (`http://extender.local/` if the client resolves mDNS; rename in the Web UI). Factory defaults: SSID `MW315R-AP`, WPA2-PSK/AES key `88888888`, channel 6, 20 MHz, WPS disabled, no Wi-Fi uplink; Web admin user `admin` with an empty password, Telnet off. **Change the Web admin and Wi-Fi passwords immediately after flashing.** A client that has no upstream DHCP lease needs a static address in `192.168.11.0/24` to reach `192.168.11.1`.

## Flashing and recovery

Use the [one-shot flashing guide](FLASHING.md), which runs from a stock device through its Web vulnerability, backs up and validates the complete stock flash, then writes the chainloader, calibration and firmware with byte-for-byte readback verification.

Manual recovery and installation:

- **Bootloader**: keep the stock U-Boot (`0x0–0xd000`). U-Boot menu 2 uses TFTP; in the validated setup the TFTP server was `192.168.1.10` and the device used `192.168.1.2` (follow the U-Boot prompts).
- **8 MiB layout**: U-Boot menu 2 + TFTP writes `mw315r-chainloader-128k-20270101.img` to `0xd000–0x2d040`; the chainloader loads the eCos uImage from `0x50000`. Direct eCos upgrades write the firmware partition at `0x50000`.
- **Stock restore**: the one-shot flasher saves `mw315r-stock-restore.bin` (995,328 B = stock `0xd000–0x100000`) and the full flash backup in the private backup directory. Write `mw315r-stock-restore.bin` through U-Boot menu 2 + TFTP to boot the original VxWorks firmware again. For a full-flash restore, use the private full backup and an SPI programmer.
- **1 MiB layout**: there is no chainloader; U-Boot boots the uImage directly from `0xd000`. The same stock restore image covers `0xd000–0x100000`.
- **Never cut power** during backup, erase or write operations.

The UART is 57600 8N1; verify GND/3.3 V/TX/RX with a meter before connecting a 3.3 V USB-serial adapter.

## Verification status

- **8 MiB hardware (2027-01-01, hardware-modified 8 MiB flash unit)**: stock factory-default state → one-shot flasher automatically set the stock Web password, backed up the 8 MiB flash, detected JEDEC ID `ef 40 17`, validated the backup, wrote the chainloader at `0xd000`, 64 KiB calibration at `0x40000` and eCos at `0x50000`, verified the readback, and booted eCos. eCos Web/API is reachable at `192.168.11.1`; `fw_used` is 890,192 B, `fw_total` 7,995,392 B, board name `MW315R`, default AP `MW315R-AP`. The original firmware can be restored from the private backup through U-Boot menu 2, and the one-shot flasher was then re-run successfully. The status LED boot/ready/reset behavior is implemented in the flashed firmware (see [LEDs and buttons](#leds-and-buttons)).
- **1 MiB build (for the original 1 MiB flash)**: `BOARD_MW315R_1M=1` builds a 889,976 B uImage named `zxrouter-MW315R-1M` (within the 946,176 B partition), the host test suite passes, and host-side backup validation plus 4 KiB calibration generation match the first 4 KiB of the 8 MiB calibration image. No unmodified 1 MiB hardware (GD25Q08B, 4 KiB erase, U-Boot direct boot, stock Web exploit) has been tested.
- **Not verified**: real Wi-Fi association/throughput and 24-hour-plus stability.

## Limits

- 8 MiB RAM; OpenWrt / ImmortalWrt is not possible.
- 2.4 GHz only. The 1 MiB firmware partition has about 55 KiB free; recheck the size before adding features.
- The Web interface in this build is English-only; a Chinese interface is still undecided.
- The stock firmware cannot be restored from public assets: keep your own private full backup.

## Documentation

| Document | Contents |
| --- | --- |
| [FLASHING.md](FLASHING.md) | One-shot stock-Web flashing, asset checks, recovery and verification |
| [FLASHING.zh-CN.md](FLASHING.zh-CN.md) | 一键刷机、校验、恢复与验证（中文） |
| [Firmware source](https://github.com/alkaid-ops/mt7628-ecos-repeater) | eCos source fork with MW315R support |
| [Release mw315r-20270101](https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/tag/mw315r-20270101) | Firmware images, chainloader and checksums |
