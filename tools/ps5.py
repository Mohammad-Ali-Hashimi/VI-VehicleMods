#!/usr/bin/env python3
"""Talk to the console: send payloads, read klog, fetch files.

Adapted from the EVO Player tools (evo-remote.sh send / klog.sh), which use
`nc`; this uses only the Python standard library so it runs on Windows as is.

  python tools/ps5.py send payload/sultan/ganado.elf   ELF loader, port 9021
  python tools/ps5.py klog [--grep vimod] [--secs 60]  klogsrv, port 3232
  python tools/ps5.py get /data/vimod/sultan.txt       FTP, port 2121
  python tools/ps5.py ports                            which services answer

Host: PS5_HOST (default 192.168.0.12). Ports: PS5_ELF_PORT, KLOG_PORT, FTP_PORT.
"""
import argparse
import ftplib
import io
import os
import socket
import sys
import time

HOST = os.environ.get("PS5_HOST", "192.168.0.12")
ELF_PORT = int(os.environ.get("PS5_ELF_PORT", "9021"))
KLOG_PORT = int(os.environ.get("KLOG_PORT", "3232"))
FTP_PORT = int(os.environ.get("FTP_PORT", "2121"))


def send(path, wait):
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF":
        sys.exit(f"{path}: not an ELF")
    with socket.create_connection((HOST, ELF_PORT), timeout=10) as s:
        s.sendall(data)
        s.shutdown(socket.SHUT_WR)
        print(f"sent {os.path.basename(path)} ({len(data)} bytes) -> {HOST}:{ELF_PORT}")
        # elfldr may stream the payload's stdout back; show it for a while
        s.settimeout(wait)
        try:
            while chunk := s.recv(4096):
                sys.stdout.buffer.write(chunk)
                sys.stdout.flush()
        except (socket.timeout, ConnectionResetError):
            pass


def klog(pattern, secs):
    end = time.time() + secs if secs else None
    while end is None or time.time() < end:
        try:
            with socket.create_connection((HOST, KLOG_PORT), timeout=5) as s:
                s.settimeout(1)
                buf = b""
                while end is None or time.time() < end:
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    *lines, buf = buf.split(b"\n")
                    for line in lines:
                        text = line.decode("utf-8", "replace")
                        if not pattern or pattern.lower() in text.lower():
                            print(time.strftime("%H:%M:%S"), text, flush=True)
            print("--- klogsrv closed the connection, reconnecting", flush=True)
        except OSError as e:
            print(f"--- cannot reach klog on {HOST}:{KLOG_PORT}: {e}", flush=True)
            time.sleep(2)


def get(remote, out):
    ftp = ftplib.FTP()
    ftp.connect(HOST, FTP_PORT, timeout=15)
    ftp.login()
    buf = io.BytesIO()
    ftp.retrbinary(f"RETR {remote}", buf.write)
    ftp.quit()
    if out:
        open(out, "wb").write(buf.getvalue())
        print(f"{remote} -> {out} ({buf.tell()} bytes)")
    else:
        sys.stdout.write(buf.getvalue().decode("utf-8", "replace"))


def ports():
    for name, port in (("elfldr", ELF_PORT), ("klog", KLOG_PORT), ("ftp", FTP_PORT)):
        try:
            socket.create_connection((HOST, port), timeout=3).close()
            state = "open"
        except OSError:
            state = "closed"
        print(f"{name:7} {HOST}:{port} {state}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("send")
    s.add_argument("elf")
    s.add_argument("--wait", type=float, default=5, help="seconds to show payload output")
    k = sub.add_parser("klog")
    k.add_argument("--grep", default="")
    k.add_argument("--secs", type=float, default=0, help="stop after N seconds (0 = forever)")
    g = sub.add_parser("get")
    g.add_argument("remote")
    g.add_argument("-o", "--out")
    sub.add_parser("ports")
    a = p.parse_args()
    if a.cmd == "send":
        send(a.elf, a.wait)
    elif a.cmd == "klog":
        klog(a.grep, a.secs)
    elif a.cmd == "get":
        get(a.remote, a.out)
    else:
        ports()


if __name__ == "__main__":
    main()
