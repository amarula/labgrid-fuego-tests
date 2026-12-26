# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.lwip test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_lwip"
LWIP_TEST_BINARIES = (
    "httpd_test",
    "tftpd_test",
    "mdns_test",
    "snmp_test",
    "sntp_test",
)
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 8))
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"


@dataclass(frozen=True)
class LwipBuild:
    """Host build artifacts for the lwIP functional test."""

    stage_dir: Path
    binaries: dict[str, Path]
    source_dir: Path


def check_lwip_output(output: str):
    """Parse and validate the Fuego lwIP functional test results."""
    results = parse_status_results(
        output,
        pattern=_STATUS_PATTERN,
        case_prefix="test",
        ok_token="OK",
    )
    validate_expected_cases(results, EXPECTED_CASES)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"lwIP test cases failed: {details}")
    return results


def lwip_unavailable_reason(runner: RemoteRunner) -> str | None:
    """Return why the lwIP tap-network tests cannot run on the DUT."""
    if not runner.run("test -e /dev/net/tun").ok:
        return "/dev/net/tun is not available on the DUT"
    if not runner.run("test -x /sbin/ifconfig").ok:
        return "/sbin/ifconfig is not available on the DUT"
    if not runner.run("command -v wget >/dev/null 2>&1").ok:
        return "wget is not installed on the DUT"
    if not runner.run("command -v tftp >/dev/null 2>&1").ok:
        return "tftp is not installed on the DUT"
    return None


def build_lwip(context: BuildContext, package: PackageSpec) -> LwipBuild:
    """Cross-compile lwIP and the functional test apps with CMake."""
    source_dir = context.prepare(package)
    toolchain = context.toolchain
    if toolchain is None:
        raise ValueError("lwIP build requires a toolchain environment")
    cc = toolchain.get("CC") or f"{toolchain.require('CROSS_COMPILE')}gcc"
    cc_parts = shlex.split(cc)
    compiler = cc_parts[0]
    cflags = " ".join(
        [*cc_parts[1:], *shlex.split(toolchain.get("CFLAGS") or "")]
    )
    ldflags = toolchain.get("LDFLAGS") or ""
    configure_args = (
        f"-DLWIP_DIR={source_dir}",
        f"-DCMAKE_C_COMPILER={compiler}",
        f"-DCMAKE_C_FLAGS={cflags}",
        f"-DCMAKE_EXE_LINKER_FLAGS={ldflags}",
        "-DCMAKE_DISABLE_FIND_PACKAGE_Doxygen=TRUE",
        "-DCMAKE_BUILD_TYPE=Release",
    )
    build_dir = context.workdir / "build"
    context.cmake(
        source_dir=DATA_DIR,
        build_dir=build_dir,
        configure_args=configure_args,
        toolchain_file="",
    )
    raw_artifacts = package.metadata.get("artifacts")
    names = (
        tuple(raw_artifacts)
        if isinstance(raw_artifacts, list) and raw_artifacts
        else LWIP_TEST_BINARIES
    )
    stage_dir = context.workdir / "stage"
    staged = context.stage_files(
        [str(name) for name in names],
        stage_dir,
        base_dir=build_dir,
    )
    return LwipBuild(
        stage_dir=stage_dir,
        binaries={path.name: path for path in staged},
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def lwip_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> LwipBuild:
    package = fuego_manifest["lwip"]
    context = fuego_build_factory("lwip", toolchain=fuego_toolchain)
    return build_lwip(context, package)


@pytest.fixture(scope="module")
def deployed_lwip(
    lwip_build: LwipBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.lwip.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in lwip_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        fuego_deployer.put_file(
            DATA_DIR / "run-tests.sh",
            f"{remote_dir}/run-tests.sh",
        )
        fuego_deployer.put_file(
            DATA_DIR / "tftp-Makefile",
            f"{remote_dir}/Makefile",
        )
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in lwip_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} "
            f"{shlex.quote(remote_dir + '/run-tests.sh')}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_lwip(
    deployed_lwip: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego lwIP functional tests on the DUT."""
    reason = lwip_unavailable_reason(fuego_runner)
    if reason is not None:
        pytest.skip(reason)
    result = fuego_runner.run(
        "sh run-tests.sh",
        cwd=deployed_lwip,
        timeout=120.0,
    )
    assert result.ok, f"lwIP run-tests.sh failed: {result.output}"
    results = check_lwip_output(result.output)
    record_status_properties(record_property, results, prefix="lwip")
