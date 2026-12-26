# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.busybox test."""
from __future__ import annotations

import re
import shlex
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_busybox"
_STATUS_RE = re.compile(r"^ -> (.*): TEST-(PASS|FAIL|SKIP)$", re.MULTILINE)
_TEST_NAME_RE = re.compile(r'^test="([^"]+)"', re.MULTILINE)
_ANSI_ESCAPE_RE = re.compile(
    r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|[()][A-Z0-9]|[=>c78])"
)
_EXPECT_SKIPLIST = ("busybox_ash.sh", "busybox_passwd.sh")
_TR_SKIPLIST = (
    "busybox_chgrp1.sh",
    "busybox_chgrp2.sh",
    "busybox_chmod1.sh",
    "busybox_chmod2.sh",
    "busybox_chown1.sh",
    "busybox_chown2.sh",
)
_ROOT_SKIPLIST = (
    "busybox_chgrp1.sh",
    "busybox_chgrp2.sh",
    "busybox_chown1.sh",
    "busybox_chown2.sh",
    "busybox_chroot.sh",
    "busybox_passwd.sh",
    "busybox_swap.sh",
)


@dataclass(frozen=True)
class DeployedBusybox:
    """Deployed busybox test assets and runtime configuration."""

    remote_dir: str
    env: dict[str, str]
    expected_cases: tuple[str, ...]


def load_expected_cases(
    data_dir: Path = DATA_DIR,
) -> dict[str, str]:
    """Map each Fuego busybox test case name to its script filename."""
    cases: dict[str, str] = {}
    for path in sorted((data_dir / "tests").glob("*.sh")):
        match = _TEST_NAME_RE.search(path.read_text(encoding="utf-8"))
        if match is None:
            raise ValueError(f"No test name found in {path}")
        cases[match.group(1)] = path.name
    return cases


def parse_busybox_output(output: str) -> dict[str, str]:
    """Parse Fuego busybox statuses from command output."""
    statuses: dict[str, str] = {}
    cleaned = _ANSI_ESCAPE_RE.sub("", output.replace("\r", ""))
    for match in _STATUS_RE.finditer(cleaned):
        statuses[match.group(1).strip()] = match.group(2)
    return statuses


def check_busybox_output(
    output: str,
    *,
    expected_cases: Sequence[str] | None = None,
) -> dict[str, str]:
    """Validate busybox test statuses using the Fuego processing rules."""
    statuses = parse_busybox_output(output)
    if not statuses:
        raise AssertionError(
            f"busybox test produced no status lines:\n{output}"
        )
    if expected_cases is not None:
        missing = [
            name for name in expected_cases if name not in statuses
        ]
        unexpected = sorted(set(statuses) - set(expected_cases))
        if missing or unexpected:
            raise AssertionError(
                f"Unexpected busybox test cases: "
                f"missing={missing}, unexpected={unexpected}"
            )
    failing = {
        name: status
        for name, status in statuses.items()
        if status == "FAIL"
    }
    if failing:
        details = ", ".join(
            f"{name}={status}" for name, status in failing.items()
        )
        raise AssertionError(f"busybox test cases failed: {details}")
    return statuses


def _detect_skips(
    runner: RemoteRunner,
) -> tuple[list[str], bool]:
    skiplist: list[str] = []
    if not runner.run("command -v expect").ok:
        skiplist.extend(_EXPECT_SKIPLIST)
    if not runner.run("command -v tr").ok:
        skiplist.extend(_TR_SKIPLIST)
    if runner.run("id -u").stdout_text.strip() != "0":
        skiplist.extend(_ROOT_SKIPLIST)
    has_python = runner.run("command -v python3").ok
    if not has_python:
        skiplist.append("busybox_wget.sh")
    has_syslog = runner.run(
        "test -f /var/log/syslog || test -f /var/log/messages"
    ).ok
    if not has_syslog:
        skiplist.append("busybox_logger.sh")
    if not runner.run("command -v ldd").ok:
        skiplist.append("busybox_chroot.sh")
    if not runner.run("test -t 0").ok:
        skiplist.append("busybox_tty.sh")
    applets_result = runner.run("busybox --list")
    if applets_result.ok:
        applets = set(applets_result.stdout_text.split())
        for filename in load_expected_cases().values():
            if filename in skiplist:
                continue
            applet = (
                filename.removeprefix("busybox_")
                .removesuffix(".sh")
                .rstrip("0123456789")
            )
            if applet not in applets:
                skiplist.append(filename)
    return skiplist, has_python


