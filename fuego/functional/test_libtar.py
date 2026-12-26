# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.libtar test."""
from __future__ import annotations

import json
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
from fuego.helpers.recipes import build_autotools
from fuego.helpers.results import (
    check_status_results,
    record_status_properties,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_libtar"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = ("test1", "test2", "test3")


@dataclass(frozen=True)
class LibtarBuild:
    """Host build artifacts for the libtar test."""

    binaries: dict[str, Path]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_libtar(context: BuildContext, package: PackageSpec) -> LibtarBuild:
    """Build libtar and its shared library."""
    cflags = context.toolchain.get("CFLAGS", "") if context.toolchain else ""
    build = build_autotools(
        context,
        package,
        pre_commands=("autoreconf --force --install",),
        configure_args=(
            f"CFLAGS={cflags} -std=gnu89",
            "--disable-static",
        ),
    )
    binaries = {path.name: path for path in build.artifacts}
    return LibtarBuild(binaries=binaries, source_dir=build.source_dir)


@pytest.fixture(scope="module")
def libtar_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> LibtarBuild:
    package = fuego_manifest["libtar"]
    context = fuego_build_factory("libtar", toolchain=fuego_toolchain)
    return build_libtar(context, package)


@pytest.fixture(scope="module")
def deployed_libtar(
    libtar_build: LibtarBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.libtar.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/libtar-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in libtar_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        fuego_deployer.put_file(DATA_DIR / "libtar-device.sh", remote_script)
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in libtar_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_libtar(
    deployed_libtar: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego libtar archive create/list/extract cases on the DUT."""
    result = fuego_runner.run(
        "sh ./libtar-device.sh",
        cwd=deployed_libtar,
        timeout=60.0,
    )
    assert result.ok, f"libtar-device.sh failed: {result.output}"
    status, _criteria = check_status_results(
        result.output,
        load_criteria(),
        expected_cases=TEST_NAMES,
    )
    record_status_properties(record_property, status, prefix="libtar")
