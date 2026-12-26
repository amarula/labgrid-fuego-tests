# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.zlib test."""
from __future__ import annotations

import re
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
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_zlib"
BINARIES = ("example", "minigzip")

_RESULT_LINE_RE = re.compile(
    r"^\s*(zlib|minigzip) test (OK|FAILED)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    "./configure --static && "
    'make CC="${CC:-${CROSS_COMPILE:?}gcc}" '
    'AR="${AR:-${CROSS_COMPILE:-}ar}" '
    'RANLIB="${RANLIB:-${CROSS_COMPILE:-}ranlib}" '
    'CFLAGS="${CFLAGS:-}" LDFLAGS="${LDFLAGS:-}" example minigzip'
)


@dataclass(frozen=True)
class ZlibBuild:
    """Host build artifacts for the zlib test."""

    example: Path
    minigzip: Path
    source_dir: Path


def parse_zlib_results(output: str) -> dict[str, str]:
    """Parse zlib/minigzip result lines into Fuego-style statuses."""
    results: dict[str, str] = {}
    for match in _RESULT_LINE_RE.finditer(output):
        name = match.group(1)
        results[name] = "PASS" if match.group(2) == "OK" else "FAIL"
    return results


def check_zlib_output(output: str) -> dict[str, str]:
    """Validate the migrated Fuego Functional.zlib processing checks."""
    failed_markers = [
        f"{name} test FAILED"
        for name in ("zlib", "minigzip")
        if f"{name} test FAILED" in output
    ]
    results = parse_zlib_results(output)
    missing = [
        name
        for name in ("zlib", "minigzip")
        if results.get(name) != "PASS"
    ]
    if failed_markers or missing:
        details = []
        if failed_markers:
            details.append("failures: " + ", ".join(failed_markers))
        if missing:
            details.append("missing successful cases: " + ", ".join(missing))
        raise AssertionError(
            "zlib test checks failed (" + "; ".join(details) + f"):\n{output}"
        )
    return results


def build_zlib(context: BuildContext, package: PackageSpec) -> ZlibBuild:
    """Cross-compile zlib and the example/minigzip binaries."""
    source_dir = context.prepare(package)
    if not (source_dir / "configure").is_file():
        raise BuildError(f"zlib configure script not found in {source_dir}")
    if not (source_dir / "Makefile.in").is_file():
        raise BuildError(f"zlib Makefile.in not found in {source_dir}")
    context.run(_BUILD_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        list(BINARIES),
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return ZlibBuild(
        example=staged[0],
        minigzip=staged[1],
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def zlib_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> ZlibBuild:
    package = fuego_manifest["zlib"]
    context = fuego_build_factory("zlib", toolchain=fuego_toolchain)
    return build_zlib(context, package)


@pytest.fixture(scope="module")
def deployed_zlib(
    zlib_build: ZlibBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.zlib.{uuid.uuid4().hex}"
    remote_example = f"{remote_dir}/example"
    remote_minigzip = f"{remote_dir}/minigzip"
    remote_script = f"{remote_dir}/zlib-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(zlib_build.example, remote_example)
        fuego_deployer.put_file(zlib_build.minigzip, remote_minigzip)
        fuego_deployer.put_file(DATA_DIR / "zlib-device.sh", remote_script)
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_example)} "
            f"{shlex.quote(remote_minigzip)} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_zlib(
    deployed_zlib: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego zlib example/minigzip checks on the DUT."""
    result = fuego_runner.run(
        "sh ./zlib-device.sh",
        cwd=deployed_zlib,
        timeout=60.0,
    )
    assert result.ok, f"zlib-device.sh failed: {result.output}"
    results = check_zlib_output(result.output)
    record_property("zlib_example", results["zlib"])
    record_property("zlib_minigzip", results["minigzip"])