def _target_ip(runner: RemoteRunner) -> str:
    result = runner.run(
        "ip -4 route get 1.1.1.1 2>/dev/null | awk "
        "'{for(i=1;i<=NF;i++) if($i==\"src\") {print $(i+1); exit}}'"
    )
    if result.ok and result.stdout_text.strip():
        return result.stdout_text.split()[0]
    return "127.0.0.1"


@pytest.fixture
def deployed_busybox(
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[DeployedBusybox]:
    if not fuego_runner.run("command -v busybox").ok:
        pytest.skip("busybox is not installed on the DUT")
    data_root = resolve_target_data_dir(fuego_runner)
    remote_dir = f"{data_root}/fuego.Functional.busybox.{uuid.uuid4().hex}"
    server_started = False
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "busybox_test.sh",
            f"{remote_dir}/busybox_test.sh",
        )
        fuego_deployer.put_directory(
            DATA_DIR / "tests",
            f"{remote_dir}/tests",
        )
        fuego_deployer.put_file(
            DATA_DIR / "string-data",
            f"{remote_dir}/string-data",
        )
        skiplist, has_python = _detect_skips(fuego_runner)
        if skiplist:
            entries = " ".join(shlex.quote(item) for item in skiplist)
            fuego_runner.run_check(
                f"printf '%s\\n' {entries} > skiplist.txt",
                cwd=remote_dir,
            )
        else:
            fuego_runner.run_check(": > skiplist.txt", cwd=remote_dir)
        fuego_runner.run_check(
            "chmod +x busybox_test.sh tests/*.sh",
            cwd=remote_dir,
        )
        port = 18080 + (uuid.uuid4().int % 1000)
        if has_python:
            fuego_deployer.put_file(
                DATA_DIR / "wget_readme.txt",
                f"{remote_dir}/www/fuego/userContent/readme.txt",
            )
            fuego_runner.run_check(
                f"python3 -m http.server {port} --bind 127.0.0.1 "
                "--directory www >/dev/null 2>&1 & "
                "echo $! > server.pid; sleep 1",
                cwd=remote_dir,
            )
            server_started = True
        cases = load_expected_cases()
        skipped_files = set(skiplist)
        expected = tuple(
            name
            for name, filename in sorted(cases.items())
            if filename not in skipped_files
        )
        env = {
            "test_tcpip_host": "127.0.0.1",
            "test_port_host": str(port),
            "test_ipaddr": _target_ip(fuego_runner),
        }
        yield DeployedBusybox(
            remote_dir=remote_dir,
            env=env,
            expected_cases=expected,
        )
    finally:
        try:
            if server_started:
                fuego_runner.run(
                    "if [ -f server.pid ]; then "
                    "kill $(cat server.pid) 2>/dev/null || true; fi",
                    cwd=remote_dir,
                )
        finally:
            fuego_deployer.cleanup(remote_dir)


def test_busybox(
    deployed_busybox: DeployedBusybox,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego busybox command test suite on the DUT."""
    result = fuego_runner.run(
        "sh busybox_test.sh",
        cwd=deployed_busybox.remote_dir,
        timeout=240.0,
        env=deployed_busybox.env,
    )
    statuses = check_busybox_output(
        result.output,
        expected_cases=deployed_busybox.expected_cases,
    )
    for name, status in statuses.items():
        record_property(f"busybox_{name}", status)
    record_property("busybox_passed", sum(
        1 for status in statuses.values() if status == "PASS"
    ))
    record_property("busybox_skipped", sum(
        1 for status in statuses.values() if status == "SKIP"
    ))
