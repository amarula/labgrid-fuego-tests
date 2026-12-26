# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.aiostress test."""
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
from fuego.helpers.recipes import build_custom
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

SPECS = {
    "default": {
        "SIZE": "20M",
    },
}
RUNTIME_LIBRARIES = ("libaio.so.1",)
_BUILD_COMMAND = (
    "${CC:-${CROSS_COMPILE:?}gcc} ${CFLAGS:-} -Wall "
    "aiostress.c -o aiostress -lpthread -laio"
)


@dataclass(frozen=True)
class AiostressBuild:
    """Host build artifacts for the aiostress test."""

    binary: Path
    runtime_libraries: dict[str, Path]
    source_dir: Path


def _stage_runtime_libraries(
    context: BuildContext,
    names: tuple[str, ...] = RUNTIME_LIBRARIES,
) -> dict[str, Path]:
    toolchain = context.toolchain
    if toolchain is None:
        return {}
    sysroot = (
        toolchain.get("OECORE_TARGET_SYSROOT")
        or toolchain.get("SDKTARGETSYSROOT")
        or toolchain.get("STAGING_DIR")
    )
    if not sysroot:
        return {}
    sysroot_path = Path(sysroot)
    staged: dict[str, Path] = {}
    for name in names:
        for subdir in ("usr/lib", "lib"):
            relative = f"{subdir}/{name}"
            candidate = sysroot_path / relative
            if candidate.exists():
                paths = context.stage_files(
                    [relative],
                    context.workdir / "runtime",
                    base_dir=sysroot_path,
                )
                staged[name] = paths[0]
                break
    return staged


def aiostress_command(spec: dict[str, str]) -> str:
    """Compose the Fuego aiostress command line."""
    return f"./aiostress -s {spec['SIZE']} ./testfile"


def build_aiostress(context: BuildContext, package: PackageSpec) -> AiostressBuild:
    """Cross-compile aiostress and stage its libaio runtime library."""
    build = build_custom(context, package, command=_BUILD_COMMAND)
    runtime_libraries = _stage_runtime_libraries(context)
    return AiostressBuild(
        binary=build.artifacts[0],
        runtime_libraries=runtime_libraries,
        source_dir=build.source_dir,
    )


@pytest.fixture(scope="module")
def aiostress_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> AiostressBuild:
    package = fuego_manifest["aiostress"]
    context = fuego_build_factory("aiostress", toolchain=fuego_toolchain)
    return build_aiostress(context, package)


@pytest.fixture(scope="module")
def deployed_aiostress(
    aiostress_build: AiostressBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.aiostress.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/aiostress"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(aiostress_build.binary, remote_binary)
        for name, library in aiostress_build.runtime_libraries.items():
            fuego_deployer.put_file(library, f"{remote_dir}/{name}")
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_aiostress(
    deployed_aiostress: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego aiostress asynchronous I/O test on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        aiostress_command(spec),
        cwd=deployed_aiostress,
        timeout=120.0,
        env={"LD_LIBRARY_PATH": deployed_aiostress},
    )
    assert result.ok, f"aiostress failed: {result.output}"
    record_property("aiostress_size", spec["SIZE"])
