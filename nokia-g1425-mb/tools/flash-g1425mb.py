#!/usr/bin/env python3
"""One-shot stock Web -> OpenWrt/ImmortalWrt single-A flasher for Nokia G-1425-MB.

Automates the stock-A Web UI installation path:
  GET / (fresh per-boot RSA public key)
  -> POST /login.cgi (AES-128-CBC + RSA PKCS#1 encrypted login, sid/lsid cookies)
  -> GET /mobile_up.cgi (csrf_token)
  -> POST /mobile_up.cgi multipart (csrf_token field first, then file field).

The uploaded package is the HDR3 intermediate package
``g1425mb-stock-to-single-a.bin``.  The stock libupgrade.so verifies the HDR3
CRCs and runs the embedded static MIPS helper, which extracts the per-unit
WiFi calibration from /configs, restores the original OpenWrt HDR3 header,
overwrites stock slots A/B (mtd14/mtd15), writes wifi_cal and flag/flagback,
erases the openwrt_data region and reboots into OpenWrt single-A.

Safety properties of this tool:
  * Requires the verified release SHA-256 and validates the HDR3 package
    structure (CRCs, tool archive, static MIPS helper, single-A meta.env,
    restored install header CRC) before contacting the device.
  * Read-only preflight first: stock Web login page / RSA key, login success,
    /mobile_up.cgi csrf token, package size < 17 MiB, stock firmware check.
  * A 5-second countdown (Ctrl+C aborts) runs before the upload.
  * Never writes u-boot/bootloader, BMT/BBT, parameter_tags, wlan, bosa, ri or
    config; never performs any UART/TFTP operation.
  * Does not modify host networking and does not use sudo.  The password and
    session cookies are kept in memory only and are never saved to disk.

Typical use (after prerequisites: full stock NAND backup, stable power, host on
the stock 192.168.1.x/24 LAN, stock Web admin password, and the package in the
current directory or downloaded automatically from GitHub Releases):

    python3 nokia-g1425-mb/tools/flash-g1425mb.py

Validate the package only (no device contact):

    python3 nokia-g1425-mb/tools/flash-g1425mb.py --dry-run

NOTE: the stock Web manual upload path was validated on hardware on 2026-12-21;
this one-shot wrapper has not yet been run end-to-end against a stock unit.
"""

import argparse
import base64
import getpass
import hashlib
import io
import lzma
import os
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib

RELEASE_TAG = "g1425mb-20261226"
PACKAGE_NAME = "g1425mb-stock-to-single-a.bin"
RELEASE_URL = (
    f"https://github.com/alkaid-ops/immortalwrt/releases/download/"
    f"{RELEASE_TAG}/{PACKAGE_NAME}"
)
KNOWN_PACKAGE_SHA256 = "8b58e41243eb1bf9632610419cbcee84c092c5f735eca9fb7351297751a5c87f"
KNOWN_PACKAGE_SIZE = 16016633
STOCK_WEB_MAX = 17 * 1024 * 1024  # 0x1100000 stock Web upload limit
DEFAULT_STOCK_IP = "192.168.1.1"
DEFAULT_ADMIN_USER = "user"

HDR_LEN = 0x100
FLAG_BLOCK_SIZE = 0x40000
WIFI_CAL_SIZE = 0x20000
MTD_BLOCK = 0x20000


class FlashError(RuntimeError):
    pass


class UploadUncertain(FlashError):
    """The upload was sent but the device response could not be confirmed."""


def info(msg):
    print(f"[*] {msg}", flush=True)


def ok(msg):
    print(f"[+] {msg}", flush=True)


def warn(msg):
    print(f"[!] {msg}", flush=True)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def le32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def crc32_jam(data):
    """Reflected CRC-32 (poly 0xEDB88320), init 0xffffffff, no final XOR."""
    return (zlib.crc32(data) & 0xFFFFFFFF) ^ 0xFFFFFFFF


def b64url(data, dot=False):
    s = base64.b64encode(data).decode()
    s = s.replace("+", "-").replace("/", "_").rstrip("=")
    if dot:
        s = s.replace("=", ".")
    return s


def check_static_mips_helper(data):
    """Verify the embedded helper is a 32-bit little-endian static MIPS ELF."""
    if len(data) < 52 or data[:4] != b"\x7fELF":
        raise FlashError("package helper is not an ELF file")
    if data[4] != 1 or data[5] != 1:
        raise FlashError("package helper is not 32-bit little-endian ELF")
    e_type, e_machine = struct.unpack_from("<HH", data, 16)
    if e_type != 2 or e_machine != 8:
        raise FlashError(
            f"package helper is not a MIPS executable (type={e_type} machine={e_machine})"
        )
    e_phoff = struct.unpack_from("<I", data, 28)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 42)
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        if off + 4 > len(data):
            break
        if struct.unpack_from("<I", data, off)[0] == 3:  # PT_INTERP
            raise FlashError("package helper is dynamically linked (has PT_INTERP)")


