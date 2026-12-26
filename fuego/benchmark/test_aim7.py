# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.aim7 test."""
from __future__ import annotations

import platform
import re
import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_aim7"
REFERENCE_LOG = DATA_DIR / "reference.log"
WORKLOADS = (
    ("short", "workfile.short"),
    ("utime", "workfile.all_utime"),
)
_MAX_JOBS_RE = re.compile(
    r"^Max Jobs per Minute\s+([0-9]+\.[0-9]+)",
    re.MULTILINE,
)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class Aim7Build:
    """Host build artifacts for the AIM7 benchmark."""

    binary: Path
    runtime_library: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego AIM7 reference thresholds."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_aim7_output(output: str) -> dict[str, float]:
    """Parse the short and utime max jobs-per-minute results."""
    values = [float(match.group(1)) for match in _MAX_JOBS_RE.finditer(output)]
    if len(values) < 2:
        raise ValueError(
            "AIM7 output did not contain both workload results:\n" + output
        )
    return {
        "short": values[0],
        "utime": values[1],
    }


def check_aim7_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse AIM7 metrics and evaluate Fuego reference thresholds."""
    metrics = parse_aim7_output(output)
    reference = (
        thresholds if thresholds is not None else load_reference_thresholds()
    )
    criteria = {
        "criteria": [
            {
                "tguid": name,
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
        ]
    }
    criteria_result = evaluate_criteria(criteria, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "AIM7 criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def _stage_runtime_library(
    context: BuildContext,
    destination: Path,
) -> Path:
    toolchain = context.toolchain
    if toolchain is None:
        raise BuildError("AIM7 build requires a toolchain environment")
    sysroot = (
        toolchain.get("OECORE_TARGET_SYSROOT")
        or toolchain.get("SDKTARGETSYSROOT")
        or toolchain.get("STAGING_DIR")
    )
    if not sysroot:
        raise BuildError("AIM7 build requires a target sysroot")
    staged = context.stage_files(
        ["usr/lib/libaio.so.1"],
        destination,
        base_dir=Path(sysroot),
    )
    return staged[0]


def build_aim7(context: BuildContext, package: PackageSpec) -> Aim7Build:
    """Cross-compile AIM7/reaim and stage its libaio runtime."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    toolchain = context.toolchain
    if toolchain is None:
        raise BuildError("AIM7 build requires a toolchain environment")
    context.run(["./bootstrap"], cwd=source_dir)
    context.run(
        [
            "./configure",
            "--host",
            toolchain.dump_machine(),
            "--build",
            f"{platform.machine()}-linux-gnu",
            "LIBS=-laio",
        ],
        cwd=source_dir,
    )
    context.make(["AM_CFLAGS=-fcommon"], cwd=source_dir)
    stage_dir = context.workdir / "stage"
    staged = context.stage_files(
        ["src/reaim"],
        stage_dir,
        base_dir=source_dir,
    )
    runtime_library = _stage_runtime_library(context, stage_dir)
    return Aim7Build(
        binary=staged[0],
        runtime_library=runtime_library,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def aim7_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Aim7Build:
    package = fuego_manifest["aim7"]
    context = fuego_build_factory("aim7", toolchain=fuego_toolchain)
    return build_aim7(context, package)


@pytest.fixture
def deployed_aim7(
    aim7_build: Aim7Build,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[tuple[str, str]]:
    remote_dir = f"/tmp/fuego.Benchmark.aim7.{uuid.uuid4().hex}"
    disk_dir = (
        f"{resolve_target_data_dir(fuego_runner).rstrip('/')}/"
        f"fuego.Benchmark.aim7.{uuid.uuid4().hex}"
    )
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.mkdir(f"{remote_dir}/lib")
        fuego_deployer.put_file(
            aim7_build.binary,
            f"{remote_dir}/reaim",
        )
        fuego_deployer.put_file(
            aim7_build.runtime_library,
            f"{remote_dir}/lib/libaio.so.1",
        )
        fuego_deployer.put_directory(
            aim7_build.source_dir / "data",
            f"{remote_dir}/data",
        )
        fuego_deployer.put_directory(
            aim7_build.source_dir / "scripts",
            f"{remote_dir}/scripts",
        )
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_dir + '/reaim')}"
        )
        fuego_runner.run_check(f"mkdir -p {shlex.quote(disk_dir)}")
        fuego_runner.run_check(
            f"sed -i 's|^DISKDIR .*|DISKDIR {disk_dir}|' data/reaim.config",
            cwd=remote_dir,
        )
        yield remote_dir, disk_dir
    finally:
        try:
            fuego_runner.remove(disk_dir)
        finally:
            fuego_deployer.cleanup(remote_dir)


def test_aim7(
    deployed_aim7: tuple[str, str],
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego AIM7 short and all_utime workloads on the DUT."""
    remote_dir, _disk_dir = deployed_aim7
    command_env = {"LD_LIBRARY_PATH": f"{remote_dir}/lib"}
    outputs: list[str] = []
    for _name, workfile in WORKLOADS:
        result = fuego_runner.run(
            f"./reaim -c ./data/reaim.config -f ./data/{workfile}",
            cwd=remote_dir,
            env=command_env,
            timeout=420.0,
        )
        outputs.append(result.output)
        assert result.ok, (
            f"AIM7 {workfile} failed: {result.output}"
        )
    metrics = check_aim7_output("\n".join(outputs))
    for name, value in metrics.items():
        record_property(f"aim7_{name}", value)
