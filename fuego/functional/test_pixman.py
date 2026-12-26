# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.pixman test."""
from __future__ import annotations

import shlex
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.architecture import (
    pixman_cpu_family,
    target_cpu,
    target_endian,
)
from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_pixman"
PIXMAN_TESTS = (
    "a1-trap-test",
    "alpha-loop",
    "alphamap",
    "affine-test",
    "blitters-test",
    "composite-traps-test",
    "glyph-test",
    "matrix-test",
    "rotate-test",
    "check-formats",
    "pixel-test",
    "prng-test",
    "combiner-test",
    "composite",
    "oob-test",
    "pdf-op-test",
    "fetch-test",
    "radial-perf-test",
    "gradient-crash-test",
    "region-contains-test",
    "region-test",
    "region-translate-test",
    "scaling-crash-test",
    "scaling-helpers-test",
    "scaling-test",
    "thread-test",
    "stress-test",
    "trap-crasher",
    "infinite-loop",
    "lowlevel-blt-bench",
)
EXPECTED_CASES = tuple(f"test{index}" for index in range(1, 31))
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAILED)$"


@dataclass(frozen=True)
class PixmanBuild:
    """Host build artifacts for the pixman test."""

    stage_dir: Path
    binaries: dict[str, Path]
    source_dir: Path


def check_pixman_output(output: str):
    """Parse and validate the Fuego pixman test results."""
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
        raise AssertionError(f"pixman test cases failed: {details}")
    return results


def _write_cross_file(context: BuildContext, path: Path) -> None:
    toolchain = context.toolchain
    if toolchain is None:
        raise BuildError("pixman build requires a toolchain")
    cc = toolchain.get("CC") or f"{toolchain.require('CROSS_COMPILE')}gcc"
    cc_parts = shlex.split(cc)
    compiler = cc_parts[0]
    c_args = cc_parts[1:]
    cflags = toolchain.get("CFLAGS")
    if cflags:
        c_args.extend(shlex.split(cflags))
    ar = toolchain.get("AR") or f"{toolchain.require('CROSS_COMPILE')}ar"
    cpu_family = pixman_cpu_family(toolchain)
    cpu = target_cpu(toolchain) or cpu_family
    endian = target_endian(toolchain)
    lines = [
        "[binaries]",
        f"c = {compiler!r}",
        f"ar = {ar!r}",
        "[built-in options]",
        f"c_args = {c_args!r}",
    ]
    link_args = shlex.split(toolchain.get("LDFLAGS") or "")
    sysroot = (
        toolchain.get("OECORE_TARGET_SYSROOT")
        or toolchain.get("SDKTARGETSYSROOT")
    )
    if sysroot and not any(
        arg.startswith("--sysroot") for arg in link_args
    ):
        link_args.append(f"--sysroot={sysroot}")
    if link_args:
        lines.append(f"c_link_args = {link_args!r}")
    lines.extend(
        [
            "[host_machine]",
            "system = 'linux'",
            f"cpu_family = {cpu_family!r}",
            f"cpu = {cpu!r}",
            f"endian = {endian!r}",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def build_pixman(context: BuildContext, package: PackageSpec) -> PixmanBuild:
    """Cross-compile pixman and its test binaries with Meson."""
    source_dir = context.prepare(package)
    context.workdir.mkdir(parents=True, exist_ok=True)
    build_dir = context.workdir / "build"
    cross_file = context.workdir / "pixman-cross.ini"
    _write_cross_file(context, cross_file)
    context.run(
        [
            "env",
            "-u",
            "OECORE_NATIVE_SYSROOT",
            "meson",
            "setup",
            str(build_dir),
            f"--cross-file={cross_file}",
            "-Dtests=enabled",
            "-Ddemos=disabled",
            "-Dlibpng=disabled",
            "-Dopenmp=disabled",
            "-Dgtk=disabled",
            "-Ddefault_library=static",
        ],
        cwd=source_dir,
    )
    context.run(
        [
            "env",
            "-u",
            "OECORE_NATIVE_SYSROOT",
            "meson",
            "compile",
            "-C",
            str(build_dir),
        ],
        cwd=source_dir,
    )
    raw_artifacts = package.metadata.get("artifacts")
    names: Sequence[str] = (
        tuple(raw_artifacts) if isinstance(raw_artifacts, list) else PIXMAN_TESTS
    )
    stage_dir = context.workdir / "stage"
    staged = context.stage_files(
        [f"test/{name}" for name in names],
        stage_dir,
        base_dir=build_dir,
    )
    return PixmanBuild(
        stage_dir=stage_dir,
        binaries={path.name: path for path in staged},
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def pixman_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> PixmanBuild:
    package = fuego_manifest["pixman"]
    context = fuego_build_factory("pixman", toolchain=fuego_toolchain)
    return build_pixman(context, package)


@pytest.fixture(scope="module")
def deployed_pixman(
    pixman_build: PixmanBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.pixman.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(pixman_build.stage_dir, remote_dir)
        fuego_deployer.put_file(
            DATA_DIR / "run-tests.sh",
            f"{remote_dir}/run-tests.sh",
        )
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_dir)}/*")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_pixman(
    deployed_pixman: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego pixman test binaries on the DUT."""
    result = fuego_runner.run(
        "sh run-tests.sh",
        cwd=deployed_pixman,
        timeout=300.0,
    )
    assert result.ok, f"pixman run-tests.sh failed: {result.output}"
    results = check_pixman_output(result.output)
    record_status_properties(record_property, results, prefix="pixman")
