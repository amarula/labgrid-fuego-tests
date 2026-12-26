# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.crashme test."""
from __future__ import annotations

import re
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_crashme"
SPECS = {
    "default": {
        "NBYTES": "1000",
        "INC": "1000",
        "SRAND": "2",
        "NTRYS": "100",
        "NSUB": "3000",
    },
}
_SUMMARY_RE = re.compile(r"^\s*0 \.\.\.\s+3000\s*$", re.MULTILINE)


@dataclass(frozen=True)
class CrashmeBuild:
    """Host build artifacts for the crashme test."""

    binary: Path
    source_dir: Path


def crashme_command(spec: dict[str, str]) -> str:
    """Compose the Fuego crashme command line."""
    return (
        f"./crashme {spec['NBYTES']}.{spec['INC']} "
        f"{spec['SRAND']} {spec['NTRYS']} {spec['NSUB']} 2"
    )


def check_crashme_output(output: str) -> str:
    """Validate the migrated Fuego crashme processing check."""
    if _SUMMARY_RE.search(output) is None:
        raise AssertionError(
            f"crashme summary '0 ... 3000' not found in output:\n{output}"
        )
    return "0 ... 3000"


def build_crashme(context: BuildContext, package: PackageSpec) -> CrashmeBuild:
    """Cross-compile crashme with the migrated portability patch."""
    build = build_make(context, package, patch_root=DATA_DIR)
    return CrashmeBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def crashme_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> CrashmeBuild:
    package = fuego_manifest["crashme"]
    context = fuego_build_factory("crashme", toolchain=fuego_toolchain)
    return build_crashme(context, package)


@pytest.fixture(scope="module")
def deployed_crashme(
    crashme_build: CrashmeBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.crashme.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/crashme"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(crashme_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_crashme(
    deployed_crashme: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego crashme robustness test on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        crashme_command(spec),
        cwd=deployed_crashme,
        timeout=180.0,
    )
    assert result.ok, f"crashme failed: {result.output}"
    summary = check_crashme_output(result.output)
    record_property("crashme_summary", summary)
