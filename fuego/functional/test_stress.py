# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.stress test."""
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
from fuego.helpers.parser import count_matches
from fuego.helpers.recipes import build_autotools
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

SPECS = {
    "default": {
        "SYNC": "2",
        "SQRT": "2",
        "HDD": "2",
        "HDD_BYTES": "100M",
        "VM": "2",
        "VM_BYTES": "128M",
        "TIMEOUT": "60",
    },
}
_SUCCESS = "successful run completed in"


@dataclass(frozen=True)
class StressBuild:
    """Host build artifacts for the stress test."""

    binary: Path
    source_dir: Path


def check_stress_output(output: str) -> int:
    """Verify the Fuego stress success marker occurs at least once."""
    matches = count_matches(output, _SUCCESS)
    if matches < 1:
        raise AssertionError(
            f"stress output missing {_SUCCESS!r} ({matches} matches)"
        )
    return matches


def build_stress(context: BuildContext, package: PackageSpec) -> StressBuild:
    """Build the stress binary with the SDK toolchain."""
    build = build_autotools(context, package)
    return StressBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def stress_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> StressBuild:
    package = fuego_manifest["stress"]
    context = fuego_build_factory("stress", toolchain=fuego_toolchain)
    return build_stress(context, package)


@pytest.fixture(scope="module")
def deployed_stress(
    stress_build: StressBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.stress.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/stress"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(stress_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_stress(
    spec_name: str,
    spec: dict[str, str],
    deployed_stress: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego stress worker spec on the DUT."""
    command = (
        "./stress -i {SYNC} -c {SQRT} --hdd {HDD} "
        "--hdd-bytes {HDD_BYTES} --vm {VM} --vm-bytes {VM_BYTES} "
        "-t {TIMEOUT}"
    ).format(**spec)
    result = fuego_runner.run(
        command,
        cwd=deployed_stress,
        timeout=120.0,
    )
    assert result.ok, f"stress failed for spec {spec_name}: {result.output}"
    matches = check_stress_output(result.output)
    record_property("stress_spec", spec_name)
    record_property("stress_success_matches", matches)
