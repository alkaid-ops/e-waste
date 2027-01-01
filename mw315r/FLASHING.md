# Mercury MW315R v3.0 One-Shot Flashing

English · [简体中文](FLASHING.zh-CN.md) · [Device notes](README.md)

For a stock-Web Mercury MW315R v3.0. The original device has 1 MiB GD25Q08B flash; a unit hardware-modified to 8 MiB W25Q64BV is also supported. The tool selects the layout from the SPI JEDEC ID. The 8 MiB path is hardware-validated; the 1 MiB original-flash path has only build and host tests.

> Never cut power during flashing. The tool backs up and validates the complete stock flash before writing anything. The private backup is saved outside the checkout as `../backup-mw315r-<time>`.

## 1. Prepare

1. Connect the PC directly to the MW315R Ethernet port and set the wired NIC to static `192.168.1.132/24` (no gateway):
   - Linux: `sudo ip addr flush dev <iface>; sudo ip addr add 192.168.1.132/24 dev <iface>; sudo ip link set <iface> up`
   - Windows (admin): `netsh interface ip set address name="Ethernet" static 192.168.1.132 255.255.255.0`
   - macOS: `sudo ifconfig <iface> inet 192.168.1.132 netmask 255.255.255.0`
   `http://192.168.1.1/` must open in a browser; use `--router <IP>` if the stock IP differs.
2. Have the stock Web admin password. The tool needs UDP 69: run with Docker if available, otherwise run as root (`sudo`) to bind port 69 directly.
3. Install `python3` and `git`; keep power stable.

## 2. Flash

```sh
git clone https://github.com/alkaid-ops/e-waste.git
cd e-waste
python3 mw315r/tools/oneclick_flash.py
```

Without Docker:

```sh
sudo python3 mw315r/tools/oneclick_flash.py
```

Non-interactive:

```sh
MW315R_STOCK_PASSWORD='<stock Web password>' python3 mw315r/tools/oneclick_flash.py --yes
# without Docker: sudo env MW315R_STOCK_PASSWORD='<stock Web password>' python3 mw315r/tools/oneclick_flash.py --yes
```

Enter the stock Web password, answer `y` at the confirmation prompt, and wait for `one-shot flash complete`. The tool downloads missing release images into the current directory, verifies their SHA-256, saves the private backup, flashes and verifies every byte by readback. If it reports `payload contain forbidden bytes`, use `--server-ip 192.168.1.132`.

## 3. After Flashing

Set the PC NIC to static `192.168.11.10/24` (no gateway; reuse the step 1 command with `192.168.1.132` replaced by `192.168.11.10`) and connect to the MW315R (cable, or Wi-Fi `MW315R-AP` with key `88888888`). Open `http://192.168.11.1/` and check:

```sh
curl -s http://192.168.11.1/wifi_state.html | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["board"], d["mode"], d["ssid"])'
curl -s http://192.168.11.1/device_state.html | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["fw_used"], d["fw_total"])'
```

Expected (modified 8 MiB): `MW315R ap MW315R-AP`, `890192 7995392`; original 1 MiB: `MW315R-1M ap MW315R-AP`, `889976 946176`.

LED: slow blink while booting, steady on when ready, fast blink while holding Reset for 5 seconds. Default Web login is `admin` with empty password; Wi-Fi key is `88888888`. Change both immediately.

## 4. Restore Stock

The backup directory (`../backup-mw315r-<time>` by default) contains `mw315r-stock-restore.bin` and the full flash backup. Set the PC NIC to `192.168.1.10/24`, then start a TFTP server from the `e-waste` directory:

```sh
sudo python3 mw315r/tools/tftp_server.py ../backup-mw315r-<time>
```

In stock U-Boot menu 2, set server IP `192.168.1.10` and device IP `192.168.1.2`, then write `mw315r-stock-restore.bin` (`0xd000–0x100000`). Do not cut power. A damaged U-Boot needs an SPI programmer and the private full backup.

## 5. Release

Images and checksums: https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/tag/mw315r-20270101

- 8 MiB: hardware-validated on a modified 8 MiB W25Q64BV unit
- 1 MiB: for original GD25Q08B flash, not tested on hardware
