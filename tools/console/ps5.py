#!/usr/bin/env python3
"""Talk to the console: send payloads, read klog, fetch and upload files.

Adapted from the EVO Player tools (evo-remote.sh send / klog.sh), which use
`nc`; this uses only the Python standard library so it runs on Windows as is.

  python tools/console/ps5.py send payload/sultan/ganado.elf   ELF loader, port 9021
  python tools/console/ps5.py klog [--grep vimod] [--secs 60]  klogsrv, port 3232
  python tools/console/ps5.py get /data/vimod/sultan.txt       FTP, port 2121
  python tools/console/ps5.py put <file> /data/some/dir/name   FTP upload, makes the folders
  python tools/console/ps5.py ports                            which services answer

Settings come from the environment or from vimod.env at the repo root (copy vimod.env.example):
PS5_HOST (required), PS5_ELF_PORT (9021), KLOG_PORT (3232), FTP_PORT (2121).
"""
import argparse
import ftplib
import io
import os
import socket
import sys
import time
from pathlib import Path


def load_env():
    """Read KEY=VALUE lines from <repo>/vimod.env into os.environ (the environment wins)."""
    f = Path(__file__).resolve().parents[2] / "vimod.env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


load_env()
HOST = os.environ.get("PS5_HOST", "")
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


def get(remote, out, site_self=False):
    ftp = connect()
    if site_self:  # ftpsrv decrypts SELFs on download unless told to send them as they are
        ftp.sendcmd("SITE SELF")
    folder, name = remote.rsplit("/", 1)
    ftp.cwd(folder or "/")  # ftpsrv: RETR of a full path fails for some folders
    buf = io.BytesIO()
    ftp.retrbinary(f"RETR {name}", buf.write)
    ftp.quit()
    if out:
        open(out, "wb").write(buf.getvalue())
        print(f"{remote} -> {out} ({buf.tell()} bytes)")
    else:
        sys.stdout.write(buf.getvalue().decode("utf-8", "replace"))


def connect():
    ftp = ftplib.FTP()
    try:
        ftp.connect(HOST, FTP_PORT, timeout=60)
    except OSError as e:
        sys.exit(f"cannot reach the console's FTP server on {HOST}:{FTP_PORT} ({e}).\n"
                 f"Load ftpsrv on the console (send it to the ELF loader, port {ELF_PORT}), then try again.")
    ftp.login()
    return ftp


def get_range(remote, offset, size, out, piece=32 << 20):
    """Download bytes [offset, offset+size) of a remote file, in pieces of `piece` bytes with a new
    connection each (one long RETR of a huge file can hang ftpsrv)."""
    folder, name = remote.rsplit("/", 1)
    done = os.path.getsize(out) if os.path.exists(out) else 0  # resume
    with open(out, "ab") as f:
        while done < size:
            want = min(piece, size - done)
            ftp = connect()
            ftp.cwd(folder)
            ftp.voidcmd("TYPE I")
            sock = ftp.transfercmd(f"RETR {name}", rest=offset + done)
            got = 0
            while got < want:
                chunk = sock.recv(min(1 << 20, want - got))
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
            sock.close()
            ftp.close()  # no reply wait: the transfer was cut short on purpose
            if got < want:
                sys.exit(f"short read at {done + got} of {size}")
            done += got
            print(f"  {done * 100 // size}% ({done:,} of {size:,} bytes)", flush=True)


def put(local, remote):
    """Upload a file over FTP, making the remote folders first (ftpsrv: errors on existing ones)."""
    ftp = connect()
    path = ""
    for part in remote.strip("/").split("/")[:-1]:
        path += "/" + part
        try:
            ftp.mkd(path)
        except ftplib.all_errors:
            pass
    size = os.path.getsize(local)
    sent = 0
    last = time.time()

    def progress(block):
        nonlocal sent, last
        sent += len(block)
        if time.time() - last > 5:
            print(f"  {sent * 100 // size}% of {size} bytes", flush=True)
            last = time.time()

    ftp.cwd(path or "/")
    with open(local, "rb") as f:
        ftp.storbinary(f"STOR {remote.rsplit('/', 1)[1]}", f, blocksize=1 << 20, callback=progress)
    ftp.quit()
    # a cut-short archive or index crashes the game while it loads: compare what the console lists
    there = remote_size(remote)
    if there is not None and there != size:
        sys.exit(f"{remote} is {there:,} bytes on the console, not {size:,}: upload it again before starting the game")
    print(f"{local} -> {HOST}:{remote} ({size} bytes)")


def remote_size(remote):
    """The size the console lists for a file; None where its listing does not name it."""
    folder, name = remote.rsplit("/", 1)
    time.sleep(3)  # right after an upload ftpsrv can still answer with the old file
    ftp, lines = connect(), []
    ftp.cwd(folder or "/")
    ftp.retrlines("LIST", lines.append)
    ftp.quit()
    for line in lines:
        parts = line.split(None, 8)
        if len(parts) == 9 and parts[8] == name and parts[4].isdigit():
            return int(parts[4])
    return None


def ports():
    for name, port in (("elfldr", ELF_PORT), ("klog", KLOG_PORT), ("ftp", FTP_PORT)):
        try:
            socket.create_connection((HOST, port), timeout=3).close()
            state = "open"
        except OSError:
            state = "closed"
        print(f"{name:7} {HOST}:{port} {state}")


def main():
    for stream in (sys.stdout, sys.stderr):  # klog holds characters a Windows console page lacks
        stream.reconfigure(errors="replace")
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
    g.add_argument("--self", action="store_true", help="SITE SELF: an executable as it is (signed SELF)")
    u = sub.add_parser("put")
    u.add_argument("local")
    u.add_argument("remote")
    sub.add_parser("ports")
    a = p.parse_args()
    if not HOST:
        sys.exit("PS5_HOST is not set: copy vimod.env.example to vimod.env and fill it in")
    if a.cmd == "send":
        send(a.elf, a.wait)
    elif a.cmd == "klog":
        klog(a.grep, a.secs)
    elif a.cmd == "get":
        get(a.remote, a.out, a.self)
    elif a.cmd == "put":
        put(a.local, a.remote)
    else:
        ports()


if __name__ == "__main__":
    main()
