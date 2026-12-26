# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.libpcap test."""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_autotools
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_libpcap"
TEST_PROGRAMS = (
    "capturetest",
    "filtertest",
    "findalldevstest",
    "opentest",
    "reactivatetest",
    "selpolltest",
    "valgrindtest",
)
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 8))
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAILED)$"
_CONFIGURE_ARGS = (
    "--disable-shared",
    "--enable-static",
    "--disable-dbus",
    "--disable-usb",
    "--disable-bluetooth",
    "--disable-netmap",
    "--disable-rdma",
    "--without-libnl",
    "--disable-remote",
)


@dataclass(frozen=True)
class LibpcapBuild:
    """Host build artifacts for the libpcap test."""

    stage_dir: Path
    binaries: dict[str, Path]
    source_dir: Path


def check_libpcap_output(output: str):
    """Parse and validate the Fuego libpcap test results."""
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
        raise AssertionError(f"libpcap test cases failed: {details}")
    return results


def build_libpcap(context: BuildContext, package: PackageSpec) -> LibpcapBuild:
    """Cross-compile libpcap and the Fuego test programs."""
    artifacts = [f"testprogs/{name}" for name in TEST_PROGRAMS]
    build = build_autotools(
        context,
        package,
        configure_args=_CONFIGURE_ARGS,
        make_targets=("libpcap.a", "testprogs"),
        artifacts=artifacts,
    )
    return LibpcapBuild(
        stage_dir=build.artifacts[0].parent,
        binaries={path.name: path for path in build.artifacts},
        source_dir=build.source_dir,
    )


@pytest.fixture(scope="module")
def libpcap_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> LibpcapBuild:
    package = fuego_manifest["libpcap"]
    context = fuego_build_factory("libpcap", toolchain=fuego_toolchain)
    return build_libpcap(context, package)


@pytest.fixture(scope="module")
def deployed_libpcap(
    libpcap_build: LibpcapBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.libpcap.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(libpcap_build.stage_dir, remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "run-tests.sh",
            f"{remote_dir}/run-tests.sh",
        )
        fuego_runner.run_check(f"chmod +x {remote_dir}/*")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_libpcap(
    deployed_libpcap: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego libpcap test programs on the DUT."""
    result = fuego_runner.run(
        "sh run-tests.sh",
        cwd=deployed_libpcap,
        timeout=120.0,
    )
    results = check_libpcap_output(result.output)
    record_status_properties(record_property, results, prefix="libpcap")