def parse_meta_env(data):
    vals = {}
    for line in data.decode("ascii", "strict").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.fullmatch(r"([A-Z0-9_]+)='([^']*)'", line)
        if not m:
            raise FlashError(f"unexpected meta.env line: {line[:80]!r}")
        vals[m.group(1)] = m.group(2)
    return vals


def verify_package_structure(data):
    """Simulate the stock libupgrade checks and inspect the embedded tool."""
    if len(data) < HDR_LEN or data[:4] != b"HDR3":
        raise FlashError("package is not an HDR3 image")
    hdr_len = le32(data, 4)
    total = le32(data, 8)
    crc = le32(data, 0x0C)
    klen = le32(data, 0x50)
    rlen = le32(data, 0x54)
    info_crc = le32(data, 0x80)
    info_len = le32(data, 0x84)
    tail_zeros = [le32(data, 0x88), le32(data, 0x8C), le32(data, 0x90), le32(data, 0x94)]
    tool_crc = le32(data, 0x98)
    tool_len = le32(data, 0x9C)
    if hdr_len != HDR_LEN:
        raise FlashError(f"package HDR3 header_len 0x{hdr_len:x} != 0x{HDR_LEN:x}")
    if any(tail_zeros):
        raise FlashError("package has unexpected extra/tcboot tail fields")
    if info_len == 0 or info_len > len(data):
        raise FlashError("package image_info length is invalid")
    image_info = data[-info_len:]
    if crc32_jam(image_info) != info_crc:
        raise FlashError("package image_info CRC mismatch")
    if b"3FE49878" not in image_info or b"G1425MB" not in image_info:
        raise FlashError("package image_info is missing Nokia G-1425-MB identity")
    core = data[:-info_len]
    if len(core) != total:
        raise FlashError(
            f"package core size 0x{len(core):x} != HDR3 total_len 0x{total:x}"
        )
    if klen == 0 or rlen == 0:
        raise FlashError("package HDR3 kernel_len/rootfs_len must be non-zero")
    if crc32_jam(core[HDR_LEN:]) != crc:
        raise FlashError("package HDR3 payload CRC mismatch")
    if tool_len == 0 or tool_len > len(core):
        raise FlashError("package upgrade_tool archive length is invalid")
    tool = core[-tool_len:]
    if crc32_jam(tool) != tool_crc:
        raise FlashError("package upgrade_tool archive CRC mismatch")

    try:
        tar_bytes = lzma.decompress(tool, format=lzma.FORMAT_ALONE)
    except lzma.LZMAError as e:
        raise FlashError(f"package upgrade_tool LZMA decompression failed: {e}")
    members = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as tf:
            for m in tf.getmembers():
                if m.isfile():
                    if m.name.startswith("/") or ".." in pathlib.PurePosixPath(m.name).parts:
                        raise FlashError(f"package has unsafe tar member name: {m.name!r}")
                    members[m.name] = tf.extractfile(m).read()
    except (tarfile.TarError, OSError) as e:
        raise FlashError(f"package upgrade_tool tar extraction failed: {e}")

    required = {
        "upgrade_tool/script.sh",
        "upgrade_tool/g1425mb-stock-flash",
        "upgrade_tool/hdr.bin",
        "upgrade_tool/flag-full.bin",
        "upgrade_tool/wifi_cal_ff.bin",
        "upgrade_tool/meta.env",
    }
    missing = required - set(members)
    if missing:
        raise FlashError(f"package upgrade_tool is missing: {', '.join(sorted(missing))}")
    script = members["upgrade_tool/script.sh"]
    if not script.startswith(b"#!/bin/sh"):
        raise FlashError("package upgrade_tool/script.sh has no #!/bin/sh header")
    check_static_mips_helper(members["upgrade_tool/g1425mb-stock-flash"])
    hdr_bin = members["upgrade_tool/hdr.bin"]
    if len(hdr_bin) != HDR_LEN:
        raise FlashError("package upgrade_tool/hdr.bin is not 0x100 bytes")
    flag_full = members["upgrade_tool/flag-full.bin"]
    if len(flag_full) != FLAG_BLOCK_SIZE:
        raise FlashError("package upgrade_tool/flag-full.bin is not 0x40000 bytes")
    flag_head = struct.unpack_from("<5I", flag_full, 0)
    if flag_head[:4] != (0, 0, 1, 14):
        raise FlashError(
            f"package flag-full.bin is not single-A [0,0,1,14]: {flag_head[:4]}"
        )
    if members["upgrade_tool/wifi_cal_ff.bin"] != b"\xff" * WIFI_CAL_SIZE:
        raise FlashError("package upgrade_tool/wifi_cal_ff.bin is not all 0xff")

    try:
        meta = parse_meta_env(members["upgrade_tool/meta.env"])
    except UnicodeDecodeError as e:
        raise FlashError(f"package meta.env is not ASCII: {e}")
    required_meta = {
        "MODE": "single-a",
        "INSTALL_MTD": "/dev/mtd14",
        "INSTALL_OFFSET": "0",
        "ERASE1_DEV": "/dev/mtd14",
        "ERASE1_START": "0",
        "ERASE2_DEV": "/dev/mtd15",
        "ERASE2_START": "0",
        "WIFI_CAL_DEV": "/dev/mtd15",
        "WIFI_CAL_SIZE": f"0x{WIFI_CAL_SIZE:x}",
    }
    for key, want in required_meta.items():
        got = meta.get(key)
        if got != want:
            raise FlashError(
                f"package meta.env {key}={got!r}, expected {want!r} (must be single-a)"
            )
    try:
        install_size = int(meta["INSTALL_SIZE"], 0)
    except (KeyError, ValueError):
        raise FlashError("package meta.env INSTALL_SIZE is missing or invalid")
    if install_size <= 0 or install_size % MTD_BLOCK:
        raise FlashError(f"package INSTALL_SIZE 0x{install_size:x} is not block-aligned")
    if len(core) - tool_len != install_size:
        raise FlashError(
            "package core layout mismatch: install size does not match embedded payload"
        )
    restored = hdr_bin + core[HDR_LEN:install_size]
    if len(restored) != install_size or restored[:4] != b"HDR3":
        raise FlashError("restored install image is not HDR3")
    if le32(restored, 4) != HDR_LEN:
        raise FlashError("restored install image header_len is not 0x100")
    inst_total = le32(restored, 8)
    inst_crc = le32(restored, 0x0C)
    inst_klen = le32(restored, 0x50)
    inst_rlen = le32(restored, 0x54)
    if inst_klen == 0 or inst_rlen != 0:
        raise FlashError("restored install image is not a kernel-only slot image")
    if inst_total > len(restored) or inst_total <= HDR_LEN:
        raise FlashError("restored install image HDR3 total_len is invalid")
    if crc32_jam(restored[HDR_LEN:inst_total]) != inst_crc:
        raise FlashError("restored install image HDR3 CRC mismatch")
    restored_sha = sha256_bytes(restored)

    return {
        "mode": meta["MODE"],
        "install_size": install_size,
        "restored_sha256": restored_sha,
        "kernel_len": inst_klen,
        "image_info": image_info.decode("ascii", "replace").strip(),
        "tool_size": tool_len,
        "tool_members": sorted(members),
    }


