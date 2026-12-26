# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.Stream test."""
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
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_stream"
REFERENCE_LOG = DATA_DIR / "reference.log"
STREAM_METRICS = ("Copy", "Scale", "Add", "Triad")

_METRIC_LINE_RE = re.compile(
    r"^(Copy|Scale|Add|Triad):\s*([0-9]+(?:\.[0-9]+)?)",
    re.MULTILINE,
)
_REFERENCE_RE = re.compile(
    r"^\[(\w+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    "${CC:-${CROSS_COMPILE:?}gcc} ${CFLAGS:-} -O2 stream.c -o stream_c.exe"
)


@dataclass(frozen=True)
class StreamBuild:
    """Host build artifacts for the STREAM test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds such as ``[Copy|ge]`` + value."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_stream_output(output: str) -> dict[str, float]:
    """Extract the best STREAM rate (MB/s) for each kernel."""
    metrics: dict[str, float] = {}
    for match in _METRIC_LINE_RE.finditer(output):
        metrics[match.group(1)] = float(match.group(2))
    return metrics


def check_stream_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse STREAM rates and validate them against Fuego reference thresholds."""
    if "Failed Validation" in output:
        raise AssertionError(f"STREAM validation failed:\n{output}")
    metrics = parse_stream_output(output)
    missing = [name for name in STREAM_METRICS if name not in metrics]
    if missing:
        raise AssertionError(
            f"STREAM output is missing metrics: {', '.join(missing)}:\n{output}"
        )
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    criteria = {
        "criteria": [
            {
                "tguid": f"default.Stream.{name}",
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
            if name in STREAM_METRICS
        ]
    }
    criteria_result = evaluate_criteria(
        criteria,
        metrics={f"default.Stream.{name}": value for name, value in metrics.items()},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "STREAM criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_stream(context: BuildContext, package: PackageSpec) -> StreamBuild:
    """Cross-compile STREAM and return the staged binary."""
    source_dir = context.prepare(package)
    source_file = source_dir / str(package.metadata.get("source_file", "stream.c"))
    if not source_file.is_file():
        raise BuildError(f"STREAM source file not found: {source_file}")
    context.run(_BUILD_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        ["stream_c.exe"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return StreamBuild(binary=staged[0], source_dir=source_dir)


@pytest.fixture(scope="module")
def stream_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> StreamBuild:
    package = fuego_manifest["stream"]
    context = fuego_build_factory("stream", toolchain=fuego_toolchain)
    return build_stream(context, package)


@pytest.fixture(scope="module")
def deployed_stream(
    stream_build: StreamBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.Stream.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/stream_c.exe"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(stream_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_stream(
    deployed_stream: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the STREAM benchmark on the DUT and validate its rates."""
    result = fuego_runner.run(
        "./stream_c.exe",
        cwd=deployed_stream,
        timeout=300.0,
    )
    assert result.ok, f"STREAM failed: {result.output}"
    metrics = check_stream_output(result.output)
    for name in STREAM_METRICS:
        record_property(f"Stream.{name}", metrics[name])
