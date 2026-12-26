# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.nbench_byte test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_nbench_byte"
REFERENCE_LOG = DATA_DIR / "reference.log"
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_NUMBER = r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
_TEST_LINE_RE = re.compile(
    rf"^([A-Z][A-Z -]*?)\s*:\s*({_NUMBER})\s*:\s*"
    rf"({_NUMBER})\s*:\s*({_NUMBER})\s*$",
    re.MULTILINE,
)
_INDEX_LINE_RE = re.compile(
    r"^(INTEGER|MEMORY|FLOATING-POINT)\s+INDEX\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_BUILD_COMMAND = (
    'rm -f pointer.h && touch pointer.h && '
    'make CC="${CC:-${CROSS_COMPILE:?}gcc}" '
    'CFLAGS="${CFLAGS:-} -O3 -std=gnu89" '
    'AR="${AR:-${CROSS_COMPILE:-}ar}" '
    'RANLIB="${RANLIB:-${CROSS_COMPILE:-}ranlib}" nbench'
)


@dataclass(frozen=True)
class NbenchBuild:
    """Host build artifacts for the nbench test."""

    binary: Path
    runtime_files: tuple[Path, ...]
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference.log thresholds for nbench metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def _normalize_output(output: str) -> str:
    lines: list[str] = []
    for raw_line in output.splitlines():
        if raw_line.startswith("** WARNING"):
            continue
        line = raw_line.rstrip()
        if line.lstrip().startswith(":") and lines:
            lines[-1] = lines[-1].rstrip().rstrip(":") + " " + line.strip()
        else:
            lines.append(line)
    return "\n".join(lines)


def parse_nbench_output(output: str) -> dict[str, float]:
    """Parse nbench indexes and per-test new-index scores."""
    cleaned = _normalize_output(output)
    metrics: dict[str, float] = {}
    for match in _INDEX_LINE_RE.finditer(cleaned):
        metrics[f"INDEX.{match.group(1)}"] = float(match.group(2))
    for match in _TEST_LINE_RE.finditer(cleaned):
        name = " ".join(match.group(1).split())
        parts = name.split()
        if "INDEX" in parts:
            continue
        if len(parts) > 1:
            key = f"TEST_GROUP1.{parts[0]}_{parts[1]}"
        else:
            key = f"TEST_GROUP2.{parts[0]}"
        metrics[key] = float(match.group(4))
    return metrics


def check_nbench_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse nbench metrics and validate the migrated Fuego thresholds."""
    metrics = parse_nbench_output(output)
    reference = thresholds if thresholds is not None else load_reference_thresholds()
    missing = [name for name in reference if name not in metrics]
    if missing:
        raise AssertionError(
            "Nbench output is missing metrics: " + ", ".join(missing)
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
            "Nbench criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def resolve_runtime_files(package: PackageSpec, source_dir: Path) -> tuple[Path, ...]:
    """Resolve nbench data files declared by the manifest."""
    names = package.metadata.get("runtime_files", [])
    if not isinstance(names, (list, tuple)) or not all(
        isinstance(name, str) for name in names
    ):
        raise ValueError("nbench runtime_files must be a list of strings")
    files = []
    for name in names:
        path = source_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"nbench runtime file not found: {path}")
        files.append(path)
    return tuple(files)


def build_nbench(context: BuildContext, package: PackageSpec) -> NbenchBuild:
    """Cross-compile nbench and return the staged binary and data files."""
    build = build_custom(
        context,
        package,
        command=_BUILD_COMMAND,
        patch_root=DATA_DIR,
    )
    runtime_files = resolve_runtime_files(package, build.source_dir)
    return NbenchBuild(
        binary=build.artifacts[0],
        runtime_files=runtime_files,
        source_dir=build.source_dir,
    )


@pytest.fixture(scope="module")
def nbench_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> NbenchBuild:
    package = fuego_manifest["nbench_byte"]
    context = fuego_build_factory("nbench_byte", toolchain=fuego_toolchain)
    return build_nbench(context, package)


@pytest.fixture(scope="module")
def deployed_nbench(
    nbench_build: NbenchBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.nbench_byte.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/nbench"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(nbench_build.binary, remote_binary)
        for runtime_file in nbench_build.runtime_files:
            fuego_deployer.put_file(
                runtime_file,
                f"{remote_dir}/{runtime_file.name}",
            )
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_nbench_byte(
    deployed_nbench: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the nbench benchmark on the DUT and validate its metrics."""
    result = fuego_runner.run(
        "./nbench",
        cwd=deployed_nbench,
        timeout=600.0,
    )
    assert result.ok, f"nbench failed: {result.output}"
    metrics = check_nbench_output(result.output)
    for name, value in metrics.items():
        record_property(name, value)
