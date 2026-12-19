from app_net import pick_lan_ip


def test_pick_lan_ip_selects_private_ipv4_and_falls_back_to_loopback() -> None:
    ip, ok = pick_lan_ip(["127.0.0.1", "169.254.10.5", "192.168.1.42", "10.0.0.5"])
    assert ok is True
    assert ip == "192.168.1.42"

    ip_172, ok_172 = pick_lan_ip(["172.20.10.3"])
    assert ok_172 is True
    assert ip_172 == "172.20.10.3"

    ip_none, ok_none = pick_lan_ip(["127.0.0.1", "169.254.1.1"])
    assert ok_none is False
    assert ip_none == "127.0.0.1"

    ip_empty, ok_empty = pick_lan_ip([])
    assert ok_empty is False
    assert ip_empty == "127.0.0.1"
