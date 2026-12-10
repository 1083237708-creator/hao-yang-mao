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
fds = [s, sys.stdin.buffer]
while True:
    r, _, _ = select.select([s, sys.stdin.buffer], [], [])
    if s in r:
        try:
            data = s.recv(65536)
        except BlockingIOError:
            data = b""
        if not data:
            break
        os.write(1, data)
    if sys.stdin.buffer in r:
        data = os.read(0, 65536)
        if not data:
            try:
                s.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            break
        s.sendall(data)
