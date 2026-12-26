# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for host peer helpers."""
from __future__ import annotations

import socket
import sys

import pytest

from fuego.helpers.host_peer import (
    HOST_IP_ENV,
    HostPeerError,
    discover_host_ip,
    peer_server,
    run_host_command,
    wait_for_tcp,
)


class _Result:
    def __init__(self, ok: bool, output: str = "") -> None:
        self.ok = ok
        self.stdout_text = output
        self.output = output


class _FakeRunner:
    def __init__(self, responses: dict[str, tuple[bool, str]]) -> None:
        self.responses = responses

    def run(self, command: str, **_kwargs):
        ok, output = self.responses.get(command, (False, ""))
        return _Result(ok, output)


def test_discover_host_ip_uses_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(HOST_IP_ENV, "10.0.0.1")
    assert discover_host_ip(_FakeRunner({})) == "10.0.0.1"


def test_discover_host_ip_uses_ssh_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(HOST_IP_ENV, raising=False)
    runner = _FakeRunner(
        {'printf %s "${SSH_CLIENT:-}"': (True, "10.0.0.2 40000 22")}
    )
    assert discover_host_ip(runner) == "10.0.0.2"


def test_discover_host_ip_rejects_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(HOST_IP_ENV, raising=False)
    with pytest.raises(HostPeerError, match=HOST_IP_ENV):
        discover_host_ip(_FakeRunner({}))


def test_wait_for_tcp_accepts_loopback_listener() -> None:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    try:
        wait_for_tcp("127.0.0.1", port, timeout=2.0)
    finally:
        listener.close()
    with pytest.raises(HostPeerError, match="did not become ready"):
        wait_for_tcp("127.0.0.1", port, timeout=0.2)


def test_peer_server_lifecycle() -> None:
    with peer_server(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        ip="127.0.0.1",
        wait_for_port=False,
        settle_time=0.05,
    ) as peer:
        assert peer.ip == "127.0.0.1"
        assert peer.process.poll() is None
    assert peer.process.poll() is not None


def test_run_host_command() -> None:
    completed = run_host_command([sys.executable, "-c", "print('ok')"])
    assert completed.stdout.strip() == "ok"
    with pytest.raises(HostPeerError, match="Host command failed"):
        run_host_command([sys.executable, "-c", "raise SystemExit(2)"])
