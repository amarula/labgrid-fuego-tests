# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.hello_world test."""
from __future__ import annotations

import re
import shlex
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_make
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

SPECS = {
    "default": {"args": "", "expected": "SUCCESS"},
    "hello-fail": {"args": "-f", "expected": "FAIL"},
    "hello-random": {"args": "-r", "expected": None},
}

_RESULT_RE = re.compile(r"^Test result: (SUCCESS|FAIL)$", re.MULTILINE)


def parse_hello_result(output: str) -> str:
    """Extract the SUCCESS/FAIL result printed by the Fuego hello program."""
    match = _RESULT_RE.search(output)
    if match is None:
        raise ValueError(f"hello result not found in output:\n{output}")
    return match.group(1)


def check_hello_result(output: str, expected: str | None = None) -> str:
    """Validate the hello program result against the spec expectation."""
    result = parse_hello_result(output)
    if expected is not None and result != expected:
        raise AssertionError(f"expected hello result {expected}, got {result}")
    return result


@pytest.fixture(scope="module")
def hello_binary(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Path:
    package = fuego_manifest["hello_world"]
    context = fuego_build_factory("hello_world", toolchain=fuego_toolchain)
    build = build_make(context, package)
    return build.artifacts[0]


@pytest.fixture(scope="module")
def deployed_hello(
    hello_binary: Path,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.hello_world.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/hello"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(hello_binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_hello_world(
    spec_name: str,
    spec: dict[str, Any],
    deployed_hello: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego hello_world spec on the DUT."""
    command = f"./hello {spec['args']}".strip()
    result = fuego_runner.run(
        command,
        cwd=deployed_hello,
        timeout=30.0,
    )
    assert result.ok, f"hello failed for spec {spec_name}: {result.output}"
    actual = check_hello_result(result.output, spec["expected"])
    record_property("hello_spec", spec_name)
    record_property("hello_result", actual)
