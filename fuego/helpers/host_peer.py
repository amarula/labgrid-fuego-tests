# SPDX-License-Identifier: Apache-2.0
"""Host-side peer helpers for network benchmark tests."""
from __future__ import annotations

import os
import re
import signal
import socket
import subprocess
import tempfile
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HOST_IP_ENV = "FUEGO_HOST_IP"


class HostPeerError(RuntimeError):
    """Raised when the host-side peer cannot start or be reached."""


@dataclass(frozen=True)
class HostPeer:
    """A running host-side peer process."""

    ip: str
    process: subprocess.Popen[bytes]
    log_path: Path

    def read_output(self) -> str:
        """Return the captured peer output so far."""
        if not self.log_path.exists():
            return ""
        return self.log_path.read_text(encoding="utf-8", errors="replace")


def _target_ip(runner: Any) -> str | None:
    result = runner.run("ip -4 route get 1.1.1.1")
    if result.ok:
        match = re.search(r"\bsrc\s+(\S+)", result.stdout_text)
        if match:
            return match.group(1)
    result = runner.run("hostname -I")
    if result.ok:
        for token in result.stdout_text.split():
            if "." in token:
                return token
    return None


def discover_host_ip(runner: Any, *, env_var: str = HOST_IP_ENV) -> str:
    """Resolve the host IP address visible to the DUT."""
    configured = os.environ.get(env_var)
    if configured:
        return configured

    result = runner.run('printf %s "${SSH_CLIENT:-}"')
    if result.ok:
        fields = result.stdout_text.split()
        if fields:
            return fields[0]

    target_ip = _target_ip(runner)
    if target_ip:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((target_ip, 9))
                host_ip = sock.getsockname()[0]
            if host_ip and not host_ip.startswith("127."):
                return host_ip
        except OSError:
            pass

    raise HostPeerError(
        f"Unable to determine host peer IP; set {env_var} to the host address"
    )


def wait_for_tcp(host: str, port: int, *, timeout: float = 10.0) -> None:
    """Wait until a TCP listener accepts connections on ``host:port``."""
    deadline = time.monotonic() + timeout
    last_error: OSError | None = None
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return
        except OSError as exc:
            last_error = exc
            time.sleep(0.1)
    raise HostPeerError(
        f"TCP peer did not become ready on {host}:{port}: {last_error}"
    )


def run_host_command(
    command: Sequence[str],
    *,
    cwd: str | Path | None = None,
    timeout: float = 300.0,
) -> subprocess.CompletedProcess[str]:
    """Run a build or helper command in the test-host environment."""
    try:
        completed = subprocess.run(
            [str(part) for part in command],
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HostPeerError(f"Host command failed to run: {command}: {exc}") from exc
    if completed.returncode != 0:
        raise HostPeerError(
            f"Host command failed with exit code {completed.returncode}: "
            f"{command}\nstdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )
    return completed


@contextmanager
def peer_server(
    command: Sequence[str],
    *,
    ip: str,
    port: int | None = None,
    wait_for_port: bool = True,
    startup_timeout: float = 10.0,
    settle_time: float = 0.5,
    cwd: str | Path | None = None,
) -> Iterator[HostPeer]:
    """Start a local peer server process and stop it on context exit."""
    fd, log_name = tempfile.mkstemp(prefix="fuego-peer-", suffix=".log")
    os.close(fd)
    log_path = Path(log_name)
    try:
        with log_path.open("wb") as log_handle:
            try:
                process = subprocess.Popen(
                    [str(part) for part in command],
                    cwd=str(cwd) if cwd is not None else None,
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            except OSError as exc:
                raise HostPeerError(
                    f"Failed to start host peer {command}: {exc}"
                ) from exc

            peer = HostPeer(ip=ip, process=process, log_path=log_path)
            try:
                if port is not None and wait_for_port:
                    connect_host = "127.0.0.1" if ip in ("", "0.0.0.0") else ip
                    try:
                        wait_for_tcp(
                            connect_host,
                            port,
                            timeout=startup_timeout,
                        )
                    except HostPeerError:
                        if process.poll() is not None:
                            raise HostPeerError(
                                "Host peer exited early with "
                                f"{process.returncode}: {peer.read_output()}"
                            ) from None
                        raise
                else:
                    time.sleep(settle_time)
                if process.poll() is not None:
                    raise HostPeerError(
                        "Host peer exited early with "
                        f"{process.returncode}: {peer.read_output()}"
                    )
                yield peer
            finally:
                if process.poll() is None:
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        process.wait(timeout=5.0)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        process.wait(timeout=5.0)
    finally:
        log_path.unlink(missing_ok=True)
