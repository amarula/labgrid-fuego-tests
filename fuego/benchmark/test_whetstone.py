# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.Whetstone test."""
from __future__ import annotations

import json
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_whetstone"
CRITERIA_PATH = DATA_DIR / "criteria.json"

SPECS = {
    "default": 100_000,
}

_SCORE_RE = re.compile(
    r"^C Converted Double Precision Whetstones:\s*([0-9]+(?:\.[0-9]+)?)",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    "${CC:-${CROSS_COMPILE:?}gcc} ${CFLAGS:-} -DTIME whetstone.c -lm -o whetstone"
)


@dataclass(frozen=True)
class WhetstoneBuild:
    """Host build artifacts for the Whetstone test."""

    binary: Path
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_whetstone_output(output: str) -> dict[str, float]:
    """Extract the Whetstone score from command output."""
    match = _SCORE_RE.search(output)
    if match is None:
        raise ValueError(f"Whetstone score not found in output:\n{output}")
    return {"Score": float(match.group(1))}


def check_whetstone_output(
    output: str,
    criteria_document: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse the Whetstone score and evaluate the Fuego criteria."""
    if "Insufficient duration" in output:
        raise AssertionError(
            "Whetstone duration was too short; increase the LOOP count:\n"
            f"{output}"
        )
    metrics = parse_whetstone_output(output)
    criteria = criteria_document if criteria_document is not None else load_criteria()
    criteria_result = evaluate_criteria(
        criteria,
        metrics={"default.Whetstone.Score": metrics["Score"]},
        counts={"default.Whetstone": {"pass": 1, "fail": 0}},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Whetstone criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def run_whetstone_with_scaling(
    runner: RemoteRunner,
    remote_dir: str,
    requested_loops: int,
    *,
    max_attempts: int = 3,
) -> tuple[Any, int]:
    """Run Whetstone, increasing LOOPS if its 1-second timer is too coarse."""
    loops = requested_loops
    result: Any = None
    for _attempt in range(max_attempts):
        result = runner.run(
            f"./whetstone {loops}",
            cwd=remote_dir,
            timeout=300.0,
        )
        if "Insufficient duration" not in result.output:
            return result, loops
        loops *= 10
    raise AssertionError(
        f"Whetstone duration remained too short after "
        f"{max_attempts} attempts (last LOOPS={loops // 10})"
    )


def build_whetstone(context: BuildContext, package: PackageSpec) -> WhetstoneBuild:
    """Cross-compile Whetstone and return the staged binary."""
    source_dir = context.prepare(package)
    source_file = source_dir / str(
        package.metadata.get("source_file", "whetstone.c")
    )
    if not source_file.is_file():
        raise BuildError(f"Whetstone source file not found: {source_file}")
    context.run(_BUILD_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        ["whetstone"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return WhetstoneBuild(binary=staged[0], source_dir=source_dir)


@pytest.fixture(scope="module")
def whetstone_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> WhetstoneBuild:
    package = fuego_manifest["whetstone"]
    context = fuego_build_factory("whetstone", toolchain=fuego_toolchain)
    return build_whetstone(context, package)


@pytest.fixture(scope="module")
def deployed_whetstone(
    whetstone_build: WhetstoneBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.Whetstone.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/whetstone"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(whetstone_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "loops"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_whetstone(
    spec_name: str,
    loops: int,
    deployed_whetstone: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego Whetstone spec on the DUT."""
    result, executed_loops = run_whetstone_with_scaling(
        fuego_runner,
        deployed_whetstone,
        loops,
    )
    assert result.ok, f"Whetstone failed for spec {spec_name}: {result.output}"
    metrics = check_whetstone_output(result.output)
    record_property("whetstone_spec", spec_name)
    record_property("whetstone_requested_loops", loops)
    record_property("whetstone_executed_loops", executed_loops)
    record_property("whetstone_auto_scaled", executed_loops != loops)
    record_property("Whetstone.Score", metrics["Score"])
