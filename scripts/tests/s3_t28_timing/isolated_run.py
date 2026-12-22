"""Run fixture_proof.py inside a loopback-only network namespace."""

from __future__ import annotations

import fcntl
import os
import socket
import struct
import subprocess
import sys

SIOCGIFFLAGS = 0x8913
SIOCSIFFLAGS = 0x8914
SIOCSIFADDR = 0x8916
SIOCSIFNETMASK = 0x891C
IFF_UP = 0x1
IFNAMSIZ = 16
PROOF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture_proof.py")


def ifreq_flags(name: bytes, flags: int) -> bytes:
    return struct.pack("16sH14x", name, flags)


def ifreq_addr(name: bytes, addr: str) -> bytes:
    packed = socket.inet_aton(addr)
    return struct.pack("16sH2s4s8x", name, socket.AF_INET, b"\x00\x00", packed)


def bring_loopback_up() -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        name = b"lo"
        current = fcntl.ioctl(sock, SIOCGIFFLAGS, ifreq_flags(name, 0))
        flags = struct.unpack("16sH14x", current)[1]
        fcntl.ioctl(sock, SIOCSIFFLAGS, ifreq_flags(name, flags | IFF_UP))
        fcntl.ioctl(sock, SIOCSIFADDR, ifreq_addr(name, "127.0.0.1"))
        fcntl.ioctl(
            sock,
            SIOCSIFNETMASK,
            struct.pack(
                "16sH2s4s8x",
                name,
                socket.AF_INET,
                b"\x00\x00",
                bytes((255, 0, 0, 0)),
            ),
        )
        return True
    except OSError:
        return False
    finally:
        sock.close()


def proc_dev_names() -> list[str]:
    names: list[str] = []
    with open("/proc/net/dev", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    for line in lines[2:]:
        if ":" not in line:
            continue
        names.append(line.split(":", 1)[0].strip())
    return names


def proc_route_ifaces(path: str, iface_index: int) -> list[str]:
    ifaces: list[str] = []
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    start = 1 if path.endswith("/route") else 0
    for line in lines[start:]:
        parts = line.split()
        if not parts:
            continue
        ifaces.append(parts[iface_index])
    return ifaces


def only_lo(names: list[str]) -> bool:
    return all(name == "lo" for name in names)


def prove_isolation() -> tuple[bool, int, int, int]:
    dev_names = proc_dev_names()
    route_ifaces = proc_route_ifaces("/proc/net/route", 0)
    ipv6_ifaces = proc_route_ifaces("/proc/net/ipv6_route", -1)
    dev_ok = bool(dev_names) and only_lo(dev_names) and "lo" in dev_names
    route_ok = only_lo(route_ifaces)
    ipv6_ok = only_lo(ipv6_ifaces)
    sys.stdout.write("dev_only_lo " + ("true" if dev_ok else "false") + "\n")
    sys.stdout.write("route_only_lo " + ("true" if route_ok else "false") + "\n")
    sys.stdout.write("ipv6_route_only_lo " + ("true" if ipv6_ok else "false") + "\n")
    sys.stdout.write("dev_count " + str(len(dev_names)) + "\n")
    sys.stdout.write("route_count " + str(len(route_ifaces)) + "\n")
    sys.stdout.write("ipv6_route_count " + str(len(ipv6_ifaces)) + "\n")
    sys.stdout.flush()
    return (
        dev_ok and route_ok and ipv6_ok,
        len(dev_names),
        len(route_ifaces),
        len(ipv6_ifaces),
    )


def main(argv: list[str]) -> int:
    brought_up = bring_loopback_up()
    sys.stdout.write("loopback_up " + ("true" if brought_up else "false") + "\n")
    sys.stdout.flush()
    isolated, _dev, _route, _ipv6 = prove_isolation()
    if not brought_up or not isolated:
        return 2
    if argv == ["--check-only"]:
        return 0
    completed = subprocess.run(
        [sys.executable, "-I", PROOF, *argv],
        check=False,
    )
    return int(completed.returncode)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
