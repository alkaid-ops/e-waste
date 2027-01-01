# Mercury MW315R v3.0 One-Shot Flashing

English · [简体中文](FLASHING.zh-CN.md) · [Device notes](README.md)

Prerequisites: connect the PC directly to the stock MW315R and make sure `http://192.168.1.1/` opens (otherwise set the PC NIC to static `192.168.1.132/24`, no gateway). Administrator (`root`/`sudo`) privileges are required because the tool binds UDP port 69. Never cut power while flashing.

```sh
git clone https://github.com/alkaid-ops/e-waste.git
cd e-waste
sudo env MW315R_STOCK_PASSWORD='<stock Web password>' python3 mw315r/tools/oneclick_flash.py --yes
```

After flashing, set the PC NIC to static `192.168.11.10/24` and open `http://192.168.11.1/`. Default Web `admin` / empty password; Wi-Fi `MW315R-AP` / `88888888`. Backup is in `../backup-mw315r-<time>`.
