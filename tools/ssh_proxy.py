#!/usr/bin/env python3
"""SSH ProxyCommand: HTTP CONNECT tunnel through the egress proxy in $https_proxy."""
import os, sys, socket, urllib.parse, base64, select

host, port = sys.argv[1], int(sys.argv[2])
u = urllib.parse.urlparse(os.environ["https_proxy"])
s = socket.create_connection((u.hostname, u.port), timeout=30)
auth = ""
if u.username:
    cred = f"{urllib.parse.unquote(u.username)}:{urllib.parse.unquote(u.password or '')}"
    auth = "Proxy-Authorization: Basic " + base64.b64encode(cred.encode()).decode() + "\r\n"
s.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n{auth}\r\n".encode())
buf = b""
while b"\r\n\r\n" not in buf:
    chunk = s.recv(4096)
    if not chunk:
        sys.exit("proxy closed during CONNECT")
    buf += chunk
status = buf.split(b"\r\n", 1)[0].decode(errors="replace")
if " 200" not in status:
    sys.exit(f"CONNECT failed: {status}")
rest = buf.split(b"\r\n\r\n", 1)[1]
if rest:
    os.write(1, rest)
s.setblocking(False)
os.set_blocking(0, False)
os.set_blocking(1, False)
# Bidirectional forwarding with write buffers: the socket/stdout are
# non-blocking, so a bare sendall()/write() raises BlockingIOError
# (EAGAIN) when the proxy/pipe buffer fills during a large push
# (2026-12-18 intermittent sync failures). Buffer and wait for
# writability instead.
to_sock = bytearray()   # stdin -> socket
to_stdout = bytearray()  # socket -> stdout
stdin_open = True
sock_open = True
sock_wr_shutdown = False
while True:
    if not sock_open and not to_stdout:
        break
    if not stdin_open and not to_sock and not sock_open:
        break
    rlist, wlist = [], []
    if sock_open and len(to_stdout) < 1 << 20:
        rlist.append(s)
    if stdin_open and len(to_sock) < 1 << 20:
        rlist.append(0)
    if to_sock and sock_open:
        wlist.append(s)
    if to_stdout:
        wlist.append(1)
    if not rlist and not wlist:
        break
    r, w, _ = select.select(rlist, wlist, [], 60)
    if s in r:
        try:
            data = s.recv(65536)
        except BlockingIOError:
            data = None
        except OSError:
            data = b""
        if data == b"":
            sock_open = False
        elif data:
            to_stdout += data
    if 0 in r:
        try:
            data = os.read(0, 65536)
        except BlockingIOError:
            data = None
        except OSError:
            data = b""
        if data == b"":
            stdin_open = False
        elif data:
            to_sock += data
    if s in w and to_sock:
        try:
            n = s.send(to_sock)
            del to_sock[:n]
        except BlockingIOError:
            pass
        except OSError:
            sock_open = False
            to_sock.clear()
    if 1 in w and to_stdout:
        try:
            n = os.write(1, to_stdout)
            del to_stdout[:n]
        except BlockingIOError:
            pass
        except OSError:
            break
    if not stdin_open and not to_sock and sock_open and not sock_wr_shutdown:
        try:
            s.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        sock_wr_shutdown = True
