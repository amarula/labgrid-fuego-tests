# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.linaro logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_linaro import (
    PYTHON_MODULES,
    SPECS,
    check_linaro_results,
    collect_python_packages,
    linaro_command,
    parse_linaro_results,
)


def _linaro_json(metrics: list[dict[str, str]]) -> str:
    return json.dumps([{"metrics": metrics}])


def test_linaro_specs_and_command() -> None:
    assert SPECS["default"]["expected_cases"] == (
        "pwd",
        "lsb_release",
        "uname",
        "ip",
        "lscpu",
        "vmstat",
        "lsblk",
    )
    assert SPECS["smoke"]["params"] == ("TESTS=pwd",)
    command = linaro_command(
        "automated/bin/test-runner",
        "/tmp/out",
        "automated/linux/smoke/smoke.yaml",
        params=("TESTS=pwd",),
        skip_install=True,
    )
    assert command == [
        "python3",
        "automated/bin/test-runner",
        "-o",
        "/tmp/out",
        "-d",
        "automated/linux/smoke/smoke.yaml",
        "-r",
        "TESTS=pwd",
        "-s",
        "-e",
    ]


def test_linaro_results_parsing_and_check() -> None:
    payload = _linaro_json(
        [
            {"test_case_id": "pwd", "result": "pass"},
            {"test_case_id": "lsb_release", "result": "fail"},
        ]
    )
    results = parse_linaro_results(payload)
    assert dict(results.cases) == {"pwd": "PASS", "lsb_release": "FAIL"}
    with pytest.raises(AssertionError, match="lsb_release=FAIL"):
        check_linaro_results(payload, ("pwd", "lsb_release"))
    with pytest.raises(AssertionError, match=r"missing=\['uname'\]"):
        check_linaro_results(payload, ("pwd", "lsb_release", "uname"))

    passing = _linaro_json([{"test_case_id": "pwd", "result": "PASS"}])
    assert dict(check_linaro_results(passing, ("pwd",)).cases) == {"pwd": "PASS"}
    with pytest.raises(AssertionError, match="no metrics"):
        parse_linaro_results(json.dumps([{"metrics": []}]))
    with pytest.raises(AssertionError, match="Invalid Linaro result.json"):
        parse_linaro_results("not json")


def test_linaro_collect_python_packages(tmp_path: Path) -> None:
    for module in PYTHON_MODULES:
        pytest.importorskip(module)
    destination = collect_python_packages(tmp_path / "pylib")
    for module in PYTHON_MODULES:
        assert (destination / module / "__init__.py").is_file()
    assert not list(destination.rglob("*.so"))
    assert not list(destination.rglob("__pycache__"))

    with pytest.raises(RuntimeError, match="Required host Python module"):
        collect_python_packages(
            tmp_path / "missing",
            modules=("fuego_missing_module",),
        )
