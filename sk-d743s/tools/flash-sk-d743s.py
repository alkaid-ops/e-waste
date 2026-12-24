#!/usr/bin/env python3
"""One-shot stock -> 6-MTD OpenWrt flasher for Skyworth SK-D743S.

This automates the hardware-validated route A (2026-12-24):
  stock Web admin login -> enable LAN Telnet -> Telnet su root
  -> upload padded 6-MTD slot image -> write stock kernel0 (slot 0)
  -> unmount/erase the six stock tail partitions (new rootfs_data)
  -> change only BootImageNum byte at others offset 22 (1 -> 0)
  -> verify read-back, sync, reboot.

The tool never writes u-boot, parameter_tags, wlan, usercfg or middleware,
and never overwrites the preserved stock slot 1 bytes at merged kernel
+0x2000000 (only the stock layout calls that partition "kernel1"; 6-MTD has
no separate kernel1 partition). It requires an existing complete stock
partition backup and a verified 6-MTD slot image. Credentials are never
stored by this script; pass them via environment variables or prompt.

Typical use (after the prerequisites: cable, stable power, full stock backup,
admin password, and sk-d743s-6mtd.uImage in cwd or SK_IMAGE):

    sudo python3 sk-d743s/tools/flash-sk-d743s.py

The script auto-finds the image, auto-adds/removes a temporary host /24 alias
when run as root, prompts once for the stock Web admin password, and proceeds
after all read-only preflight checks pass. Use --dry-run first if desired.
The hardware-validated sequence is documented in ../FLASHING.md. Use with care.
"""

import argparse
import base64
import getpass
import hashlib
import http.cookiejar
import http.server
import os
import pathlib
import re
import secrets
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

KNOWN_IMAGE_SHA256 = "56cce36e8355bd8ee18aae72cf8f281c201bdff9f89ab1372ecaa7f190bf172a"
KNOWN_IMAGE_SIZE = 12699740
KNOWN_PADDED_SHA256 = "aed1bf2f388a5d5a179bae6770876b240cb4cabd48dcb2e346eb1e90d777400f"
BLANK_2M_SHA256 = "4bda3a28f4ffe603c0ec1258c0034d65a1a0d35ab7bd523a834608adabf03cc5"
SLOT_MAGIC = bytes.fromhex("999999994444444455555555aaaaaaaa")
SLOT_HDR_SIZE = 0x1E0
UIMAGE_HDR_SIZE = 0x40
UIMAGE_MAGIC = b"\x27\x05\x19\x56"
MAX_SLOT_SIZE = 32 * 1024 * 1024
ERASE_BLOCK = 128 * 1024

STOCK_PARTITIONS = {
    "u-boot": 0x200000,
    "kernel0": 0x2000000,
    # Stock-layout slot 1 name only; after 6-MTD merge it is part of `kernel`.
    "kernel1": 0x2000000,
    "others": 0x600000,
    "parameter_tags": 0x400000,
    "usercfg": 0x800000,
    "middleware": 0x400000,
    "wlan": 0x400000,
    "phoneapp": 0x200000,
    "phoneapp1": 0x200000,
    "osgi": 0x1E00000,
    "osgi1": 0x1E00000,
    "plugin_data": 0x6000000,
    "awifi": 0x400000,
}
TAIL_PARTITIONS = ["phoneapp", "phoneapp1", "osgi", "osgi1", "plugin_data", "awifi"]
TEL_URL_PATH = "/getpage.gch?pid=1002&nextpage=tele_sec_tserver_t.gch"
WLAN_URL_PATH = "/getpage.gch?pid=1002&nextpage=pon_net_wlan_conf_t.gch"


class FlashError(RuntimeError):
    pass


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


