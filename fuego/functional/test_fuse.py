# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.fuse test."""
from __future__ import annotations

import re
import shlex
import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import (
    StatusResults,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_fuse"
SCRIPT_NAME = "fuse_test.sh"
EXPECTED_CASES = (
    "01_write_to_hello_filesystem",
    "02_read_from_hello_file",
    "03_unmount_hello_filesystem",
    "04_mount_fioc_filesystem",
    "05_unmount_fioc_filesystem",
    "06_mount_fsel_filesystem",
    "07_unmount_fioc_filesystem",
)
REQUIRED_PROGRAMS = ("bzip2", "tar", "mount", "umount")
_TAP_RE = re.compile(r"^(ok|not ok) (\d+) - (.*)$", re.MULTILINE)


@dataclass(frozen=True)
class FuseBuild:
    """Host build artifacts for the Fuse test."""

    archive: Path
    library: Path
    source_dir: Path


def parse_fuse_output(output: str) -> StatusResults:
    """Parse libfuse TAP output into Fuego-style status cases."""
    cases: dict[str, str] = {}
    for match in _TAP_RE.finditer(output):
        test_id = int(match.group(2))
        description = (
            match.group(3).strip().replace(".", "_").replace(" ", "_")
        )
        name = f"{test_id:02d}_{description}"
        cases[name] = "PASS" if match.group(1) == "ok" else "FAIL"
    return StatusResults(cases=cases)


def check_fuse_output(output: str) -> StatusResults:
    """Validate the seven Fuego Fuse TAP results."""
    results = parse_fuse_output(output)
    validate_expected_cases(results, EXPECTED_CASES)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"fuse test cases failed: {details}")
    return results


def build_fuse(context: BuildContext, package: PackageSpec) -> FuseBuild:
    """Cross-compile libfuse and its example filesystems."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    context.configure(["--disable-static"], cwd=source_dir)
    context.make([], cwd=source_dir)
    examples = source_dir / "example" / ".libs"
    fusermount = source_dir / "util" / "fusermount"
    if not fusermount.is_file() or not examples.is_dir():
        raise BuildError("libfuse build did not produce fusermount/examples")
    shutil.copy2(fusermount, examples / "fusermount")
    context.run(
        ["tar", "cjf", "fuse_test_libs.tar.bz2", "example/.libs"],
        cwd=source_dir,
    )
    stage_dir = context.workdir / "stage"
    archive = context.stage_files(
        ["fuse_test_libs.tar.bz2"],
        stage_dir,
        base_dir=source_dir,
    )[0]
    libraries = sorted(
        (source_dir / "lib" / ".libs").glob("libfuse.so.2.*")
    )
    if not libraries:
        raise BuildError("libfuse build did not produce libfuse.so.2.*")
    library = stage_dir / "libfuse.so.2"
    shutil.copy2(libraries[0], library)
    return FuseBuild(
        archive=archive,
        library=library,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def fuse_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> FuseBuild:
    package = fuego_manifest["fuse"]
    context = fuego_build_factory("fuse", toolchain=fuego_toolchain)
    return build_fuse(context, package)


@pytest.fixture
def fuse_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    if not fuego_runner.run("test -c /dev/fuse").ok:
        pytest.skip("/dev/fuse is not available on the DUT")
    return fuego_runner


@pytest.fixture
def deployed_fuse(
    fuse_build: FuseBuild,
    fuse_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.fuse.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.mkdir(f"{remote_dir}/lib")
        fuego_deployer.put_file(
            fuse_build.archive,
            f"{remote_dir}/fuse_test_libs.tar.bz2",
        )
        fuego_deployer.put_file(
            fuse_build.library,
            f"{remote_dir}/lib/libfuse.so.2",
        )
        fuego_deployer.put_file(
            DATA_DIR / SCRIPT_NAME,
            f"{remote_dir}/{SCRIPT_NAME}",
        )
        yield remote_dir
    finally:
        try:
            for mountpoint in (
                "fuse/test_hello",
                "fuse/test_fioc",
                "fuse/test_fsel",
            ):
                fuse_runner.run(
                    f"umount {shlex.quote(f'{remote_dir}/{mountpoint}')} "
                    ">/dev/null 2>&1 || true"
                )
        finally:
            fuego_deployer.cleanup(remote_dir)


def test_fuse(
    deployed_fuse: str,
    fuse_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego libfuse example filesystem tests on the DUT."""
    result = fuse_runner.run(
        f"sh -v {SCRIPT_NAME}",
        cwd=deployed_fuse,
        env={"LD_LIBRARY_PATH": f"{deployed_fuse}/lib"},
        timeout=120.0,
    )
    assert result.ok, f"{SCRIPT_NAME} failed: {result.output}"
    results = check_fuse_output(result.output)
    record_status_properties(record_property, results, prefix="fuse")
