# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.sysbench test."""
from __future__ import annotations

import re
import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_sysbench"
RUN_COMMAND = (
    "./sysbench --num-threads=4 --test=cpu "
    "--cpu-max-prime=20000 --validate run"
)
_TOTAL_TIME_RE = re.compile(
    r"^.*total time:\s+([0-9]+(?:\.[0-9]+)?)s\s*$",
    re.MULTILINE,
)
_EVENTS_RE = re.compile(
    r"^.*events \(avg/stddev\):\s+([0-9]+(?:\.[0-9]+)?)/.*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class SysbenchBuild:
    """Host build artifacts for the sysbench benchmark."""

    binary: Path
    source_dir: Path


def parse_sysbench_output(output: str) -> dict[str, float]:
    """Parse the Fuego sysbench CPU total time and event fairness metrics."""
    total = _TOTAL_TIME_RE.search(output)
    events = _EVENTS_RE.search(output)
    if total is None or events is None:
        raise ValueError(
            "sysbench output is missing total time or events metrics:\n"
            f"{output}"
        )
    return {
        "cpu.prime_calculation": float(total.group(1)),
        "cpu.thread_fairness": float(events.group(1)),
    }


def build_sysbench(context: BuildContext, package: PackageSpec) -> SysbenchBuild:
    """Cross-compile the pinned sysbench source with Fuego patches."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    context.run(["./autogen.sh"], cwd=source_dir)
    for name in ("config.sub", "config.guess"):
        candidate = Path("/usr/share/misc") / name
        if candidate.is_file():
            shutil.copy2(candidate, source_dir / "config" / name)
    context.configure(["--without-mysql"], cwd=source_dir)
    context.make([], cwd=source_dir)
    staged = context.stage_files(
        ["sysbench/sysbench"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return SysbenchBuild(binary=staged[0], source_dir=source_dir)


@pytest.fixture(scope="module")
def sysbench_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> SysbenchBuild:
    package = fuego_manifest["sysbench"]
    context = fuego_build_factory("sysbench", toolchain=fuego_toolchain)
    return build_sysbench(context, package)


@pytest.fixture(scope="module")
def deployed_sysbench(
    sysbench_build: SysbenchBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.sysbench.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/sysbench"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(sysbench_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {remote_binary}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_sysbench(
    deployed_sysbench: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego sysbench CPU benchmark on the DUT."""
    result = fuego_runner.run(
        RUN_COMMAND,
        cwd=deployed_sysbench,
        timeout=180.0,
    )
    assert result.ok, f"sysbench failed: {result.output}"
    metrics = parse_sysbench_output(result.output)
    for name, value in metrics.items():
        record_property(f"sysbench_{name}", value)
