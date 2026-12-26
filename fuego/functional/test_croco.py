# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.croco test."""
from __future__ import annotations

import json
import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_croco"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = tuple(f"test{index}" for index in range(1, 11))


@dataclass(frozen=True)
class CrocoBuild:
    """Host build artifacts and test inputs for the croco test."""

    binaries: dict[str, Path]
    css_files: tuple[Path, ...]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_croco(context: BuildContext, package: PackageSpec) -> CrocoBuild:
    """Build libcroco, its test binaries, csslint, and locate CSS inputs."""
    build = build_autotools(
        context,
        package,
        configure_args=("--enable-Bsymbolic=auto", "--disable-static"),
    )
    artifacts = {path.name: path for path in build.artifacts}
    css_dir = build.source_dir / "tests" / "test-inputs"
    css_files = tuple(sorted(css_dir.glob("test*.css")))
    if not css_files:
        raise BuildError(f"libcroco CSS test inputs not found in {css_dir}")
    return CrocoBuild(
        binaries=artifacts,
        css_files=css_files,
        source_dir=build.source_dir,
    )


@pytest.fixture(scope="module")
def croco_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> CrocoBuild:
    package = fuego_manifest["croco"]
    context = fuego_build_factory("croco", toolchain=fuego_toolchain)
    return build_croco(context, package)


@pytest.fixture(scope="module")
def deployed_croco(
    croco_build: CrocoBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.croco.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/croco-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in croco_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        for css_file in croco_build.css_files:
            fuego_deployer.put_file(css_file, f"{remote_dir}/{css_file.name}")
        fuego_deployer.put_file(DATA_DIR / "croco-device.sh", remote_script)
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in croco_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_croco(
    deployed_croco: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego libcroco parser and csslint test cases on the DUT."""
    result = fuego_runner.run(
        "sh ./croco-device.sh",
        cwd=deployed_croco,
        timeout=60.0,
    )
    assert result.ok, f"croco-device.sh failed: {result.output}"
    status, _criteria = check_status_results(
        result.output,
        load_criteria(),
        expected_cases=TEST_NAMES,
    )
    record_status_properties(record_property, status, prefix="croco")
