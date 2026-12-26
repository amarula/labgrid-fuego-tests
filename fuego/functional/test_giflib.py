# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.giflib test."""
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
from fuego.helpers.recipes import build_autotools
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_giflib"
GIFLIB_TOOLS = (
    "gif2epsn",
    "gif2ps",
    "gif2rgb",
    "gifasm",
    "gifbg",
    "gifclip",
    "gifclrmp",
    "gifcomb",
    "giffix",
    "giffiltr",
    "gifflip",
    "gifhisto",
    "gifinfo",
    "gifinter",
    "gifinto",
    "gifovly",
    "gifpos",
    "gifrotat",
    "gifrsize",
    "gifspnge",
    "giftext",
    "gifwedge",
    "icon2gif",
    "raw2gif",
    "rgb2gif",
    "text2gif",
)
PIC_FILES = (
    "cover.gif",
    "porsche.gif",
    "sample.ico",
    "solid2.gif",
    "x-trans.gif",
)
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 27))
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"
_CONFIGURE_ARGS = (
    "--disable-shared",
    "--enable-static",
    "--disable-x11",
    "--disable-gl",
    "--disable-rle",
)


@dataclass(frozen=True)
class GiflibBuild:
    """Host build artifacts for the giflib test."""

    binaries: dict[str, Path]
    source_dir: Path


def check_giflib_output(output: str):
    """Parse and validate the Fuego giflib test results."""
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
        raise AssertionError(f"giflib test cases failed: {details}")
    return results


def legacy_configure_host(toolchain: ToolchainEnvironment) -> str:
    """Return a host triple accepted by old autotools config.sub files."""
    machine = toolchain.dump_machine()
    cpu = machine.split("-", 1)[0]
    return f"{cpu}-unknown-linux-gnu"


def build_giflib(context: BuildContext, package: PackageSpec) -> GiflibBuild:
    """Cross-compile giflib and its legacy utility programs."""
    toolchain = context.toolchain
    if toolchain is None:
        raise ValueError("giflib build requires a toolchain environment")
    build = build_autotools(
        context,
        package,
        configure_args=_CONFIGURE_ARGS,
        host=legacy_configure_host(toolchain),
    )
    return GiflibBuild(
        binaries={path.name: path for path in build.artifacts},
        source_dir=build.source_dir,
    )


@pytest.fixture(scope="module")
def giflib_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> GiflibBuild:
    package = fuego_manifest["giflib"]
    context = fuego_build_factory("giflib", toolchain=fuego_toolchain)
    return build_giflib(context, package)


@pytest.fixture(scope="module")
def deployed_giflib(
    giflib_build: GiflibBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.giflib.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in giflib_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        for name in PIC_FILES:
            fuego_deployer.put_file(DATA_DIR / name, f"{remote_dir}/{name}")
        fuego_deployer.put_file(
            DATA_DIR / "run-tests.sh",
            f"{remote_dir}/run-tests.sh",
        )
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in giflib_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} "
            f"{shlex.quote(remote_dir + '/run-tests.sh')}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_giflib(
    deployed_giflib: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego giflib utility cases on the DUT."""
    result = fuego_runner.run(
        "sh run-tests.sh",
        cwd=deployed_giflib,
        timeout=120.0,
    )
    results = check_giflib_output(result.output)
    record_status_properties(record_property, results, prefix="giflib")