def load_package(path):
    p = pathlib.Path(path)
    if not p.is_file():
        raise FlashError(f"中转包不存在: {p}")
    size = p.stat().st_size
    if size <= 0:
        raise FlashError(f"中转包为空: {p}")
    if size >= STOCK_WEB_MAX:
        raise FlashError(
            f"中转包大小 {size} B >= 17 MiB ({STOCK_WEB_MAX} B) 原厂 Web 限制，拒绝上传"
        )
    data = p.read_bytes()
    if len(data) != size:
        raise FlashError(f"中转包读取大小不一致: stat {size} vs read {len(data)}")
    sha = sha256_bytes(data)
    if sha != KNOWN_PACKAGE_SHA256:
        raise FlashError(
            "中转包 SHA-256 不匹配，拒绝继续:\n"
            f"  got      {sha}\n"
            f"  expected {KNOWN_PACKAGE_SHA256}\n"
            "  （请从 GitHub Release 重新下载 = " + RELEASE_URL + "）"
        )
    if size != KNOWN_PACKAGE_SIZE:
        raise FlashError(
            f"中转包大小 {size} B != 期望 {KNOWN_PACKAGE_SIZE} B（SHA 已匹配，常量不一致）"
        )
    meta = verify_package_structure(data)
    return {
        "path": p,
        "data": data,
        "size": size,
        "sha256": sha,
        "meta": meta,
    }


