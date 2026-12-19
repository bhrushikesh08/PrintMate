import ipaddress
import socket
from typing import Iterable, List, Optional, Tuple


def get_local_ipv4_addresses() -> List[str]:
    addresses: List[str] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        for info in infos:
            ip = info[4][0]
            if ip not in addresses:
                addresses.append(ip)
    except OSError:
        pass
    return addresses


def _is_private_lan_ipv4(ip_str: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip_str)
    except ValueError:
        return False
    if addr.is_loopback or addr.is_link_local or addr.is_multicast:
        return False
    return (
        addr in ipaddress.IPv4Network("10.0.0.0/8")
        or addr in ipaddress.IPv4Network("172.16.0.0/12")
        or addr in ipaddress.IPv4Network("192.168.0.0/16")
    )


def pick_lan_ip(candidates: Optional[Iterable[str]] = None) -> Tuple[str, bool]:
    addrs = list(candidates) if candidates is not None else get_local_ipv4_addresses()
    for ip in addrs:
        if _is_private_lan_ipv4(ip):
            return ip, True
    return "127.0.0.1", False
