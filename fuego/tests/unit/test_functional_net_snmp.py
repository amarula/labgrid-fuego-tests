# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.net-snmp logic."""
from __future__ import annotations

from typing import Any

import pytest

from fuego.functional.test_net_snmp import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_net_snmp_output,
    discover_target_ip,
)
from fuego.helpers.run import CommandResult


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def _result(stdout: str, returncode: int = 0) -> CommandResult:
    return CommandResult(
        command="test",
        stdout=stdout.splitlines(),
        stderr=[],
        returncode=returncode,
    )


class _FakeRunner:
    def __init__(self, responses: dict[str, CommandResult]) -> None:
        self.responses = responses

    def run(self, command: str, **_kwargs: Any) -> CommandResult:
        return self.responses[command]


def test_net_snmp_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert (DATA_DIR / "data" / "bind9" / "hosts").is_file()
    assert (DATA_DIR / "data" / "net-snmp" / "snmpd.conf").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_net_snmp_check_passes_and_detects_failure() -> None:
    results = check_net_snmp_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match=r"snmptrapd_coldstart\.sh=FAIL"):
        check_net_snmp_output(
            _passing_output().replace(
                " -> snmptrapd_coldstart.sh: TEST-PASS",
                " -> snmptrapd_coldstart.sh: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\['snmptrapd_warmstart'\]"):
        check_net_snmp_output(missing)


def test_net_snmp_discover_target_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FUEGO_NET_SNMP_IPADDR", raising=False)
    runner = _FakeRunner(
        {
            "ip -4 route get 1.1.1.1": _result(
                "1.1.1.1 via 10.42.0.1 dev end0 src 10.42.0.233"
            ),
        }
    )
    assert discover_target_ip(runner) == "10.42.0.233"
    fallback = _FakeRunner(
        {
            "ip -4 route get 1.1.1.1": _result("", returncode=1),
            "ip -4 -o addr show scope global": _result("", returncode=1),
        }
    )
    assert discover_target_ip(fallback) == "127.0.0.1"
    monkeypatch.setenv("FUEGO_NET_SNMP_IPADDR", "192.0.2.10")
    assert discover_target_ip(_FakeRunner({})) == "192.0.2.10"
