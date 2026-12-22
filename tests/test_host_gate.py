from app.routers.chat import is_local_host


def test_loopback_allowed():
    assert is_local_host("127.0.0.1:8089") is True
    assert is_local_host("[::1]:8089") is True


def test_private_lan_allowed():
    assert is_local_host("192.168.31.242:8089") is True
    assert is_local_host("10.0.1.5") is True
    assert is_local_host("172.16.4.20:8089") is True


def test_public_and_testclient_refused():
    assert is_local_host("d0fe.example.serveousercontent.com") is False
    assert is_local_host("8.8.8.8") is False
    assert is_local_host("testserver") is False