def parse_slot_image(data):
    """Validate the SK-D743S 0x1e0 slot header + Legacy uImage."""
    if len(data) < SLOT_HDR_SIZE + UIMAGE_HDR_SIZE:
        raise FlashError("slot image is too short")
    if data[:16] != SLOT_MAGIC:
        raise FlashError("slot header magic mismatch")
    total = le32(data, 0x54)
    ulen = le32(data, 0x58)
    uoff = le32(data, 0x5C)
    uicrc = le32(data, 0x60)
    status = le32(data, 0x64)
    hcrc = le32(data, 0x118)
    if uoff != SLOT_HDR_SIZE:
        raise FlashError(f"uImage offset {uoff:#x} is not 0x1e0")
    if total != SLOT_HDR_SIZE + ulen:
        raise FlashError("slot total length does not equal 0x1e0 + uImage length")
    if total != len(data):
        raise FlashError(f"file size {len(data)} does not match slot total length {total}")
    if status != 0:
        raise FlashError(f"slot status field is {status}, expected 0")
    if total > MAX_SLOT_SIZE or ((total + 15) // 16) * 16 > MAX_SLOT_SIZE:
        raise FlashError("slot image exceeds the 32 MiB raw slot 0 envelope")
    if (zlib.crc32(data[0x14:0x118]) & 0xFFFFFFFF) != hcrc:
        raise FlashError("slot header CRC mismatch")
    uimage = data[SLOT_HDR_SIZE:SLOT_HDR_SIZE + ulen]
    if len(uimage) < UIMAGE_HDR_SIZE or uimage[:4] != UIMAGE_MAGIC:
        raise FlashError("Legacy uImage magic mismatch")
    ihcrc, ts, size, load, entry, dcrc = struct.unpack_from(">IIIIII", uimage, 4)
    if size > len(uimage) - UIMAGE_HDR_SIZE:
        raise FlashError("uImage payload truncated")
    calc_ihcrc = zlib.crc32(uimage[:4] + b"\0\0\0\0" + uimage[8:UIMAGE_HDR_SIZE]) & 0xFFFFFFFF
    if calc_ihcrc != ihcrc:
        raise FlashError("uImage header CRC mismatch")
    payload = uimage[UIMAGE_HDR_SIZE:UIMAGE_HDR_SIZE + size]
    if (zlib.crc32(payload) & 0xFFFFFFFF) != dcrc:
        raise FlashError("uImage data CRC mismatch")
    if (zlib.crc32(uimage) & 0xFFFFFFFF) != uicrc:
        raise FlashError("slot uImage CRC mismatch")
    os_, arch, itype, comp = uimage[28:32]
    if (os_, arch, itype, comp) != (5, 2, 2, 0):
        raise FlashError(f"unexpected uImage os/arch/type/comp {os_}/{arch}/{itype}/{comp}")
    version = data[0x24:0x2C].split(b"\0", 1)[0].decode("latin1", "replace")
    name = uimage[32:64].split(b"\0", 1)[0].decode("latin1", "replace")
    return {
        "version": version,
        "name": name,
        "total": total,
        "uimage_len": ulen,
        "uimage_crc": uicrc,
        "header_crc": hcrc,
        "load": load,
        "entry": entry,
        "timestamp": ts,
    }


def auto_find_image():
    env_img = os.environ.get("SK_IMAGE")
    if env_img:
        return env_img
    names = [
        "sk-d743s-6mtd.uImage",
        "sk-d743s-6mtd-pad.bin",
        "sk-d743s-backup/sk-d743s-6mtd.uImage",
        "sk-d743s-backup/sk-d743s-6mtd-pad.bin",
    ]
    roots = [pathlib.Path.cwd()]
    here = pathlib.Path(__file__).resolve().parent
    for p in [here, here.parent, here.parent.parent, here.parent.parent.parent]:
        if p not in roots:
            roots.append(p)
    seen = set()
    for root in roots:
        for name in names:
            cand = (root / name)
            try:
                rp = cand.resolve()
            except OSError:
                continue
            if rp in seen:
                continue
            seen.add(rp)
            if cand.is_file():
                return str(cand)
    raise FlashError(
        "SK-D743S image not found. Put sk-d743s-6mtd.uImage in the current directory "
        "(or pass --image /path/... or set SK_IMAGE=/path/...)."
    )


def load_and_validate_image(path, expected_sha=None, allow_unknown=False):
    p = pathlib.Path(path)
    if not p.is_file():
        raise FlashError(f"image not found: {p}")
    blob = p.read_bytes()
    # Accept either the raw slot image or an erase-block-padded .bin copy.
    raw = blob
    if len(blob) >= 0x60 and blob[:16] == SLOT_MAGIC:
        total_hdr = le32(blob, 0x54)
        if (len(blob) > total_hdr and len(blob) % ERASE_BLOCK == 0
                and total_hdr > SLOT_HDR_SIZE and blob[total_hdr:] == b"\xff" * (len(blob) - total_hdr)):
            raw = blob[:total_hdr]
    raw_sha = sha256_bytes(raw)
    if expected_sha is None and not allow_unknown:
        expected_sha = KNOWN_IMAGE_SHA256
    if expected_sha is not None and raw_sha != expected_sha.lower():
        raise FlashError(
            f"image SHA-256 mismatch:\n  got      {raw_sha}\n  expected {expected_sha.lower()}"
        )
    meta = parse_slot_image(raw)
    if meta["version"] != "OWRT":
        if not allow_unknown:
            raise FlashError(f"unexpected slot version {meta['version']!r} (expected OWRT)")
        warn(f"unusual slot version {meta['version']!r} allowed by --allow-unknown-image")
    pad_len = ((len(raw) + ERASE_BLOCK - 1) // ERASE_BLOCK) * ERASE_BLOCK
    padded = raw + b"\xff" * (pad_len - len(raw))
    padded_sha = sha256_bytes(padded)
    if raw_sha == KNOWN_IMAGE_SHA256 and padded_sha != KNOWN_PADDED_SHA256:
        raise FlashError("internal inconsistency in known padded image hash")
    return {
        "path": p,
        "raw": raw,
        "padded": padded,
        "raw_size": len(raw),
        "raw_sha": raw_sha,
        "padded_size": len(padded),
        "padded_sha": padded_sha,
        "blocks": len(padded) // ERASE_BLOCK,
        "meta": meta,
    }


def check_same_subnet(host_ip, stock_ip):
    try:
        socket.inet_aton(host_ip)
        socket.inet_aton(stock_ip)
    except OSError:
        return False
    return host_ip.split(".")[:3] == stock_ip.split(".")[:3]


def _ip_binary():
    for cand in (shutil.which("ip"), "/sbin/ip", "/usr/sbin/ip", "/bin/ip"):
        if cand and os.path.exists(cand):
            return cand
    raise FlashError("Linux 'ip' command not found; configure host IP manually and pass --host-ip")


def _run_ip(ip_bin, args):
    return subprocess.run([ip_bin] + args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def list_ipv4_addrs(ip_bin):
    r = _run_ip(ip_bin, ["-4", "-o", "addr", "show"])
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)/(\d+)", line)
        if m:
            out.append((m.group(2), int(m.group(3)), m.group(1).split("@", 1)[0]))
    return out


def detect_iface(ip_bin):
    r = _run_ip(ip_bin, ["route", "show", "default"])
    m = re.search(r"\bdefault\b.*\bdev\s+(\S+)", r.stdout)
    if m:
        return m.group(1)
    for name in sorted(os.listdir("/sys/class/net")) if os.path.isdir("/sys/class/net") else []:
        if name == "lo" or name.startswith(("docker", "br-", "veth", "virbr", "tun", "tap")):
            continue
        carrier = pathlib.Path("/sys/class/net") / name / "carrier"
        try:
            if carrier.read_text().strip() == "1":
                return name
        except OSError:
            continue
    return None


def ensure_host_ip(stock_ip, requested_ip=None, iface_hint=None):
    """Return (host_ip, cleanup_callback). Optionally add/remove a temp /24 alias as root."""
    if requested_ip:
        if not check_same_subnet(requested_ip, stock_ip):
            raise FlashError(
                f"--host-ip {requested_ip} is not in stock subnet {stock_ip}/24"
            )
        return requested_ip, None
    ip_bin = _ip_binary()
    addrs = list_ipv4_addrs(ip_bin)
    for addr, prefix, dev in addrs:
        if check_same_subnet(addr, stock_ip):
            return addr, None
    if os.geteuid() != 0:
        raise FlashError(
            f"no host IPv4 address in stock subnet {stock_ip}/24.\n"
            "    Run this command with sudo so it can automatically add/remove a temporary\n"
            "    address (e.g. 192.168.1.132/24), or add one manually / pass --host-ip."
        )
    iface = iface_hint or detect_iface(ip_bin)
    if not iface:
        raise FlashError("could not auto-detect host Ethernet interface; pass --iface eth0")
    prefix3 = stock_ip.split(".")[:3]
    used = {a for a, _, _ in addrs}
    temp_ip = None
    for last in range(132, 250):
        cand = ".".join(prefix3 + [str(last)])
        if cand not in used and cand != stock_ip:
            temp_ip = cand
            break
    if not temp_ip:
        raise FlashError("could not choose a temporary host IP in stock subnet")
    r = _run_ip(ip_bin, ["addr", "add", f"{temp_ip}/24", "dev", iface])
    if r.returncode != 0:
        raise FlashError(
            f"failed to add temporary host IP {temp_ip}/24 on {iface}: {r.stderr.strip()}"
        )
    info(f"auto-added temporary host IP {temp_ip}/24 on {iface}")
    def cleanup():
        rr = _run_ip(ip_bin, ["addr", "del", f"{temp_ip}/24", "dev", iface])
        if rr.returncode == 0:
            info(f"removed temporary host IP {temp_ip}/24 from {iface}")
        else:
            warn(f"could not remove temporary IP {temp_ip}/24 from {iface}: {rr.stderr.strip()}")
    return temp_ip, cleanup


class QuietHTTPHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


class ImageHTTPServer:
    def __init__(self, directory, port=0):
        handler = lambda *a, **kw: QuietHTTPHandler(*a, directory=str(directory), **kw)
        self.httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self.port

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def decode_transfer_escape(s):
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)


def parse_transfer_values(html):
    vals = {}
    for m in re.finditer(r"Transfer_meaning\('([^']+)','([^']*)'", html):
        key = m.group(1)
        val = decode_transfer_escape(m.group(2))
        vals.setdefault(key, []).append(val)
    return vals


class StockWeb:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )
        self.opener.addheaders = [("User-Agent", "curl/8.0")]

    def get(self, path, timeout=8):
        try:
            with self.opener.open(self.base + path, timeout=timeout) as r:
                return r.status, r.read().decode("latin1", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("latin1", "replace")

    def post(self, path, fields, timeout=8):
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return r.status, r.read().decode("latin1", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("latin1", "replace")


def stock_web_login(base, user, password):
    info(f"Logging in to stock Web {base} as {user} ...")
    web = StockWeb(base)
    login_resp = web.post(
        "/",
        {
            "action": "login",
            "username": user,
            "logincode": base64.b64encode(password.encode()).decode(),
            "Frm_Logintoken": "0",
            "ieversion": "1",
            "hidden": "telnet",
        },
    )
    status, page = web.get(TEL_URL_PATH)
    token = extract_session_token(page)
    if not token:
        raise FlashError(
            "stock Web login failed or account is not an administrator "
            f"(GET Telnet page HTTP {status}, size {len(page)}).\n"
            "    Use an admin account (Right=1); if the admin password is unknown, "
            "perform a stock factory reset first (after a full backup)."
        )
    ok("Stock Web admin session ready")
    return web, token


def extract_session_token(html):
    m = re.search(r'var session_token\s*=\s*"([^"]+)"', html)
    return m.group(1) if m else None


def scrape_wlan_keypassphrases(web):
    try:
        status, page = web.get(WLAN_URL_PATH, timeout=8)
    except Exception as e:
        warn(f"could not fetch stock WLAN page for dynamic Telnet password: {e}")
        return []
    if status != 200:
        warn(f"stock WLAN page returned HTTP {status}; skipping dynamic password")
        return []
    vals = parse_transfer_values(page).get("KeyPassphrase", [])
    out = []
    for v in vals:
        if v and v not in out:
            out.append(v)
    return out


def enable_telnet(web, token, telnet_password):
    info("Enabling LAN Telnet (WAN Telnet disabled) ...")
    status, resp = web.post(
        TEL_URL_PATH,
        {
            "_SESSION_TOKEN": token,
            "TS_Enable": "1",
            "Wan_Enable": "0",
            "Lan_Enable": "1",
            "TS_UName": "root",
            "TS_UPwd": telnet_password,
            "IF_ACTION": "apply",
        },
    )
    vals = parse_transfer_values(resp)
    for key in ("IF_ERRORSTR", "TS_Enable", "Wan_Enable", "Lan_Enable"):
        if key not in vals or not vals[key]:
            raise FlashError(f"Telnet config response missing {key} (HTTP {status})")
    err = vals["IF_ERRORSTR"][-1]
    ts = vals["TS_Enable"][-1]
    wan = vals["Wan_Enable"][-1]
    lan = vals["Lan_Enable"][-1]
    if err != "SUCC":
        if any("过期" in v or "expired" in v.lower() for v in vals["IF_ERRORSTR"]):
            raise FlashError(
                "stock Web Telnet config page expired; re-run the tool to fetch a fresh session token"
            )
        raise FlashError(f"stock Web rejected Telnet config: IF_ERRORSTR={err!r}")
    if (ts, wan, lan) != ("1", "0", "1"):
        raise FlashError(
            f"unexpected Telnet config result: TS_Enable={ts} Wan_Enable={wan} Lan_Enable={lan}"
        )
    ok("Telnet enabled on LAN (TS_Enable=1, Lan_Enable=1, Wan_Enable=0)")


def tcp_open(host, port, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_tcp_open(host, port, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if tcp_open(host, port, 1.0):
            return True
        time.sleep(0.5)
    return False


class TelnetClient:
    """Minimal stock-BusyBox Telnet client with IAC stripping and marker runs."""

    def __init__(self, host, port=23, timeout=10):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.setblocking(False)
        self.seq = 0

    @staticmethod
    def strip_iac(data):
        out = bytearray()
        i = 0
        while i < len(data):
            b = data[i]
            if b == 255 and i + 1 < len(data):
                c = data[i + 1]
                if c == 255:
                    out.append(255)
                    i += 2
                elif c in (251, 252, 253, 254) and i + 2 < len(data):
                    i += 3
                elif c == 250:
                    j = data.find(bytes([255, 240]), i + 2)
                    if j < 0:
                        break
                    i = j + 2
                else:
                    i += 2
            else:
                out.append(b)
                i += 1
        txt = bytes(out).decode("latin1", "replace")
        txt = txt.replace("\r", "")
        txt = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", txt)
        return txt

    def _recv(self, duration):
        end = time.time() + duration
        got = b""
        while time.time() < end:
            r, _, _ = select.select([self.sock], [], [], 0.1)
            if not r:
                if got:
                    break
                continue
            try:
                data = self.sock.recv(8192)
            except BlockingIOError:
                continue
            if not data:
                break
            got += data
        return got

    def wait_any(self, patterns, timeout):
        acc = b""
        end = time.time() + timeout
        while time.time() < end:
            d = self._recv(0.25)
            if d:
                acc += d
            txt = self.strip_iac(acc)
            for idx, pat in enumerate(patterns):
                if re.search(pat, txt):
                    return idx, txt
        raise FlashError(f"Telnet timeout waiting for {patterns!r}; tail={self.strip_iac(acc)[-400:]!r}")

    def send_line(self, text):
        self.sock.sendall(text.encode() + b"\r\n")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def run(self, cmd, timeout=40):
        self.seq += 1
        marker = f"__SKTOOL_{self.seq}__"
        self.sock.sendall((cmd + f"; echo {marker}$?").encode() + b"\r\n")
        acc = b""
        end = time.time() + timeout
        pat = re.compile(re.escape(marker) + r"(\d+)")
        while time.time() < end:
            d = self._recv(0.25)
            if d:
                acc += d
            txt = self.strip_iac(acc)
            m = pat.search(txt)
            if m:
                before = txt[:m.start()]
                return int(m.group(1)), before.strip()
        raise FlashError(f"Telnet command timeout ({timeout}s): {cmd[:120]!r}")

    def run_ok(self, cmd, timeout=40, expect=None):
        rc, out = self.run(cmd, timeout=timeout)
        if rc != 0:
            raise FlashError(f"device command failed rc={rc}: {cmd[:160]!r}\n{out[-600:]}")
        if expect is not None and expect not in out:
            raise FlashError(f"device command output missing {expect!r}: {cmd[:160]!r}\n{out[-600:]}")
        return out


def telnet_login(host, user, password_candidates, allow_echo_off=True):
    last_err = None
    for idx, password in enumerate(password_candidates[:2]):
        cli = None
        try:
            if idx:
                info("Retrying Telnet login with fallback password ...")
            cli = TelnetClient(host, 23, timeout=8)
            cli.wait_any([r"Login:"], 8)
            cli.send_line(user)
            cli.wait_any([r"Password:"], 8)
            cli.send_line(password)
            which, txt = cli.wait_any(
                [r"~ \$", r"/ #", r"Password is incorrect", r"login failed", r"Admin authority", r"locked"],
                6,
            )
            if which >= 2:
                raise FlashError(f"Telnet authentication failed: {txt[-200:]!r}")
            ok(f"Telnet login succeeded as {user}")
            if allow_echo_off:
                cli.sock.sendall(b"stty -echo 2>/dev/null\r\n")
                time.sleep(0.35)
                cli._recv(0.25)
            return cli
        except FlashError as e:
            last_err = e
            if cli:
                cli.close()
            continue
        except Exception:
            if cli:
                cli.close()
            raise
    raise FlashError(
        f"Telnet login failed with provided/derived passwords ({last_err}). "
        "Use --telnet-password with the actual stock Telnet password; avoid too many retries (lockout)."
    )


def escalate_root(cli, root_password):
    rc, out = cli.run("id", timeout=8)
    if "uid=0(root)" in out:
        ok("already root")
        return
    if "uid=" not in out:
        raise FlashError(f"unexpected id output after Telnet login: {out[-300:]!r}")
    info("Escalating with su ...")
    cli.send_line("su")
    try:
        cli.wait_any([r"Password:"], 5)
    except FlashError:
        raise FlashError("su did not prompt for a password")
    cli.send_line(root_password)
    which, txt = cli.wait_any([r"/ #", r"incorrect", r"failure", r"denied", r"~ \$"], 6)
    if which != 0:
        raise FlashError(
            "su root failed (wrong --root-password?). "
            "By default the tool uses the Web admin password; pass --root-password if different."
        )
    rc, out = cli.run("id", timeout=8)
    if rc != 0 or "uid=0(root)" not in out:
        raise FlashError(f"failed to obtain root shell: {out[-300:]!r}")
    ok("root shell ready (uid=0)")


def parse_proc_mtd(text):
    parts = {}
    for line in text.splitlines():
        m = re.match(r'\s*mtd(\d+):\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+"([^"]*)"', line)
        if not m:
            continue
        idx, size, erasesize, name = int(m.group(1)), int(m.group(2), 16), int(m.group(3), 16), m.group(4)
        key = name.strip().replace(" ", "_")
        parts[key] = {"idx": idx, "size": size, "erasesize": erasesize, "name": name}
    return parts


def preflight_stock(cli):
    info("Checking stock MTD layout ...")
    out = cli.run_ok("cat /proc/mtd", timeout=10)
    parts = parse_proc_mtd(out)
    missing = [k for k in STOCK_PARTITIONS if k not in parts]
    if missing:
        raise FlashError(
            "device is not in the expected stock 15-MTD layout; missing: "
            f"{', '.join(missing)}. Nothing was written."
        )
    wrong = []
    for k, want in STOCK_PARTITIONS.items():
        got = parts[k]["size"]
        if got != want:
            wrong.append(f"{k}: size {got:#x} != {want:#x}")
        if parts[k]["erasesize"] != ERASE_BLOCK:
            wrong.append(f"{k}: erasesize {parts[k]['erasesize']:#x} != {ERASE_BLOCK:#x}")
    if wrong:
        raise FlashError("unexpected stock partition geometry: " + "; ".join(wrong))
    for k in ("u-boot", "kernel0", "kernel1", "others", "parameter_tags", "wlan", "usercfg", "middleware"):
        p = parts[k]
        if k == "kernel1":
            info(f"  stock kernel1 (slot 1, preserved; never written, becomes merged kernel +0x2000000): "
                 f"/dev/mtd{p['idx']} size={p['size']:#x}")
        else:
            info(f"  {k}: /dev/mtd{p['idx']} size={p['size']:#x}")

    def dev(name):
        return f"/dev/mtd{parts[name]['idx']}"

    head = read_hex(cli, dev("kernel0"), 0, 16)
    if head.hex() != SLOT_MAGIC.hex():
        raise FlashError(
            f"stock kernel0 ({dev('kernel0')}) does not start with the expected slot magic: {head.hex()}"
        )
    others = read_hex(cli, dev("others"), 0, 32)
    if len(others) < 23 or others[22] != ord("1"):
        raise FlashError(
            f"stock others ({dev('others')}) byte 22 is {others[22:23]!r}, expected ASCII '1' (0x31). "
            "Nothing was written."
        )
    if bytes(others[:22]) != b"BootImageNum=0x0000000":
        raise FlashError(f"unexpected others header prefix: {bytes(others[:24])!r}")
    ok(f"stock layout verified; kernel0={dev('kernel0')}, others={dev('others')}")
    return parts


def read_hex(cli, dev, offset, count):
    cmd = (
        f"rm -f /tmp/sk_hex.bin; mtd_debug read {dev} {offset} {count} /tmp/sk_hex.bin >/dev/null 2>&1 "
        "&& od -An -tx1 -v /tmp/sk_hex.bin; rm -f /tmp/sk_hex.bin"
    )
    rc, out = cli.run(cmd, timeout=20)
    if rc != 0:
        raise FlashError(f"mtd_debug read failed on {dev}: {out[-300:]}")
    vals = []
    for line in out.replace("\r", "").splitlines():
        if re.fullmatch(r"\s*(?:[0-9a-f]{2}\s*)+", line):
            vals.extend(int(x, 16) for x in line.split())
    if len(vals) < count:
        raise FlashError(f"short read from {dev}: wanted {count}, parsed {len(vals)}: {out[-300:]!r}")
    return bytes(vals[:count])


def parse_mount_points(cli):
    out = cli.run_ok("mount", timeout=10)
    points = set()
    for line in out.splitlines():
        m = re.search(r"\son\s+(/\S*)\s+type\s+", line)
        if m:
            points.add(m.group(1))
    return points


def find_java_pids(cli):
    out = cli.run_ok("ps", timeout=10)
    pids = []
    for line in out.splitlines():
        if "java" not in line or not ("felix.jar" in line or "/usr/local/osgi" in line):
            continue
        m = re.match(r"\s*(\d+)\s+", line)
        if m:
            pids.append(int(m.group(1)))
    return pids


def prepare_and_erase_tail(cli, parts):
    info("Unmounting stock tail JFFS2 mounts (upgrade_module, osgi, /usr/data) ...")
    for p in ("/usr/local/upgrade_module", "/usr/data", "/usr/local/osgi"):
        cli.run(f"umount {p} 2>/dev/null || true", timeout=10)
    mounts = parse_mount_points(cli)
    busy = [p for p in ("/usr/local/upgrade_module", "/usr/data", "/usr/local/osgi") if p in mounts]
    if busy:
        pids = find_java_pids(cli)
        if pids:
            for pid in pids:
                info(f"stopping stock java pid {pid} holding /usr/data ...")
                cli.run(f"kill -9 {pid} 2>/dev/null || true", timeout=5)
            time.sleep(1)
        for p in ("/usr/local/upgrade_module", "/usr/data", "/usr/local/osgi"):
            cli.run(f"umount {p} 2>/dev/null || true", timeout=10)
        mounts = parse_mount_points(cli)
        still = [p for p in ("/usr/local/upgrade_module", "/usr/data", "/usr/local/osgi") if p in mounts]
        if still:
            raise FlashError(
                "could not unmount stock tail filesystems: "
                f"{', '.join(still)}. Aborting before any tail erase."
            )
    tail_idx = {parts[k]["idx"] for k in TAIL_PARTITIONS}
    end = time.time() + 8
    while time.time() < end:
        out = cli.run_ok("ps", timeout=10)
        alive = []
        for line in out.splitlines():
            m = re.search(r"jffs2_gcd_mtd(\d+)", line)
            if m and int(m.group(1)) in tail_idx:
                alive.append(m.group(0))
        if not alive:
            break
        time.sleep(0.5)
    else:
        raise FlashError(f"tail JFFS2 GC threads still running: {alive}; aborting before erase")

    for k in TAIL_PARTITIONS:
        p = parts[k]
        dev = f"/dev/mtd{p['idx']}"
        size = p["size"]
        info(f"Erasing {k} ({dev}, {size:#x}) ...")
        out = cli.run_ok(f"mtd_debug erase {dev} 0 0x{size:x}", timeout=90)
        if "Erased" not in out:
            raise FlashError(f"mtd_debug erase {dev} gave unexpected output: {out[-300:]}")
    info("Verifying erased tail is all 0xff (2 MiB SHA-256 chunks) ...")
    for k in TAIL_PARTITIONS:
        p = parts[k]
        dev = f"/dev/mtd{p['idx']}"
        nchunks = p["size"] // (2 * 1024 * 1024)
        assert p["size"] % (2 * 1024 * 1024) == 0
        cmd = (
            f"bad=0; i=0; while [ $i -lt {nchunks} ]; do "
            f"off=$((i*2097152)); "
            f"mtd_debug read {dev} $off 2097152 /tmp/sk_blank.bin >/dev/null 2>&1 || bad=1; "
            "h=$(sha256sum /tmp/sk_blank.bin); h=${h%% *}; "
            f'[ "$h" = "{BLANK_2M_SHA256}" ] || {{ echo BAD $off $h; bad=1; }}; '
            "i=$((i+1)); done; echo CHECK_bad=$bad; rm -f /tmp/sk_blank.bin"
        )
        rc, out = cli.run(cmd, timeout=60 + nchunks * 6)
        if rc != 0 or f"CHECK_bad=0" not in out or "BAD" in out:
            raise FlashError(f"blank verification failed for {k} ({dev}):\n{out[-1200:]}")
        ok(f"  {k}: blank verified ({p['size'] // (1024 * 1024)} MiB)")
    first = read_hex(cli, f"/dev/mtd{parts[TAIL_PARTITIONS[0]]['idx']}", 0, 16)
    if first != b"\xff" * 16:
        raise FlashError(f"rootfs_data start is not blank: {first.hex()}")
    ok("tail partitions fully erased; rootfs_data start is 0xff")


def write_slot0(cli, parts, img):
    dev = f"/dev/mtd{parts['kernel0']['idx']}"
    padded_len = img["padded_size"]
    info(f"Writing 6-MTD slot image to stock kernel0 ({dev}), {padded_len} bytes / {img['blocks']} blocks ...")
    out = cli.run_ok(f"mtd_debug erase {dev} 0 0x{padded_len:x}", timeout=90)
    if "Erased" not in out:
        raise FlashError(f"erase failed on {dev}: {out[-300:]}")
    blank = read_hex(cli, dev, 0, 16)
    if blank != b"\xff" * 16:
        raise FlashError(f"kernel0 slot start did not erase blank: {blank.hex()}")
    cli.run_ok(f"nandwrite -p -s 0 {dev} /tmp/sk-slot-6mtd-pad.bin", timeout=180)
    info("Reading back slot 0 from NAND for SHA-256 verification ...")
    cli.run_ok(
        f"mtd_debug read {dev} 0 {padded_len} /tmp/sk-k0-rb.bin >/dev/null 2>&1",
        timeout=120,
    )
    rb_out = cli.run_ok("sha256sum /tmp/sk-k0-rb.bin", timeout=30)
    m = re.search(r"\b([0-9a-f]{64})\b", rb_out)
    if not m:
        raise FlashError(f"could not parse read-back SHA-256: {rb_out[-300:]!r}")
    rb_sha = m.group(1)
    cli.run(f"rm -f /tmp/sk-k0-rb.bin", timeout=10)
    if rb_sha != img["padded_sha"]:
        raise FlashError(
            f"NAND read-back SHA-256 mismatch: got {rb_sha}, expected {img['padded_sha']}.\n"
            "    BootImageNum was NOT changed; stock slot 1 remains active and the device can still boot stock."
        )
    head = read_hex(cli, dev, 0, 64)
    if head[:16] != SLOT_MAGIC or head[0x24:0x28] != b"OWRT":
        raise FlashError(f"read-back slot header looks wrong: {head[:48].hex()}")
    ok(f"slot 0 written and verified: sha256={rb_sha}")


def patch_others(cli, parts):
    dev = f"/dev/mtd{parts['others']['idx']}"
    info("Preparing BootImageNum=0 block for others (one-byte change at offset 22) ...")
    cli.run_ok(f"mtd_debug read {dev} 0 131072 /tmp/sk-others.orig >/dev/null 2>&1", timeout=20)
    out = cli.run_ok("wc -c < /tmp/sk-others.orig", timeout=10)
    if not re.search(r"\b131072\b", out):
        raise FlashError(f"unexpected others block size output: {out!r}")
    orig_hex = read_hex(cli, dev, 0, 32)
    if len(orig_hex) < 23 or orig_hex[22] != ord("1"):
        raise FlashError(f"others offset 22 is not ASCII '1': {orig_hex[22:23]!r}")
    cmd = (
        "busybox head -c 22 /tmp/sk-others.orig > /tmp/sk-others.new; "
        "printf '0' >> /tmp/sk-others.new; "
        "busybox tail -c +24 /tmp/sk-others.orig >> /tmp/sk-others.new"
    )
    cli.run_ok(cmd, timeout=20)
    out = cli.run_ok("wc -c < /tmp/sk-others.new", timeout=10)
    if not re.search(r"\b131072\b", out):
        raise FlashError(f"unexpected generated block size: {out!r}")
    rc, diff = cli.run("busybox cmp -l /tmp/sk-others.orig /tmp/sk-others.new", timeout=15)
    lines = [" ".join(ln.split()) for ln in diff.splitlines()
             if re.fullmatch(r"\d+\s+[0-7]+\s+[0-7]+", ln.strip())]
    if rc != 1 or lines != ["23 61 60"]:
        raise FlashError(
            "generated others block is not a single-byte change at offset 22 "
            f"(cmp rc={rc}, lines={lines!r}). Nothing was written to others."
        )
    ok("generated block differs from original only at byte 23 (offset 22): '1' (061) -> '0' (060)")

    out = cli.run_ok(f"mtd_debug erase {dev} 0 0x20000", timeout=30)
    if "Erased" not in out:
        raise FlashError(f"erase failed on others ({dev}): {out[-300:]}")
    cli.run_ok(f"nandwrite -p -s 0 {dev} /tmp/sk-others.new", timeout=60)
    cli.run_ok(f"mtd_debug read {dev} 0 131072 /tmp/sk-others-rb.bin >/dev/null 2>&1", timeout=20)
    rb_out = cli.run_ok("md5sum /tmp/sk-others-rb.bin /tmp/sk-others.new", timeout=15)
    md5s = re.findall(r"\b([0-9a-f]{32})\b", rb_out)
    if len(md5s) < 2 or md5s[0] != md5s[1]:
        raise FlashError(f"others read-back MD5 mismatch: {rb_out[-300:]!r}")
    rc, diff = cli.run(f"busybox cmp -l /tmp/sk-others.orig /tmp/sk-others-rb.bin", timeout=15)
    lines = [" ".join(ln.split()) for ln in diff.splitlines()
             if re.fullmatch(r"\d+\s+[0-7]+\s+[0-7]+", ln.strip())]
    if rc != 1 or lines != ["23 61 60"]:
        raise FlashError(
            "flashed others block does not differ from original only at offset 22; not rebooting! "
            f"(cmp rc={rc}, lines={lines!r})"
        )
    rb_head = read_hex(cli, dev, 0, 32)
    if rb_head[:22] != b"BootImageNum=0x0000000" or rb_head[22] != ord("0"):
        raise FlashError(f"others read-back header bad: {rb_head[:32].hex()}")
    cli.run("rm -f /tmp/sk-others.orig /tmp/sk-others.new /tmp/sk-others-rb.bin", timeout=10)
    ok("others first block written and verified: BootImageNum=0x00000000")


def upload_image(cli, host_ip, img, args):
    image_name = "sk-d743s-6mtd-pad.bin"
    with tempfile.TemporaryDirectory(prefix="skd743s-") as td:
        (pathlib.Path(td) / image_name).write_bytes(img["padded"])
        srv = ImageHTTPServer(td, args.http_port)
        port = srv.start()
        try:
            info(f"Host HTTP server on {host_ip}:{port}; fetching image on device ...")
            url = f"http://{host_ip}:{port}/{image_name}"
            cmd = (
                "rm -f /tmp/sk-slot-6mtd-pad.bin; "
                f"wget -q -O /tmp/sk-slot-6mtd-pad.bin {url}"
            )
            cli.run_ok(cmd, timeout=120)
            out = cli.run_ok("wc -c < /tmp/sk-slot-6mtd-pad.bin", timeout=15)
            size = int(re.search(r"\d+", out).group(0))
            if size != img["padded_size"]:
                raise FlashError(
                    f"uploaded image size {size} != expected {img['padded_size']}. "
                    "Check host reachability/firewall and URL; nothing was written."
                )
            out = cli.run_ok("sha256sum /tmp/sk-slot-6mtd-pad.bin", timeout=30)
            m = re.search(r"\b([0-9a-f]{64})\b", out)
            if not m or m.group(1) != img["padded_sha"]:
                raise FlashError(
                    f"uploaded image SHA-256 mismatch: {out[-200:]!r}; nothing was written."
                )
            ok(f"image uploaded and verified on device: {size} bytes, sha256={m.group(1)}")
        finally:
            srv.stop()


def confirm_plan(img, args):
    info(
        f"Image: {img['path']} raw={img['raw_size']} B sha256={img['raw_sha']}\n"
        f"       padded={img['padded_size']} B sha256={img['padded_sha']} ({img['blocks']} blocks)"
    )
    info("Planned writes: stock kernel0 (slot 0) first %d bytes, others first block byte 22, tail 6 partitions." % img["padded_size"])
    info("Never written: u-boot, parameter_tags, wlan, usercfg, middleware; also preserved stock slot 1 bytes at merged kernel +0x2000000 (stock layout name: kernel1; 6-MTD has no separate kernel1 partition).")
    if args.yes:
        return
    info("Starting flash automatically in 5 seconds (Ctrl+C aborts before any flash write) ...")
    for n in range(5, 0, -1):
        print(f"    {n} ...", flush=True)
        time.sleep(1)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="One-shot stock -> 6-MTD OpenWrt flasher for Skyworth SK-D743S",
        epilog="Credentials can be provided via env SK_ADMIN_PASSWORD, SK_TELNET_PASSWORD, SK_ROOT_PASSWORD or interactive prompt.",
    )
    ap.add_argument("--image", help="path to verified 6-MTD slot image (default: auto-find sk-d743s-6mtd.uImage in cwd/repo; SK_IMAGE also accepted)")
    ap.add_argument("--stock-ip", default="192.168.1.1", help="stock firmware Web/LAN IP (default 192.168.1.1)")
    ap.add_argument("--host-ip", help="host IP reachable by stock device (default: auto-detect stock-subnet IP; as root auto-adds/removes one)")
    ap.add_argument("--iface", help="host interface to use when auto-adding a temporary stock-subnet IP (default: default-route interface)")
    ap.add_argument("--http-port", type=int, default=0, help="host HTTP port (default: ephemeral)")
    ap.add_argument("--admin-user", default=os.environ.get("SK_ADMIN_USER", "CMCCAdmin"))
    ap.add_argument("--admin-password", default=os.environ.get("SK_ADMIN_PASSWORD"))
    ap.add_argument("--telnet-password", default=os.environ.get("SK_TELNET_PASSWORD"),
                    help="stock Telnet password (default: auto dynamic WLAN-key+admin-password, then static fallback)")
    ap.add_argument("--root-password", default=os.environ.get("SK_ROOT_PASSWORD"),
                    help="stock su root password (default: same as --admin-password)")
    ap.add_argument("--image-sha256", help="override expected raw image SHA-256")
    ap.add_argument("--allow-unknown-image", action="store_true",
                    help="allow an image that does not match the published SHA-256 (slot CRC still checked)")
    ap.add_argument("--dry-run", action="store_true", help="validate image and print plan; do not contact device")
    ap.add_argument("--yes", action="store_true", help="skip the 5-second pre-flash countdown")
    args = ap.parse_args(argv)

    net_cleanup = None
    cli = None
    try:
        info("SK-D743S one-shot flasher: stock firmware -> 6-MTD OpenWrt")
        info("Prerequisite: complete stock backup, stable power, stock Web admin credentials.")
        if not args.image:
            args.image = auto_find_image()
        info(f"Using image: {args.image}")
        img = load_and_validate_image(args.image, args.image_sha256, args.allow_unknown_image)
        if args.dry_run:
            info(f"slot check OK: version={img['meta']['version']} name={img['meta']['name']!r} "
                 f"total={img['meta']['total']:#x} uimage_crc={img['meta']['uimage_crc']:#010x} "
                 f"header_crc={img['meta']['header_crc']:#010x}")
            info(f"raw sha256={img['raw_sha']} padded sha256={img['padded_sha']} blocks={img['blocks']}")
            info("dry-run: no device contact, no flash writes")
            return 0
        if not args.admin_password:
            if not sys.stdin.isatty():
                raise FlashError("provide --admin-password or SK_ADMIN_PASSWORD")
            args.admin_password = getpass.getpass("Stock Web admin password (原厂 Web 管理员口令): ")
        if not args.root_password:
            args.root_password = args.admin_password
            info("root password not given: using the Web admin password for su")

        host_ip, net_cleanup = ensure_host_ip(args.stock_ip, args.host_ip, args.iface)
        base = f"http://{args.stock_ip}"
        if not tcp_open(args.stock_ip, 80, 2):
            raise FlashError(f"cannot connect to stock Web at {base}; check cable/IP")
        web, token = stock_web_login(base, args.admin_user, args.admin_password)
        keypasses = scrape_wlan_keypassphrases(web)
        temp_telnet_pw = secrets.token_hex(8)
        web_telnet_pw = args.telnet_password or temp_telnet_pw
        enable_telnet(web, token, web_telnet_pw)
        if not wait_tcp_open(args.stock_ip, 23, 10):
            raise FlashError("port 23 did not open after enabling LAN Telnet")
        ok("TCP 23 open")

        if args.telnet_password:
            ordered = [args.telnet_password]
            for kp in keypasses:
                c = kp + args.admin_password
                if c not in ordered:
                    ordered.append(c)
                    break
        else:
            ordered = []
            for kp in keypasses:
                c = kp + args.admin_password
                if c not in ordered:
                    ordered.append(c)
                    break
            if temp_telnet_pw not in ordered:
                ordered.append(temp_telnet_pw)
        cli = telnet_login(args.stock_ip, "root", ordered)
        escalate_root(cli, args.root_password)

        parts = preflight_stock(cli)
        confirm_plan(img, args)

        upload_image(cli, host_ip, img, args)
        write_slot0(cli, parts, img)
        prepare_and_erase_tail(cli, parts)
        patch_others(cli, parts)

        cli.run_ok("sync", timeout=15)
        info("Rebooting into 6-MTD OpenWrt (first BootImageNum switch will auto-saveenv) ...")
        cli.send_line("reboot")
        time.sleep(1.0)
        cli.close()
        cli = None
        ok(
            "Flash complete and reboot issued. Wait for OpenWrt to boot (WAN DHCP or LAN 192.168.1.1), "
            "then run the verification commands in FLASHING.md section 8."
        )
        return 0
    except FlashError as e:
        print(f"\nERROR: {e}\n", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"\nERROR: {type(e).__name__}: {e}\n", file=sys.stderr)
        return 1
    finally:
        if cli:
            cli.close()
        if net_cleanup:
            try:
                net_cleanup()
            except Exception as e:
                warn(f"temporary host IP cleanup failed: {e}")


if __name__ == "__main__":
    sys.exit(main())
