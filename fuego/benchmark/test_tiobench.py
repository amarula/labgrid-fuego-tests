# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.tiobench test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_tiobench"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": {
        "THREADS": "4",
        "SIZE": "10",
    },
}

_RATE_ROW_RE = re.compile(
    r"^\|\s*(Write|Random Write|Read|Random Read)\s+.*?"
    r"\|\s*[0-9.]+\s*s\s*\|\s*([0-9.]+)\s*MB/s\s*\|",
    re.MULTILINE,
)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_CC = "${CC:-${CROSS_COMPILE:?}gcc}"
_BUILD_COMMAND = (
    f'make LINK="{_CC}" CC="{_CC} -std=gnu89" '
    'AR="${AR:-${CROSS_COMPILE:-}ar}" '
    'RANLIB="${RANLIB:-${CROSS_COMPILE:-}ranlib}" '
    'CFLAGS="${CFLAGS:-} -O2" tiotest'
)


@dataclass(frozen=True)
class TiobenchBuild:
    """Host build artifacts for the tiobench test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for tiobench metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_tiotest_rates(output: str) -> dict[str, float]:
    """Extract rate rows from one tiotest invocation."""
    rates: dict[str, float] = {}
    for match in _RATE_ROW_RE.finditer(output):
        rates[match.group(1)] = float(match.group(2))
    if not rates:
        raise ValueError(f"tiotest rate rows not found in output:\n{output}")
    return rates


def check_tiobench_output(
    sync_output: str,
    seq_output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Combine -S and -W runs and validate the migrated Fuego thresholds."""
    sync_rates = parse_tiotest_rates(sync_output)
    seq_rates = parse_tiotest_rates(seq_output)
    metrics = {
        "Write.Synchronous": sync_rates.get("Write"),
        "Write.Synchronous_Random": sync_rates.get("Random Write"),
        "Read.Synchronous": sync_rates.get("Read"),
        "Read.Synchronous_Random": sync_rates.get("Random Read"),
        "Write.Sequential": seq_rates.get("Write"),
        "Write.Sequential_Random": seq_rates.get("Random Write"),
        "Read.Sequential": seq_rates.get("Read"),
        "Read.Sequential_Random": seq_rates.get("Random Read"),
    }
    missing_rows = [name for name, value in metrics.items() if value is None]
    if missing_rows:
        raise AssertionError(
            "Tiotest output is missing rows: " + ", ".join(missing_rows)
        )
    numeric = {name: float(value) for name, value in metrics.items() if value is not None}
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    missing_thresholds = [name for name in reference if name not in numeric]
    if missing_thresholds:
        raise AssertionError(
            "Tiotest reference thresholds missing metrics: "
            + ", ".join(missing_thresholds)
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
    criteria_result = evaluate_criteria(criteria, metrics=numeric)
    if not criteria_result.passed:
        raise AssertionError(
            "Tiobench criteria failed: " + "; ".join(criteria_result.failures)
        )
    return numeric


def build_tiobench(context: BuildContext, package: PackageSpec) -> TiobenchBuild:
    """Cross-compile tiotest and return the staged binary."""
    build = build_custom(
        context,
        package,
        command=_BUILD_COMMAND,
        patch_root=DATA_DIR,
    )
    return TiobenchBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def tiobench_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> TiobenchBuild:
    package = fuego_manifest["tiobench"]
    context = fuego_build_factory("tiobench", toolchain=fuego_toolchain)
    return build_tiobench(context, package)


@pytest.fixture(scope="module")
def deployed_tiobench(
    tiobench_build: TiobenchBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.tiobench.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/tiotest"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(tiobench_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_tiobench(
    deployed_tiobench: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego tiobench synchronous and sequential workloads."""
    spec = SPECS["default"]
    sync_result = fuego_runner.run(
        f"./tiotest -d . -t {spec['THREADS']} -f {spec['SIZE']} -S",
        cwd=deployed_tiobench,
        timeout=120.0,
    )
    assert sync_result.ok, f"tiotest -S failed: {sync_result.output}"
    seq_result = fuego_runner.run(
        f"./tiotest -d . -t {spec['THREADS']} -f {spec['SIZE']} -W",
        cwd=deployed_tiobench,
        timeout=120.0,
    )
    assert seq_result.ok, f"tiotest -W failed: {seq_result.output}"
    metrics = check_tiobench_output(sync_result.output, seq_result.output)
    for name, value in metrics.items():
        record_property(name, value)
