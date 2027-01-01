# 水星 MW315R v3.0 一键刷机

[English](FLASHING.md) · 简体中文 · [设备说明](README.zh-CN.md)

前置条件：网线直连原厂 MW315R，主机能打开 `http://192.168.1.1/`（打不开就把主机网卡设为静态 `192.168.1.132/24`，无网关）。需要管理员权限（Linux/macOS 用 `sudo`；Windows 用“以管理员身份运行”的 PowerShell，首次弹防火墙时允许 Python），因为工具要绑定 UDP 69 端口。刷机期间严禁断电。

Linux / macOS：

```sh
git clone https://github.com/alkaid-ops/e-waste.git
cd e-waste
sudo python3 mw315r/tools/oneclick_flash.py --password '<原厂Web密码>' --yes
```

Windows（管理员 PowerShell）：

```powershell
git clone https://github.com/alkaid-ops/e-waste.git
cd e-waste
python mw315r/tools/oneclick_flash.py --password '<原厂Web密码>' --yes
```

Windows 没有 `python` 命令时改用 `py -3`。刷完后把主机网卡设为静态 `192.168.11.10/24`，打开 `http://192.168.11.1/`。默认 Web `admin` / 空密码，Wi-Fi `MW315R-AP` / `88888888`。备份在 `../backup-mw315r-<时间>`。
