# 水星 MW315R v3.0 一键刷机

[English](FLASHING.md) · 简体中文 · [设备说明](README.zh-CN.md)

适用于原厂 Web 固件的水星 MW315R v3.0。原厂为 1 MiB GD25Q08B；改装 8 MiB W25Q64BV 的设备同样支持，工具按 SPI JEDEC ID 自动识别。8 MiB 路径已实机验证；1 MiB 原厂路径仅构建和主机测试，未上实机。

> 刷机期间严禁断电。工具会先完整备份原厂 Flash 并校验，通过后才写入；备份默认保存在 `e-waste` 目录外的 `../backup-mw315r-<时间>`。

## 1. 准备

1. 网线直连 MW315R 网口，把电脑有线网卡设为静态 IP `192.168.1.132/24`（无网关）：
   - Linux：`sudo ip addr flush dev <网卡>; sudo ip addr add 192.168.1.132/24 dev <网卡>; sudo ip link set <网卡> up`
   - Windows（管理员）：`netsh interface ip set address name="以太网" static 192.168.1.132 255.255.255.0`
   - macOS：`sudo ifconfig <网卡> inet 192.168.1.132 netmask 255.255.255.0`
   浏览器能打开 `http://192.168.1.1/` 即可；原厂 IP 不同则加 `--router <IP>`。
2. 准备原厂 Web 管理员密码。工具需要 UDP 69：有 Docker 可直接运行；没有 Docker 就用 `sudo` 运行（直接绑定 69 端口）。
3. 安装 `python3` 和 `git`；保持供电稳定。

## 2. 一键刷机

```sh
git clone https://github.com/alkaid-ops/e-waste.git
cd e-waste
python3 mw315r/tools/oneclick_flash.py
```

无 Docker 时改用：

```sh
sudo python3 mw315r/tools/oneclick_flash.py
```

非交互：

```sh
MW315R_STOCK_PASSWORD='<原厂Web密码>' python3 mw315r/tools/oneclick_flash.py --yes
# 无 Docker：sudo env MW315R_STOCK_PASSWORD='<原厂Web密码>' python3 mw315r/tools/oneclick_flash.py --yes
```

运行后输入原厂 Web 密码，确认提示输入 `y`，等待 `one-shot flash complete`。工具会自动下载 Release 镜像到当前目录并校验 SHA-256，保存私有备份，完成刷写和逐字节读回校验。若报 `payload contain forbidden bytes`，改用 `--server-ip 192.168.1.132`。

## 3. 刷完后

把电脑网卡改为静态 `192.168.11.10/24`（无网关；把第 1 步命令中的 `192.168.1.132` 换成 `192.168.11.10` 执行），连接 MW315R（网线或 Wi-Fi `MW315R-AP`，密码 `88888888`），浏览器打开 `http://192.168.11.1/`。核对：

```sh
curl -s http://192.168.11.1/wifi_state.html | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["board"], d["mode"], d["ssid"])'
curl -s http://192.168.11.1/device_state.html | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["fw_used"], d["fw_total"])'
```

预期（8 MiB 改装版）：`MW315R ap MW315R-AP`、`890192 7995392`；1 MiB 原厂版：`MW315R-1M ap MW315R-AP`、`889976 946176`。

状态灯：启动慢闪，就绪常亮，长按 Reset 5 秒快闪。默认 Web 用户 `admin`、空密码，Wi-Fi 密钥 `88888888`；登录后立即修改两者。

## 4. 恢复原厂

备份目录（默认 `../backup-mw315r-<时间>`）里保留 `mw315r-stock-restore.bin` 和完整 Flash 备份。需要恢复时，先把电脑网卡设为 `192.168.1.10/24`，在 `e-waste` 目录起 TFTP 服务：

```sh
sudo python3 mw315r/tools/tftp_server.py ../backup-mw315r-<时间>
```

进入原厂 U-Boot 菜单 2，服务器 IP `192.168.1.10`、设备 IP `192.168.1.2`，写入 `mw315r-stock-restore.bin`（`0xd000–0x100000`）。期间不要断电。U-Boot 损坏时需用 SPI 编程器和私有完整备份恢复。

## 5. 发布文件

镜像和校验和：https://github.com/alkaid-ops/mt7628-ecos-repeater/releases/tag/mw315r-20270101

- 8 MiB（改装 8 MiB W25Q64BV 实机已验证）
- 1 MiB（原厂 GD25Q08B，未实机验证）
