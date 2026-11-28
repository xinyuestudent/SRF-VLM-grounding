#!/usr/bin/env python
"""VM 侧 paramiko 隧道:本地 18020 → 云端 5090 的 8020(SpecDETR 推理服务)。

用法(VM): nohup python3 tunnel_fwd.py > tunnel.log 2>&1 &
依赖: pip3 install --user paramiko
"""
import select
import socket
import threading

import paramiko

HOST = "connect.weste.seetacloud.com"
PORT = 31561
USER = "root"
PASSWORD = "6StqX_H8T=g@4,XHP4xa6XE1J8ANkmnJ"
LISTEN = ("127.0.0.1", 18020)
REMOTE = ("127.0.0.1", 8020)

transport = paramiko.Transport((HOST, PORT))
transport.connect(username=USER, password=PASSWORD)
print("tunnel transport up", flush=True)
lock = threading.Lock()


def handle(client):
    try:
        chan = transport.open_channel("direct-tcpip", REMOTE, client.getpeername())
    except Exception:
        client.close()
        return
    if chan is None:
        client.close()
        return
    while True:
        r, _, _ = select.select([client, chan], [], [], 60)
        if client in r:
            d = client.recv(65536)
            if not d:
                break
            chan.sendall(d)
        if chan in r:
            d = chan.recv(65536)
            if not d:
                break
            client.sendall(d)
    client.close()
    chan.close()


def acceptor():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(LISTEN)
    s.listen(16)
    print("listening on", LISTEN, flush=True)
    while True:
        cli, _ = s.accept()
        threading.Thread(target=handle, args=(cli,), daemon=True).start()


acceptor()
