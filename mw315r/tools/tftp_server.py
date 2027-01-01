#!/usr/bin/env python3
"""Small TFTP server for the MW315R one-click flasher.

Usage: tftp_server.py <root-dir> [ready-file] [bind-address]
Handles RRQ (server -> device) and WRQ (device -> server), octet mode,
512-byte blocks, parallel transfers in threads.  Files written by WRQ are
renamed into place only after the final block, so their presence means the
transfer completed.
"""
import os
import socket
import struct
import sys
import threading
import time

ROOT = os.path.abspath(sys.argv[1])
READY = sys.argv[2] if len(sys.argv) > 2 else None
BIND = sys.argv[3] if len(sys.argv) > 3 else "0.0.0.0"


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


def safe_path(name):
    base = os.path.basename(name.replace("\\", "/"))
    if not base or base in (".", ".."):
        return None
    return os.path.join(ROOT, base)


def rrq(client, name, opts):
    path = safe_path(name)
    log("RRQ", repr(name), "opts", opts, "from", client)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((BIND, 0))
    s.settimeout(2.0)
    try:
        if path is None or not os.path.isfile(path):
            s.sendto(struct.pack("!HH", 5, 1) + b"File not found\0", client)
            log("  not found", repr(name))
            return
        data = open(path, "rb").read()
        log("  sending", len(data))
        blk = 1
        off = 0
        while True:
            chunk = data[off:off + 512]
            pkt = struct.pack("!HH", 3, blk & 0xFFFF) + chunk
            acked = False
            for attempt in range(15):
                s.sendto(pkt, client)
                deadline = time.time() + 2.0
                while time.time() < deadline:
                    try:
                        ack, addr = s.recvfrom(516)
                    except socket.timeout:
                        break
                    if (addr == client and len(ack) >= 4 and
                            struct.unpack("!HH", ack[:4]) ==
                            (4, blk & 0xFFFF)):
                        acked = True
                        break
                if acked:
                    break
            if not acked:
                log("  timeout at block", blk, repr(name))
                return
            off += 512
            blk += 1
            if len(chunk) < 512:
                log("  complete", repr(name))
                return
    finally:
        s.close()


def wrq(client, name, opts):
    path = safe_path(name)
    log("WRQ", repr(name), "opts", opts, "from", client)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((BIND, 0))
    s.settimeout(10.0)
    try:
        if path is None:
            s.sendto(struct.pack("!HH", 5, 2) + b"Access violation\0", client)
            return
        tmp = path + ".part"
        f = open(tmp, "wb")
        data = bytearray()
        expected = 1
        s.sendto(struct.pack("!HH", 4, 0), client)
        while True:
            try:
                pkt, addr = s.recvfrom(1024 + 4)
            except socket.timeout:
                log("  timeout WRQ", repr(name), len(data))
                f.close()
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                return
            if addr != client or len(pkt) < 4:
                continue
            op, blk = struct.unpack("!HH", pkt[:4])
            if op == 3:
                if blk == (expected & 0xFFFF):
                    chunk = pkt[4:]
                    data += chunk
                    expected = (expected + 1) & 0xFFFF
                    if len(chunk) < 512:
                        f.write(data)
                        f.close()
                        os.chmod(tmp, 0o644)
                        os.replace(tmp, path)
                        s.sendto(struct.pack("!HH", 4, blk), client)
                        log("  got", len(data), "bytes ->", os.path.basename(path))
                        return
                    s.sendto(struct.pack("!HH", 4, blk), client)
                elif blk == ((expected - 1) & 0xFFFF):
                    s.sendto(struct.pack("!HH", 4, blk), client)
    finally:
        s.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind((BIND, 69))
    log("TFTP listening on", BIND, "port 69, folder", ROOT)
    if READY:
        tmp = READY + ".tmp"
        with open(tmp, "w") as f:
            f.write(str(os.getpid()))
        os.replace(tmp, READY)
    while True:
        try:
            pkt, client = srv.recvfrom(2048)
        except KeyboardInterrupt:
            return
        if len(pkt) < 4:
            continue
        op = struct.unpack("!H", pkt[:2])[0]
        parts = pkt[2:].split(b"\0")
        if len(parts) < 2:
            continue
        name = parts[0].decode("latin1")
        # parts[1] is the transfer mode (octet)
        opts = {}
        i = 2
        while i + 1 < len(parts) - 1:
            if parts[i]:
                opts[parts[i].decode("latin1")] = parts[i + 1].decode(
                    "latin1")
            i += 2
        if op == 1:
            threading.Thread(target=rrq, args=(client, name, opts),
                             daemon=True).start()
        elif op == 2:
            threading.Thread(target=wrq, args=(client, name, opts),
                             daemon=True).start()
        else:
            log("ignored opcode", op, "from", client)


if __name__ == "__main__":
    main()
