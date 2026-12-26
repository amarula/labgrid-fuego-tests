# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.ebizzy test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_ebizzy"
REFERENCE_LOG = DATA_DIR / "reference.log"

SPECS = {
    "default": {
        "CHUNKS": "1000",
        "CHUNK_SIZE": "51200",
        "TIME": "100",
        "THREADS": "100",
    },
}

_RATE_RE = re.compile(r"^([0-9]+)\s+records/s\s*$", re.MULTILINE)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    "${CC:-${CROSS_COMPILE:?}gcc} ${CFLAGS:-} "
    "-Wall -Wshadow -lpthread -o ebizzy ebizzy.c"
)


@dataclass(frozen=True)
class EbizzyBuild:
    """Host build artifacts for the ebizzy test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds such as ``[ebizzy|ge]`` + value."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_ebizzy_output(output: str) -> dict[str, float]:
    """Extract the ebizzy records/s rate from command output."""
    match = _RATE_RE.search(output)
    if match is None:
        raise ValueError(f"ebizzy rate not found in output:\n{output}")
    return {"ebizzy": float(match.group(1))}


def check_ebizzy_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse the ebizzy rate and validate the migrated Fuego thresholds."""
    metrics = parse_ebizzy_output(output)
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    criteria = {
        "criteria": [
            {
                "tguid": f"default.ebizzy.{name}",
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
            if name in metrics
        ]
    }
    if not criteria["criteria"]:
        raise AssertionError("Ebizzy reference thresholds did not match any metric")
    criteria_result = evaluate_criteria(
        criteria,
        metrics={f"default.ebizzy.{name}": value for name, value in metrics.items()},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Ebizzy criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_ebizzy(context: BuildContext, package: PackageSpec) -> EbizzyBuild:
    """Cross-compile ebizzy and return the staged binary."""
    build = build_custom(
        context,
        package,
        command=_BUILD_COMMAND,
    )
    return EbizzyBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def ebizzy_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> EbizzyBuild:
    package = fuego_manifest["ebizzy"]
    context = fuego_build_factory("ebizzy", toolchain=fuego_toolchain)
    return build_ebizzy(context, package)


@pytest.fixture(scope="module")
def deployed_ebizzy(
    ebizzy_build: EbizzyBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.ebizzy.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/ebizzy"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(ebizzy_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_ebizzy(
    spec_name: str,
    spec: dict[str, str],
    deployed_ebizzy: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego ebizzy spec on the DUT."""
    command = (
        "./ebizzy -m -n {CHUNKS} -P -R -s {CHUNK_SIZE} "
        "-S {TIME} -t {THREADS}"
    ).format(**spec)
    result = fuego_runner.run(
        command,
        cwd=deployed_ebizzy,
        timeout=300.0,
    )
    assert result.ok, f"ebizzy failed for spec {spec_name}: {result.output}"
    metrics = check_ebizzy_output(result.output)
    record_property("ebizzy_spec", spec_name)
    record_property("Ebizzy.RecordsPerSecond", metrics["ebizzy"])
