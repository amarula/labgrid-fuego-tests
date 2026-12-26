# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.boost test."""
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
from fuego.helpers.results import (
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_boost"
BOOST_PROGRAMS = (
    ("boost-chrono", "boost-chrono", "-lboost_system -lboost_chrono"),
    ("boost-timer", "boost-timer", ""),
    ("boost-date-time", "boost-date-time", ""),
    ("boost-random", "boost-random", ""),
    ("boost-thread", "boost-thread", "-lboost_system -lboost_thread"),
    ("boost-graph", "boost-graph", ""),
    ("boost-filesystem", "boost-filesystem", "-lboost_filesystem"),
    ("boost-iostream", "boost-iostream", "-lboost_iostreams"),
    (
        "boost-program-options",
        "boost-program-option",
        "-lboost_program_options",
    ),
    ("boost-regex", "boost-regex", "-lboost_regex"),
    ("boost-signal", "boost-signal", ""),
    ("boost-atomic", "boost-atomic", ""),
    (
        "boost-serialization",
        "boost-serialization",
        "-lboost_serialization",
    ),
    ("boost-system", "boost-system", "-lboost_system -lpthread"),
    ("boost-test", "boost-test", ""),
    (
        "boost-log",
        "boost-log",
        (
            "-g -std=c++11 -rdynamic -lpthread -lboost_log "
            "-lboost_system -lboost_thread -lboost_filesystem"
        ),
    ),
)
BOOST_BINARIES = tuple(output for _source, output, _libs in BOOST_PROGRAMS)
EXPECTED_CASES = tuple(
    f"test{index}" for index in range(1, len(BOOST_PROGRAMS) + 1)
)
_STATUS_PATTERN = r"^TEST-(\d+) (OK|FAILED)$"
RUNTIME_LIBRARIES = (
    "libboost_chrono.so.1.84.0",
    "libboost_filesystem.so.1.84.0",
    "libboost_iostreams.so.1.84.0",
    "libboost_log.so.1.84.0",
    "libboost_program_options.so.1.84.0",
    "libboost_regex.so.1.84.0",
    "libboost_serialization.so.1.84.0",
    "libboost_system.so.1.84.0",
    "libboost_thread.so.1.84.0",
    "libz.so.1",
    "libbz2.so.1",
    "liblzma.so.5",
)


@dataclass(frozen=True)
class BoostBuild:
    """Host build artifacts for the boost example tests."""

    binaries: dict[str, Path]
    runtime_libraries: dict[str, Path]
    source_dir: Path


def check_boost_output(output: str):
    """Parse and validate the Fuego Boost example test results."""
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
        raise AssertionError(f"boost test cases failed: {details}")
    return results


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


def build_boost(context: BuildContext, package: PackageSpec) -> BoostBuild:
    """Cross-compile the 16 Fuego Boost examples with the SDK Boost."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    for source, output, libs in BOOST_PROGRAMS:
        command = f"$CXX {source}.c {libs} -o {output}".replace("  ", " ")
        context.run(command, cwd=source_dir)
    stage_dir = context.workdir / "stage"
    staged = context.stage_files(
        list(BOOST_BINARIES),
        stage_dir,
        base_dir=source_dir,
    )
    runtime_libraries = _stage_runtime_libraries(context)
    return BoostBuild(
        binaries={path.name: path for path in staged},
        runtime_libraries=runtime_libraries,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def boost_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> BoostBuild:
    package = fuego_manifest["boost"]
    context = fuego_build_factory("boost", toolchain=fuego_toolchain)
    return build_boost(context, package)


@pytest.fixture(scope="module")
def deployed_boost(
    boost_build: BoostBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.boost.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in boost_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        for name, library in boost_build.runtime_libraries.items():
            fuego_deployer.put_file(library, f"{remote_dir}/{name}")
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in boost_build.binaries
        )
        fuego_runner.run_check(f"chmod +x {remote_binaries}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_boost(
    deployed_boost: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego Boost example programs on the DUT."""
    script_lines = []
    for index, binary in enumerate(BOOST_BINARIES, start=1):
        script_lines.append(
            f"if ./{binary}; then echo 'TEST-{index} OK'; "
            f"else echo 'TEST-{index} FAILED'; fi"
        )
    result = fuego_runner.run(
        "\n".join(script_lines),
        cwd=deployed_boost,
        timeout=120.0,
        env={"LD_LIBRARY_PATH": deployed_boost},
    )
    results = check_boost_output(result.output)
    record_status_properties(record_property, results, prefix="boost")
