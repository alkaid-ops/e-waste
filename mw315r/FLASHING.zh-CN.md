# 水星 MW315R v3.0 一键刷机

[English](FLASHING.md) · 简体中文 · [设备说明](README.zh-CN.md)

网线直连原厂 MW315R，主机能打开 `http://192.168.1.1/`（打不开就把主机网卡设为静态 `192.168.1.132/24`，无网关）。刷机期间严禁断电。

```sh
git clone https://github.com/alkaid-ops/e-waste.git
cd e-waste
MW315R_STOCK_PASSWORD='<原厂Web密码>' python3 mw315r/tools/oneclick_flash.py --yes
```

无 Docker 时第三条改为：

```sh
sudo env MW315R_STOCK_PASSWORD='<原厂Web密码>' python3 mw315r/tools/oneclick_flash.py --yes
```

刷完后把主机网卡设为静态 `192.168.11.10/24`，打开 `http://192.168.11.1/`。默认 Web `admin` / 空密码，Wi-Fi `MW315R-AP` / `88888888`。备份在 `../backup-mw315r-<时间>`。
