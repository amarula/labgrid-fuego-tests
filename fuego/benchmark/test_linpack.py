# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.linpack test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_linpack"
REFERENCE_LOG = DATA_DIR / "reference.log"

SPECS = {
    "default": "",
}

_LINPACK_LINE_RE = re.compile(
    r"^\s*\d+\s+[0-9]+(?:\.[0-9]+)?\s+"
    r"[0-9]+(?:\.[0-9]+)?%\s+[0-9]+(?:\.[0-9]+)?%\s+"
    r"[0-9]+(?:\.[0-9]+)?%\s+([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_REFERENCE_RE = re.compile(
    r"^\[(\w+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    "${CC:-${CROSS_COMPILE:?}gcc} ${CFLAGS:-} -std=gnu89 -O "
    "linpack.c -lm -o linpack"
)


@dataclass(frozen=True)
class LinpackBuild:
    """Host build artifacts for the linpack test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds such as ``[linpack|ge]`` + value."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_linpack_output(output: str) -> dict[str, float]:
    """Extract and average the KFLOPS rows produced by linpack."""
    values = [float(match.group(1)) for match in _LINPACK_LINE_RE.finditer(output)]
    if not values:
        raise ValueError(f"Linpack KFLOPS rows not found in output:\n{output}")
    return {"linpack": sum(values) / len(values)}


def check_linpack_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse the average KFLOPS and validate against Fuego reference thresholds."""
    metrics = parse_linpack_output(output)
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    criteria = {
        "criteria": [
            {
                "tguid": f"default.linpack.{name}",
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
            if name in metrics
        ]
    }
    if not criteria["criteria"]:
        raise AssertionError("Linpack reference thresholds did not match any metric")
    criteria_result = evaluate_criteria(
        criteria,
        metrics={f"default.linpack.{name}": value for name, value in metrics.items()},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Linpack criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_linpack(context: BuildContext, package: PackageSpec) -> LinpackBuild:
    """Cross-compile patched linpack and return the staged binary."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    source_file = source_dir / str(
        package.metadata.get("source_filename", "linpack.c")
    )
    if not source_file.is_file():
        raise BuildError(f"Linpack source file not found: {source_file}")
    context.run(_BUILD_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        ["linpack"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return LinpackBuild(binary=staged[0], source_dir=source_dir)


@pytest.fixture(scope="module")
def linpack_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> LinpackBuild:
    package = fuego_manifest["linpack"]
    context = fuego_build_factory("linpack", toolchain=fuego_toolchain)
    return build_linpack(context, package)


@pytest.fixture(scope="module")
def deployed_linpack(
    linpack_build: LinpackBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.linpack.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/linpack"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(linpack_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "args"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_linpack(
    spec_name: str,
    args: str,
    deployed_linpack: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego linpack spec on the DUT."""
    command = f"./linpack {args}".strip()
    result = fuego_runner.run(
        command,
        cwd=deployed_linpack,
        timeout=300.0,
    )
    assert result.ok, f"Linpack failed for spec {spec_name}: {result.output}"
    metrics = check_linpack_output(result.output)
    record_property("linpack_spec", spec_name)
    record_property("Linpack.Avg_KFLOPS", metrics["linpack"])
