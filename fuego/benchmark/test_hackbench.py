# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.hackbench test."""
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
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_custom
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_hackbench"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": " ",
    "pipes": "--pipe",
    "threads": "--threads",
    "stress": "-s 1024 -l 2000 -g 100 -P --pipe",
}

_TIME_RE = re.compile(r"^Time:\s*([0-9]+(?:\.[0-9]+)?)\s*$", re.MULTILINE)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    'make no_libcpupower=1 CC="${CC:-${CROSS_COMPILE:?}gcc}" '
    'CFLAGS="${CFLAGS:-} -O2" hackbench'
)


@dataclass(frozen=True)
class HackbenchBuild:
    """Host build artifacts for the hackbench test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for hackbench metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_hackbench_output(output: str) -> dict[str, float]:
    """Extract the hackbench elapsed time from command output."""
    match = _TIME_RE.search(output)
    if match is None:
        raise ValueError(f"hackbench time not found in output:\n{output}")
    return {"Time": float(match.group(1))}


def check_hackbench_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse hackbench time and validate the migrated Fuego criteria."""
    metrics = parse_hackbench_output(output)
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    criteria = {
        "criteria": [
            {
                "tguid": "default.Hackbench",
                "min_pass": 1,
            }
        ]
    }
    for name, (operator, value) in reference.items():
        criteria["criteria"].append(
            {
                "tguid": f"default.Hackbench.{name}",
                "reference": {"value": value, "operator": operator},
            }
        )
    criteria_result = evaluate_criteria(
        criteria,
        metrics={
            f"default.Hackbench.{name}": value
            for name, value in metrics.items()
        },
        counts={"default.Hackbench": {"pass": 1}},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Hackbench criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_hackbench(context: BuildContext, package: PackageSpec) -> HackbenchBuild:
    """Cross-compile hackbench and return the staged binary."""
    build = build_custom(
        context,
        package,
        command=_BUILD_COMMAND,
    )
    return HackbenchBuild(binary=build.artifacts[0], source_dir=build.source_dir)


def hackbench_command(params: str) -> str:
    """Compose the hackbench command line for a Fuego spec."""
    params = params.strip()
    return f"./hackbench {params}" if params else "./hackbench"


@pytest.fixture(scope="module")
def hackbench_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> HackbenchBuild:
    package = fuego_manifest["hackbench"]
    context = fuego_build_factory("hackbench", toolchain=fuego_toolchain)
    return build_hackbench(context, package)


@pytest.fixture(scope="module")
def deployed_hackbench(
    hackbench_build: HackbenchBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.hackbench.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/hackbench"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(hackbench_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "params"),
    [
        pytest.param(
            name,
            params,
            id=name,
            marks=(pytest.mark.slow,) if name == "stress" else (),
        )
        for name, params in SPECS.items()
    ],
)
def test_hackbench(
    spec_name: str,
    params: str,
    deployed_hackbench: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego hackbench spec on the DUT."""
    result = fuego_runner.run(
        hackbench_command(params),
        cwd=deployed_hackbench,
        timeout=300.0,
    )
    assert result.ok, f"hackbench failed for spec {spec_name}: {result.output}"
    metrics = check_hackbench_output(result.output)
    record_property("hackbench_spec", spec_name)
    record_property("Hackbench.Time", metrics["Time"])
