import asyncio
import threading
import time

import pytest

from mibstudio.snmp import SnmpConfig, query


@pytest.mark.parametrize("version", ["1", "2c"])
def test_get_versions(agent, version):
    values = []
    message = asyncio.run(
        query(
            SnmpConfig("127.0.0.1", port=agent.port, version=version),
            ["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.3.0"],
            "get",
            values.append,
            threading.Event(),
        )
    )
    assert len(values) == 2
    assert values[0].value == "MIB Studio loopback agent" and values[0].ok
    assert values[1].value == "123456"
    assert "Terminé" in message


@pytest.mark.parametrize(
    "security,username",
    [("noAuthNoPriv", "test-none"), ("authNoPriv", "test-auth"), ("authPriv", "test-priv")],
)
def test_snmpv3_security_levels(agent, security, username):
    config = SnmpConfig(
        "127.0.0.1",
        port=agent.port,
        version="3",
        username=username,
        security=security,
        auth_password="authpass123",
        priv_password="privpass123",
    )
    values = []
    asyncio.run(query(config, ["1.3.6.1.2.1.1.1.0"], "get", values.append, threading.Event()))
    assert values[0].value == "MIB Studio loopback agent"


def test_walk_bounds_and_limit(agent):
    config = SnmpConfig("127.0.0.1", port=agent.port)
    values = []
    asyncio.run(query(config, ["1.3.6.1.4.1.99999.1.1"], "walk", values.append, threading.Event()))
    assert [v.value for v in values] == ["42", "-7"]
    assert all(v.oid.startswith("1.3.6.1.4.1.99999.1.1.") for v in values)
    values.clear()
    message = asyncio.run(
        query(config, ["1.3.6.1.4.1.99999"], "walk", values.append, threading.Event(), max_rows=1)
    )
    assert len(values) == 1 and "Limite" in message


def test_no_such_instance(agent):
    values = []
    asyncio.run(
        query(
            SnmpConfig("127.0.0.1", port=agent.port),
            ["1.3.6.1.4.1.99999.9.0"],
            "get",
            values.append,
            threading.Event(),
        )
    )
    assert not values[0].ok


def test_timeout_and_cancellation(agent):
    config = SnmpConfig("127.0.0.1", port=agent.port, community="wrong", timeout=0.1, retries=0)
    with pytest.raises(RuntimeError, match="SNMP"):
        asyncio.run(query(config, ["1.3.6.1.2.1.1.1.0"], "get", lambda v: None, threading.Event()))
    cancel = threading.Event()
    config.timeout = 20

    async def cancel_soon():
        loop = asyncio.get_running_loop()
        loop.call_later(0.1, cancel.set)
        return await query(config, ["1.3.6.1.2.1.1.1.0"], "get", lambda v: None, cancel)

    start = time.monotonic()
    assert "Annulé" in asyncio.run(cancel_soon())
    assert time.monotonic() - start < 3


def test_duration_cap(agent):
    config = SnmpConfig("127.0.0.1", port=agent.port, community="wrong", timeout=20)
    with pytest.raises(TimeoutError):
        asyncio.run(
            query(config, ["1.3.6.1.2.1.1.1.0"], "get", lambda v: None, threading.Event(), max_duration=0.1)
        )


def test_config_and_secret_repr():
    config = SnmpConfig(
        "host", community="COMMUNITY_SECRET", auth_password="AUTH_SECRET", priv_password="PRIV_SECRET"
    )
    assert "SECRET" not in repr(config)
    with pytest.raises(ValueError):
        SnmpConfig("http://host").validate()
    with pytest.raises(ValueError):
        SnmpConfig("host", version="3", username="test", security="authPriv").validate()


def test_counter64_requires_v2(agent):
    config = SnmpConfig("127.0.0.1", port=agent.port)
    values = []
    asyncio.run(query(config, ["1.3.6.1.4.1.99999.2.0"], "get", values.append, threading.Event()))
    assert values[0].value == "4294967297"
    config.version = "1"
    with pytest.raises(RuntimeError, match="noSuchName"):
        asyncio.run(query(config, ["1.3.6.1.4.1.99999.2.0"], "get", lambda v: None, threading.Event()))


def test_dns_localhost(agent):
    values = []
    asyncio.run(
        query(
            SnmpConfig("localhost", port=agent.port),
            ["1.3.6.1.2.1.1.1.0"],
            "get",
            values.append,
            threading.Event(),
        )
    )
    assert values[0].ok


def test_ipv6_loopback():
    import socket

    from mibstudio.selftest import LocalAgent

    if not socket.has_ipv6:
        pytest.skip("IPv6 not available")
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as probe:
            probe.bind(("::1", 0))
    except OSError:
        pytest.skip("IPv6 loopback is disabled")
    with LocalAgent(ipv6=True) as server:
        values = []
        asyncio.run(
            query(
                SnmpConfig("::1", port=server.port),
                ["1.3.6.1.2.1.1.1.0"],
                "get",
                values.append,
                threading.Event(),
            )
        )
        assert values[0].value == "MIB Studio loopback agent"
