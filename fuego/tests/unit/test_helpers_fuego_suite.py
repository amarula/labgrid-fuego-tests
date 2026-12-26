# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for in-target Fuego command suite helpers."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.helpers.fuego_suite import (
    check_suite_output,
    deploy_command_suite,
    require_programs,
)


class _Result:
    def __init__(self, ok: bool) -> None:
        self.ok = ok


class _FakeRunner:
    def __init__(self, installed: set[str]) -> None:
        self.installed = installed

    def run(self, command: str, **_kwargs):
        program = command.split("command -v ", 1)[1].split()[0].strip("'\"")
        return _Result(program in self.installed)


class _FakeDeployer:
    def __init__(self, *, fail_on: str | None = None) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.fail_on = fail_on

    def mkdir(self, remote: str) -> None:
        self.calls.append(("mkdir", remote))

    def put_file(self, local, remote: str) -> None:
        self.calls.append(("put_file", Path(local).name, remote))

    def put_directory(self, local, remote: str) -> None:
        self.calls.append(("put_directory", Path(local).name, remote))
        if self.fail_on == Path(local).name:
            raise RuntimeError("injected deploy failure")

    def cleanup(self, remote: str) -> None:
        self.calls.append(("cleanup", remote))


def test_check_suite_output() -> None:
    output = " -> first: TEST-PASS\n -> second: TEST-PASS\n"
    results = check_suite_output(
        output,
        expected_cases=("first", "second"),
        test_name="demo",
    )
    assert results.passed == 2
    with pytest.raises(AssertionError, match="demo test cases failed: second=FAIL"):
        check_suite_output(
            " -> first: TEST-PASS\n -> second: TEST-FAIL\n",
            expected_cases=("first", "second"),
            test_name="demo",
        )
    with pytest.raises(AssertionError, match="missing=\\['second'\\]"):
        check_suite_output(
            " -> first: TEST-PASS\n",
            expected_cases=("first", "second"),
            test_name="demo",
        )


def test_require_programs() -> None:
    require_programs(_FakeRunner({"alpha", "beta"}), ("alpha", "beta"))
    with pytest.raises(pytest.skip.Exception, match="beta is not installed"):
        require_programs(_FakeRunner({"alpha"}), ("alpha", "beta"))


def test_deploy_command_suite() -> None:
    deployer = _FakeDeployer()
    deploy_command_suite(
        deployer,
        "/data/demo",
        "/tmp/demo",
        script_name="demo_test.sh",
        board_lib=True,
        directories=("tests", "data"),
        files=("fixture.rpm",),
    )
    assert deployer.calls == [
        ("mkdir", "/tmp/demo"),
        ("put_file", "demo_test.sh", "/tmp/demo/demo_test.sh"),
        (
            "put_file",
            "fuego_board_function_lib.sh",
            "/tmp/demo/fuego_board_function_lib.sh",
        ),
        ("put_directory", "tests", "/tmp/demo/tests"),
        ("put_directory", "data", "/tmp/demo/data"),
        ("put_file", "fixture.rpm", "/tmp/demo/fixture.rpm"),
    ]


def test_deploy_command_suite_cleans_up_on_failure() -> None:
    deployer = _FakeDeployer(fail_on="data")
    with pytest.raises(RuntimeError, match="injected deploy failure"):
        deploy_command_suite(
            deployer,
            "/data/demo",
            "/tmp/demo",
            script_name="demo_test.sh",
            board_lib=True,
            directories=("tests", "data"),
        )

    assert deployer.calls[-1] == ("cleanup", "/tmp/demo")
