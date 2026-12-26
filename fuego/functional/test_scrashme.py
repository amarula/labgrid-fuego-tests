# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.scrashme test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.architecture import target_arch
from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_custom
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_scrashme"
SPECS = {
    "default": {
        "NUM": "100",
        "MODE": "random",
    },
}
_MAKE_COMMAND = 'make CC="$CC" CFLAGS="$CFLAGS" LDFLAGS="$LDFLAGS" LD="$LD"'


@dataclass(frozen=True)
class ScrashmeBuild:
    """Host build artifacts for the scrashme test."""

    binary: Path
    source_dir: Path


def scrashme_command(spec: dict[str, str]) -> str:
    """Compose the Fuego scrashme command line."""
    return f"./scrashme --mode={spec['MODE']} -N{spec['NUM']}"


def check_scrashme_output(output: str, spec: dict[str, str]) -> None:
    """Verify scrashme started in the requested mode."""
    marker = f"scrashme mode: {spec['MODE']}"
    if marker not in output:
        raise AssertionError(
            f"scrashme mode marker {marker!r} not found in output:\n{output}"
        )


def build_scrashme(context: BuildContext, package: PackageSpec) -> ScrashmeBuild:
    """Cross-compile scrashme with the migrated aarch64 portability patch."""
    build = build_custom(
        context,
        package,
        command=_MAKE_COMMAND,
        patch_root=DATA_DIR,
    )
    return ScrashmeBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def scrashme_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> ScrashmeBuild:
    arch = target_arch(fuego_toolchain)
    if arch not in {"aarch64", "x86_64", "i686"}:
        pytest.skip(f"scrashme has no syscall table for architecture {arch!r}")
    package = fuego_manifest["scrashme"]
    context = fuego_build_factory("scrashme", toolchain=fuego_toolchain)
    return build_scrashme(context, package)


@pytest.fixture(scope="module")
def deployed_scrashme(
    scrashme_build: ScrashmeBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.scrashme.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/scrashme"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(scrashme_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_scrashme(
    deployed_scrashme: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego scrashme random syscall test on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        scrashme_command(spec),
        cwd=deployed_scrashme,
        timeout=120.0,
    )
    assert result.ok, f"scrashme failed: {result.output}"
    check_scrashme_output(result.output, spec)
    record_property("scrashme_mode", spec["MODE"])
    record_property("scrashme_num", spec["NUM"])