def package_search_roots():
    roots = [pathlib.Path.cwd()]
    here = pathlib.Path(__file__).resolve().parent
    for p in (here, here.parent, here.parent.parent):
        if p not in roots:
            roots.append(p)
    return roots


def find_local_package():
    env_path = os.environ.get("G1425MB_PACKAGE")
    if env_path:
        p = pathlib.Path(env_path)
        if not p.is_file():
            raise FlashError(f"G1425MB_PACKAGE 指向的文件不存在: {p}")
        return p
    seen = set()
    for root in package_search_roots():
        cand = root / PACKAGE_NAME
        try:
            rp = cand.resolve()
        except OSError:
            continue
        if rp in seen:
            continue
        seen.add(rp)
        if cand.is_file():
            return cand
    return None


def download_package():
    dest = pathlib.Path.cwd() / PACKAGE_NAME
    tmp = dest.with_name(f".{dest.name}.part.{os.getpid()}")
    info(f"未找到本地中转包，从 GitHub Release 下载: {RELEASE_URL}")
    req = urllib.request.Request(RELEASE_URL, headers={"User-Agent": "g1425mb-flash/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total = r.headers.get("Content-Length")
            got = 0
            last_report = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if got - last_report >= 1024 * 1024:
                    last_report = got
                    if total and total.isdigit():
                        print(f"    {got // 1024} KiB / {int(total) // 1024} KiB", flush=True)
                    else:
                        print(f"    {got // 1024} KiB", flush=True)
        if got <= 0:
            raise FlashError("下载的中转包为空")
        os.replace(tmp, dest)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise FlashError(
                f"Release 附件尚不存在（HTTP 404）: {RELEASE_URL}\n"
                "  可先用 --package 指向本地中转包，或执行 curl 手动下载。"
            )
        raise FlashError(f"下载中转包失败: HTTP {e.code} {e.reason}")
    except urllib.error.URLError as e:
        raise FlashError(f"下载中转包失败（网络错误）: {e.reason}")
    except OSError as e:
        raise FlashError(f"下载/写入中转包失败: {e}")
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
    ok(f"已下载中转包到: {dest} ({dest.stat().st_size} B)")
    return dest


def resolve_package(path_arg, no_download):
    if path_arg:
        return pathlib.Path(path_arg)
    local = find_local_package()
    if local is not None:
        return local
    if no_download:
        raise FlashError(
            f"本地未找到 {PACKAGE_NAME}，且指定了 --no-download。\n"
            f"  请先下载到当前目录: curl -LO {RELEASE_URL}\n"
            "  或用 --package /path/... 指定本地文件。"
        )
    return download_package()


def check_ipv4(addr, label):
    import ipaddress

    try:
        ip = ipaddress.IPv4Address(addr)
    except ValueError:
        raise FlashError(f"{label} 不是合法 IPv4 地址: {addr!r}")
    return ip


def same_subnet_24(ip_a, ip_b):
    return str(ip_a).split(".")[:3] == str(ip_b).split(".")[:3]


def detect_host_ip(stock_ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((stock_ip, 80))
        return s.getsockname()[0]
    except OSError as e:
        raise FlashError(
            f"无法检测到通往原厂设备 {stock_ip} 的本机 IP: {e}"
        )
    finally:
        s.close()


def validate_host(stock_ip, host_ip_arg):
    import ipaddress

    stock = check_ipv4(stock_ip, "stock-ip")
    if stock.is_loopback or stock.is_multicast or stock.is_unspecified:
        raise FlashError(f"stock-ip 不能是环回/组播/未指定地址: {stock_ip}")
    host_str = host_ip_arg or detect_host_ip(stock_ip)
    host = check_ipv4(host_str, "host-ip")
    if host == stock:
        raise FlashError(f"host-ip {host} 与原厂设备 IP 相同；请检查主机网络")
    if host.is_loopback:
        raise FlashError(f"host-ip {host} 是环回地址；无法通过 LAN 访问原厂设备")
    net = ipaddress.IPv4Network(f"{stock}/24", strict=False)
    if host not in net:
        raise FlashError(
            f"主机 IP {host} 不在原厂设备网段 {net} 内。\n"
            "  请将主机网线接到原厂 LAN 口并通过 DHCP 获取地址"
            "（不改主机网络，不用 sudo），或确认 --stock-ip。"
        )
    return stock, host


def tcp_open(host, port=80, timeout=3.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def parse_http_response(raw):
    head, sep, body = raw.partition(b"\r\n\r\n")
    if not sep:
        head, body = raw, b""
    lines = head.split(b"\r\n")
    status = 0
    if lines:
        m = re.match(rb"HTTP/\d(?:\.\d)?\s+(\d{3})\b", lines[0])
        if m:
            status = int(m.group(1))
    headers = {}
    cookies = {}
    for line in lines[1:]:
        text = line.decode("latin1", "replace")
        k, sep2, v = text.partition(":")
        if not sep2:
            continue
        key = k.strip().lower()
        val = v.strip()
        headers.setdefault(key, []).append(val)
        if key == "set-cookie":
            pair = val.split(";", 1)[0]
            cname, eq, cval = pair.partition("=")
            if eq:
                cookies[cname.strip()] = cval.strip()
    return status, headers, body, cookies


class StockWeb:
    def __init__(self, host, port=80, timeout=10):
        self.host = host
        self.port = port
        self.timeout = timeout

    def request(self, method, path, body=None, headers=None, timeout=None):
        hdrs = {
            "Host": self.host,
            "Connection": "close",
            "User-Agent": "Mozilla/5.0",
        }
        data = body if body is not None else b""
        if body is not None:
            hdrs["Content-Length"] = str(len(data))
        if headers:
            hdrs.update(headers)
        req = (
            f"{method} {path} HTTP/1.0\r\n"
            + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items())
            + "\r\n"
        ).encode("latin1")
        try:
            s = socket.create_connection(
                (self.host, self.port), timeout=min(10, self.timeout)
            )
        except OSError as e:
            raise FlashError(f"连接 {self.host}:{self.port} 失败: {e}")
        s.settimeout(timeout if timeout is not None else self.timeout)
        try:
            s.sendall(req + data)
            out = bytearray()
            while True:
                try:
                    chunk = s.recv(65536)
                except socket.timeout:
                    raise FlashError(f"请求 {method} {path} 超时")
                if not chunk:
                    break
                out.extend(chunk)
        except OSError as e:
            raise FlashError(f"请求 {method} {path} 失败: {e}")
        finally:
            s.close()
        return bytes(out)


def extract_pubkey(index_text):
    m = re.search(
        r"-----BEGIN PUBLIC KEY-----(.*?)-----END PUBLIC KEY-----",
        index_text,
        re.S,
    )
    if not m:
        return None
    b64 = re.sub(r"[^A-Za-z0-9+/=]", "", m.group(1))
    if not b64:
        return None
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return (
        "-----BEGIN PUBLIC KEY-----\n"
        + "\n".join(lines)
        + "\n-----END PUBLIC KEY-----\n"
    )


def preflight_stock_page(web):
    """GET / and verify this is the stock Nokia/CMCC Web login page."""
    try:
        raw = web.request("GET", "/", timeout=10)
    except FlashError as e:
        raise FlashError(
            f"{e}。无法读取原厂 Web 首页，请检查网线和 IP（默认 192.168.1.1）。"
        )
    status, headers, body, cookies = parse_http_response(raw)
    text = body.decode("latin1", "replace")
    if status != 200:
        raise FlashError(
            f"原厂 Web 首页返回 HTTP {status}（期望 200）。"
            "设备可能不是原厂固件，或 --stock-ip 不正确。未写入设备。"
        )
    pubkey = extract_pubkey(text)
    if not pubkey or "login.cgi" not in text:
        raise FlashError(
            "未检测到 Nokia G-1425-MB 原厂 Web 登录页（缺少 RSA 公钥/ login.cgi）。\n"
            "  设备可能已经是 OpenWrt，或 IP/设备型号不对（本工具仅适用于原厂 "
            "G-1425-MB，不适用于 G-1425G-B）。未写入设备。"
        )
    ok("只读预检: 检测到原厂 Web 登录页与本次启动的 RSA 公钥")
    return pubkey


def stock_login(web, pubkey, user, password):
    if not password:
        raise FlashError("原厂 Web 管理员口令为空")
    key = os.urandom(16)
    iv = os.urandom(16)
    plain = (
        "newMethodLogin=1&name="
        + urllib.parse.quote(user, safe="")
        + "&pswd="
        + urllib.parse.quote(password, safe="")
    ).encode()
    try:
        with tempfile.TemporaryDirectory(prefix="g1425mb-") as td:
            pp = os.path.join(td, "pub.pem")
            with open(pp, "w") as f:
                f.write(pubkey)
            ct = subprocess.check_output(
                [
                    "openssl", "enc", "-aes-128-cbc",
                    "-K", key.hex(), "-iv", iv.hex(),
                ],
                input=plain,
                stderr=subprocess.DEVNULL,
            )
            aesinfo = base64.b64encode(key) + b" " + base64.b64encode(iv)
            ck = subprocess.check_output(
                [
                    "openssl", "pkeyutl", "-encrypt", "-pubin", "-inkey", pp,
                    "-pkeyopt", "rsa_padding_mode:pkcs1",
                ],
                input=aesinfo,
                stderr=subprocess.DEVNULL,
            )
    except FileNotFoundError:
        raise FlashError("本机缺少 openssl 命令，无法按原厂协议加密登录")
    except subprocess.CalledProcessError:
        raise FlashError("openssl 加密登录数据失败（原厂公钥可能无效）")
    body = ("encrypted=1&ct=" + b64url(ct) + "&ck=" + b64url(ck, dot=True)).encode()
    raw = web.request(
        "POST",
        "/login.cgi",
        body=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    status, headers, resp_body, cookies = parse_http_response(raw)
    sid = cookies.get("sid")
    lsid = cookies.get("lsid", "")
    if status != 200 or not sid:
        m = re.search(rb"err=([0-9,]+)", resp_body)
        if m:
            err = m.group(1).decode("ascii", "replace")
            if err == "1,51":
                raise FlashError(
                    "原厂 Web 登录返回 err=1,51：Web 服务尚未完全就绪。"
                    "请等待设备启动完成（约 1 分钟）后重试；未写入设备。"
                )
            raise FlashError(
                f"原厂 Web 登录失败（err={err}）：用户名或管理员口令错误。"
                "请确认账号口令；未写入设备。"
            )
        raise FlashError(
            f"原厂 Web 登录失败（HTTP {status}，未获得 sid）："
            "用户名/口令错误或 Web 尚未就绪。未写入设备。"
        )
    cookie_hdr = "; ".join(
        f"{k}={v}" for k, v in (("sid", sid), ("lsid", lsid)) if v
    )
    ok("只读预检: 原厂 Web 登录成功（sid/lsid 仅保存在内存，不输出、不落盘）")
    return cookie_hdr


def fetch_csrf_token(web, cookie_hdr):
    raw = web.request(
        "GET",
        "/mobile_up.cgi",
        headers={"Cookie": cookie_hdr},
        timeout=15,
    )
    status, headers, body, cookies = parse_http_response(raw)
    if status != 200:
        raise FlashError(
            f"读取 /mobile_up.cgi 失败（HTTP {status}）。"
            "当前固件可能不是原厂固件或登录会话无效。未写入设备。"
        )
    m = re.search(rb"csrf_token=([A-Za-z0-9]+)", body)
    if not m or b"doneUpload" not in body or b"startUpgrade" not in body:
        raise FlashError(
            "/mobile_up.cgi 中没有原厂升级页面的 csrf_token / doneUpload / startUpgrade；"
            "设备可能不是原厂固件。未写入设备。"
        )
    ok("只读预检: 已从 /mobile_up.cgi 获取 csrf_token（不在日志中显示）")
    return m.group(1).decode("ascii")


def build_multipart(package_data, filename, token, boundary):
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="csrf_token"\r\n\r\n'
        f"{token}\r\n"
    ).encode()
    body += (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="filename"; filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    body += package_data
    body += f"\r\n--{boundary}--\r\n".encode()
    return body


def upload_package(web, cookie_hdr, token, package_data, package_name):
    boundary = "----g1425mb" + uuid.uuid4().hex
    body = build_multipart(package_data, package_name, token, boundary)
    if len(body) >= STOCK_WEB_MAX:
        raise FlashError(
            f"multipart 请求体 {len(body)} B >= 17 MiB，原厂 Web 会拒绝；未发送"
        )
    hdrs = {
        "Host": web.host,
        "Content-Length": str(len(body)),
        "Connection": "close",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Cookie": cookie_hdr,
        "Referer": f"http://{web.host}/",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "User-Agent": "Mozilla/5.0",
    }
    req = (
        "POST /mobile_up.cgi HTTP/1.0\r\n"
        + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items())
        + "\r\n"
    ).encode("latin1")
    info(f"上传中转包 {package_name} ({len(package_data)} B)，等待原厂 Web 响应...")
    t0 = time.time()
    try:
        s = socket.create_connection((web.host, web.port), timeout=10)
    except OSError as e:
        raise FlashError(f"连接原厂 Web 上传接口失败: {e}。未发送中转包；请检查网线后重试。")
    s.settimeout(300)
    try:
        try:
            s.sendall(req + body)
        except OSError as e:
            raise FlashError(
                f"发送上传请求失败: {e}。上传未完整发送，原厂 Web 应会拒绝不完整包；"
                "请确认设备仍为原厂后再重试。"
            )
        resp = bytearray()
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                resp.extend(chunk)
        except (socket.timeout, OSError) as e:
            raise UploadUncertain(
                f"上传请求已完整发送，但读取原厂 Web 响应失败（{e}）。"
                "设备可能已经接受上传并开始升级；不要立即断电或重复刷机。"
                "保持供电，等待 1-2 分钟后检查 OpenWrt（192.168.1.1）或 UART 输出。"
            )
    finally:
        s.close()
    elapsed = time.time() - t0
    status, headers, resp_body, cookies = parse_http_response(bytes(resp))
    text = resp_body.decode("latin1", "replace")
    if status != 200:
        snippet = " ".join(text.split())[:200]
        raise FlashError(f"原厂 Web 上传返回 HTTP {status}: {snippet}")
    if "doneUpload" in text and "startUpgrade" in text:
        ok(f"原厂 Web 已接受中转包并开始升级（{elapsed:.1f}s，doneUpload/startUpgrade）")
        return
    if "failUpload" in text:
        m = re.search(r"failUpload\(([^)]*)\)", text)
        detail = (m.group(1) if m else " ".join(text.split()))[:200]
        raise FlashError(f"原厂 Web 拒绝上传: {detail}")
    snippet = " ".join(text.split())[:200]
    raise FlashError(
        f"原厂 Web 上传响应未确认升级开始（HTTP {status}）: {snippet}\n"
        "  未收到 doneUpload/startUpgrade；请检查设备状态后再决定是否重试。"
    )


def print_package_summary(pkg):
    m = pkg["meta"]
    info(f"中转包: {pkg['path']} ({pkg['size']} B < 17 MiB, {STOCK_WEB_MAX - pkg['size']} B margin)")
    ok(f"SHA-256 校验通过: {pkg['sha256']}")
    ok(
        "HDR3 中转包结构校验通过: image_info CRC / core CRC / tool CRC; "
        f"mode={m['mode']} install_size=0x{m['install_size']:x}"
    )
    ok(
        f"恢复后的 OpenWrt 安装镜像 HDR3 CRC 校验通过: sha256={m['restored_sha256']}"
    )
    ok("嵌入工具校验通过: static 32-bit LE MIPS helper, single-A flag [0,0,1,14], 6 个成员齐全")


def print_plan(pkg, stock_ip):
    info(
        f"刷机计划: 原厂 Web (stock A, http://{stock_ip}) -> "
        "OpenWrt/ImmortalWrt 25.12 single-A"
    )
    info(
        "将覆盖: 原厂 A/B 两个槽（mtd14 0x80000..0x2300000 与 "
        "mtd15 0x2300000..0x3f60000），清空 openwrt_data 区域，"
        "写入 wifi_cal（从原厂 /configs 提取）和 flag/flagback，随后自动重启。"
    )
    info(
        "将保留: bootloader、romfile、BMT/BBT、bosa、ri、config、"
        "wifi_cal、reserved1；不会写 u-boot/parameter_tags/wlan。"
    )
    warn(
        "单 A 没有原厂/B 槽回退。前置条件: 已完整备份原厂 NAND 并离线保存、"
        "供电稳定、知道原厂 Web 管理员口令、已准备 J431 UART 恢复手段。"
    )
    info(
        "本工具只通过原厂 Web /mobile_up.cgi 上传中转包；不执行任何 UART/TFTP 操作。"
    )


def confirm_and_countdown(pkg, stock_ip, yes):
    print_plan(pkg, stock_ip)
    if yes:
        return
    info("5 秒后开始上传（尚未写入设备）；现在按 Ctrl+C 可中止...")
    for n in range(5, 0, -1):
        print(f"    {n} ...", flush=True)
        time.sleep(1)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Nokia G-1425-MB one-shot flasher: stock Web -> OpenWrt single-A",
        epilog=(
            "管理员口令默认交互输入一次（不回显、不保存）；也可用环境变量 "
            "G1425MB_ADMIN_PASSWORD 提供。中转包也可通过 G1425MB_PACKAGE 或 "
            "--package 指定。脚本不保存任何凭据。"
        ),
    )
    ap.add_argument(
        "--package",
        help="本地中转包路径（默认在当前目录/仓库查找 g1425mb-stock-to-single-a.bin，找不到则从 GitHub Release 下载）",
    )
    ap.add_argument(
        "--no-download",
        action="store_true",
        help="本地找不到中转包时不联网下载",
    )
    ap.add_argument(
        "--stock-ip",
        default=DEFAULT_STOCK_IP,
        help=f"原厂 Web/LAN IP（默认 {DEFAULT_STOCK_IP}）",
    )
    ap.add_argument(
        "--host-ip",
        help="主机在原厂网段的 IP（默认自动检测本机路由源地址；不修改主机网络）",
    )
    ap.add_argument(
        "--admin-user",
        default=os.environ.get("G1425MB_ADMIN_USER", DEFAULT_ADMIN_USER),
        help=f"原厂 Web 管理员用户名（默认 {DEFAULT_ADMIN_USER}）",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="只校验中转包并打印提示/计划，不接触设备",
    )
    ap.add_argument(
        "--yes",
        action="store_true",
        help="跳过 5 秒倒计时（仍先做只读预检）",
    )
    args = ap.parse_args(argv)

    upload_started = False
    try:
        info("Nokia G-1425-MB 一键刷机: stock Web 原厂固件 -> OpenWrt 单 A")
        info(
            "前置提醒: 完整原厂 NAND 备份、稳定供电、原厂 Web 管理员口令、"
            "J431 UART 恢复手段；仅适用于 G-1425-MB (3FE 49990 AAAA)。"
        )
        pkg_path = resolve_package(args.package, args.no_download)
        info(f"使用中转包: {pkg_path}")
        pkg = load_package(pkg_path)
        print_package_summary(pkg)

        if args.dry_run:
            print_plan(pkg, args.stock_ip)
            info(
                f"Release: https://github.com/alkaid-ops/immortalwrt/releases/tag/{RELEASE_TAG}"
            )
            info("dry-run 完成: 只校验包并打印提示/计划；未接触设备，未上传，未写入。")
            return 0

        if not shutil.which("openssl"):
            raise FlashError("本机缺少 openssl 命令（用于原厂 RSA/AES 登录加密）")
        stock, host = validate_host(args.stock_ip, args.host_ip)
        info(f"主机 IP: {host}（与原厂设备 {stock} 同 /24；未修改主机网络，不用 sudo）")

        password = os.environ.get("G1425MB_ADMIN_PASSWORD")
        if password is None:
            if not sys.stdin.isatty():
                raise FlashError(
                    "需要原厂 Web 管理员口令：请在交互终端运行，或设置环境变量 "
                    "G1425MB_ADMIN_PASSWORD"
                )
            password = getpass.getpass("原厂 Web 管理员口令（输入不回显，不保存）: ")
        if not password:
            raise FlashError("未输入原厂 Web 管理员口令")

        if not tcp_open(str(stock), 80, 3.0):
            raise FlashError(
                f"无法连接原厂 Web http://{stock}/；请检查 LAN 网线、主机 DHCP 地址和 --stock-ip。"
                "未写入设备。"
            )
        web = StockWeb(str(stock), 80, timeout=10)
        pubkey = preflight_stock_page(web)
        cookie_hdr = stock_login(web, pubkey, args.admin_user, password)
        password = None
        token = fetch_csrf_token(web, cookie_hdr)
        ok(
            f"只读预检全部通过: 原厂固件已确认，包大小 {pkg['size']} B < 17 MiB，"
            "SHA-256 已校验，登录/csrf 就绪"
        )

        confirm_and_countdown(pkg, str(stock), args.yes)
        upload_started = True
        upload_package(web, cookie_hdr, token, pkg["data"], pkg["path"].name)
        ok("升级已开始：设备将执行静态助手写入并自动重启。")
        info(
            "请保持供电稳定，等待约 1-2 分钟。OpenWrt 默认 LAN 为 192.168.1.1"
            "（LuCI/SSH root 空密码，首次登录后请设置密码），LAN4 为 WAN DHCP；"
            "首次启动会自动格式化并挂载 /data。"
        )
        info(
            "若长时间无反应，参考 README 的 UART + RAM U-Boot 恢复流程；"
            "不要随意断电或重复上传中转包。"
        )
        return 0
    except UploadUncertain as e:
        print(f"\n[!] 上传状态不确定: {e}\n", file=sys.stderr)
        return 1
    except FlashError as e:
        print(f"\nERROR: {e}\n", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if upload_started:
            print(
                "\n已中止（上传已开始，设备可能收到不完整包；请等待并确认设备状态，不要立即断电）。",
                file=sys.stderr,
            )
        else:
            print("\n已中止：尚未上传，未写入设备。", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"\nERROR: {type(e).__name__}: {e}\n", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
