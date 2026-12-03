"""Exercise the desktop's station/query entry point through real loopback sockets."""
import socket
import struct
from concurrent.futures import ThreadPoolExecutor
import json

from uff_host.api import Station, query
from uff_host.protocol import CAPS, INFO, STATUS, decode, frame


def test_station_tcp_device_observations(tmp_path):
    # A read-only wire peer, independent of the host observation decoder.
    replies = {
        INFO: struct.pack("<IIII", 1, 2, 3, 4) + b"1.0.0-rc.2",
        CAPS: struct.pack("<BBHIQ", 2, 7, 1024, 3, 65536),
        STATUS: struct.pack("<BBBBIIQQQQQ", 1, 0, 255, 1, 0, 7, 42, 8192, 5200, 4096, 0)
                + bytes.fromhex("ab"*32) + bytes(32),
    }
    def peer(listener):
        sock, _ = listener.accept()
        with sock, sock.makefile("rb") as inp:
            sock.settimeout(8)
            for expected, body in replies.items():
                cmd, request, args = decode(inp.read(16))
                assert cmd == expected and args == b""
                response = frame(cmd | 0x80, request, bytes(4) + body)
                sock.sendall(response[:7])
                sock.sendall(response[7:])

    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.settimeout(8)
        server.listen()
        config = tmp_path/"station.json"
        config.write_text(json.dumps({"instance":"tcp-bench","policy":"policy.json","endpoints":{
            "board":{"kind":"tcp","address":"127.0.0.1","options":{"port":server.getsockname()[1]}}}}))
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(peer, server)
            with Station(config).session("board") as client:
                actual = query(client)
            task.result(timeout=8)
    assert actual["identity"]["component_id"] == 3
    assert actual["capabilities"]["strategy"] == "SWAP"
    assert actual["status"]["phase"] == "DOWNLOADING"
    assert (actual["status"]["received"], actual["status"]["committed"]) == (5200,4096)
