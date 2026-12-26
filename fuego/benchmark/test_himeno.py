# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.himeno test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_himeno"
REFERENCE_LOG = DATA_DIR / "reference.log"

_SCORE_RE = re.compile(
    r"^MFLOPS measured\s*:\s*([0-9]+(?:\.[0-9]+)?)",
    re.MULTILINE,
)
_REFERENCE_RE = re.compile(
    r"^\[(\w+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    'make CC="${CC:-${CROSS_COMPILE:?}gcc}" '
    'CFLAGS="${CFLAGS:-} -O3" bmt'
)


@dataclass(frozen=True)
class HimenoBuild:
    """Host build artifacts for the himeno test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds such as ``[himeno|ge]`` + value."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_himeno_output(output: str) -> dict[str, float]:
    """Extract the Himeno MFLOPS score from command output."""
    match = _SCORE_RE.search(output)
    if match is None:
        raise ValueError(f"Himeno score not found in output:\n{output}")
    return {"himeno": float(match.group(1))}


def check_himeno_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse the Himeno score and validate against Fuego reference thresholds."""
    metrics = parse_himeno_output(output)
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    criteria = {
        "criteria": [
            {
                "tguid": f"default.himeno.{name}",
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
            if name in metrics
        ]
    }
    if not criteria["criteria"]:
        raise AssertionError("Himeno reference thresholds did not match any metric")
    criteria_result = evaluate_criteria(
        criteria,
        metrics={f"default.himeno.{name}": value for name, value in metrics.items()},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Himeno criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_himeno(context: BuildContext, package: PackageSpec) -> HimenoBuild:
    """Cross-compile Himeno and return the staged binary."""
    build = build_custom(
        context,
        package,
        command=_BUILD_COMMAND,
    )
    return HimenoBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def himeno_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> HimenoBuild:
    package = fuego_manifest["himeno"]
    context = fuego_build_factory("himeno", toolchain=fuego_toolchain)
    return build_himeno(context, package)


@pytest.fixture(scope="module")
def deployed_himeno(
    himeno_build: HimenoBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.himeno.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/bmt"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(himeno_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_himeno(
    deployed_himeno: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Himeno benchmark on the DUT."""
    result = fuego_runner.run(
        "./bmt",
        cwd=deployed_himeno,
        timeout=300.0,
    )
    assert result.ok, f"Himeno failed: {result.output}"
    metrics = check_himeno_output(result.output)
    record_property("Himeno.MFLOPS", metrics["himeno"])
