# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.bsdiff test."""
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
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_bsdiff"
EXPECTED_CASES = ("test1", "test2", "test3")
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAIL)$"
_CC = "${CC:-${CROSS_COMPILE:?}gcc}"
_BUILD_COMMAND = (
    f'{_CC} ${{CFLAGS:-}} -O2 -o bsdiff bsdiff.c -lbz2 && '
    f'{_CC} ${{CFLAGS:-}} -O2 -o bspatch bspatch.c -lbz2'
)


@dataclass(frozen=True)
class BsdiffBuild:
    """Host build artifacts for the bsdiff test."""

    bsdiff: Path
    bspatch: Path
    source_dir: Path


def check_bsdiff_output(output: str):
    """Parse and validate the Fuego bsdiff test results."""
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
        raise AssertionError(f"bsdiff test cases failed: {details}")
    return results


def build_bsdiff(context: BuildContext, package: PackageSpec) -> BsdiffBuild:
    """Cross-compile bsdiff and bspatch and return the staged binaries."""
    build = build_custom(context, package, command=_BUILD_COMMAND)
    return BsdiffBuild(
        bsdiff=build.artifacts[0],
        bspatch=build.artifacts[1],
        source_dir=build.source_dir,
    )


@pytest.fixture(scope="module")
def bsdiff_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> BsdiffBuild:
    package = fuego_manifest["bsdiff"]
    context = fuego_build_factory("bsdiff", toolchain=fuego_toolchain)
    return build_bsdiff(context, package)


@pytest.fixture(scope="module")
def deployed_bsdiff(
    bsdiff_build: BsdiffBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.bsdiff.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            bsdiff_build.bsdiff,
            f"{remote_dir}/bsdiff",
        )
        fuego_deployer.put_file(
            bsdiff_build.bspatch,
            f"{remote_dir}/bspatch",
        )
        for name in ("13.bspatch.original", "13.bspatch.modified"):
            fuego_deployer.put_file(
                DATA_DIR / name,
                f"{remote_dir}/{name}",
            )
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_dir + '/bsdiff')} "
            f"{shlex.quote(remote_dir + '/bspatch')}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_bsdiff(
    deployed_bsdiff: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego bsdiff/bspatch round-trip test on the DUT."""
    script = (
        "if ./bsdiff 13.bspatch.original 13.bspatch.modified 13.diff; "
        "then echo 'TEST-1 OK'; else echo 'TEST-1 FAIL'; fi; "
        "if ./bspatch 13.bspatch.original 13.out 13.diff; "
        "then echo 'TEST-2 OK'; else echo 'TEST-2 FAIL'; fi; "
        "if diff 13.bspatch.modified 13.out; "
        "then echo 'TEST-3 OK'; else echo 'TEST-3 FAIL'; fi"
    )
    result = fuego_runner.run(
        script,
        cwd=deployed_bsdiff,
        timeout=60.0,
    )
    results = check_bsdiff_output(result.output)
    record_status_properties(record_property, results, prefix="bsdiff")
