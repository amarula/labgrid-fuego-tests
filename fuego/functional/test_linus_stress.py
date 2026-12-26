# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.linus_stress test."""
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
from fuego.helpers.recipes import build_make
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_linus_stress"
SPECS = {
    "default": {
        "DIRTY": "4",
        "DIRTY_BG": "2",
    },
}


@dataclass(frozen=True)
class LinusStressBuild:
    """Host build artifacts for the linus_stress test."""

    binary: Path
    source_dir: Path


def check_linus_stress_output(output: str) -> None:
    """Fail if the kernel reported mmap chunk corruption."""
    if "corrupted" in output:
        raise AssertionError(f"linus_stress detected corrupted chunks:\n{output}")


def build_linus_stress(context: BuildContext, package: PackageSpec) -> LinusStressBuild:
    """Build the linus_stress binary."""
    build = build_make(context, package)
    return LinusStressBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def linus_stress_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> LinusStressBuild:
    package = fuego_manifest["linus_stress"]
    context = fuego_build_factory("linus_stress", toolchain=fuego_toolchain)
    return build_linus_stress(context, package)


@pytest.fixture(scope="module")
def deployed_linus_stress(
    linus_stress_build: LinusStressBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.linus_stress.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/linus_stress"
    remote_script = f"{remote_dir}/linus-stress-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(linus_stress_build.binary, remote_binary)
        fuego_deployer.put_file(
            DATA_DIR / "linus-stress-device.sh",
            remote_script,
        )
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_binary)} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_linus_stress(
    deployed_linus_stress: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego linus_stress mmap test on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        f"sh ./linus-stress-device.sh {spec['DIRTY']} {spec['DIRTY_BG']}",
        cwd=deployed_linus_stress,
        timeout=120.0,
    )
    assert result.ok, f"linus_stress failed: {result.output}"
    check_linus_stress_output(result.output)
    record_property("linus_stress_dirty", spec["DIRTY"])
    record_property("linus_stress_dirty_bg", spec["DIRTY_BG"])
