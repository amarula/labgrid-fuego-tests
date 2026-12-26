# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.fs_mark test."""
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
from fuego.helpers.recipes import build_make
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_fs_mark"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": {
        "SIZE": "1000000",
        "COUNT": "1000",
    },
}
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class FsMarkBuild:
    """Host build artifacts for the fs_mark test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for fs_mark metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_fs_mark_output(output: str) -> dict[str, float]:
    """Parse the last fs_mark statistics row as the Fuego parser does."""
    lines = [line for line in output.splitlines() if line.strip()]
    if not lines:
        raise ValueError("fs_mark produced no output")
    fields = lines[-1].split()
    if len(fields) < 5:
        raise ValueError(
            f"Not enough fs_mark result fields: {len(fields)} ({fields})"
        )
    return {
        "fs_mark.FSUse": float(int(fields[0])),
        "fs_mark.Count": float(int(fields[1])),
        "fs_mark.Size": float(int(fields[2])),
        "fs_mark.FS_Mark": float(fields[3]),
        "fs_mark.Overhead": float(int(fields[4])),
    }


def check_fs_mark_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse fs_mark metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_fs_mark_output(output)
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
            "fs_mark criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def fs_mark_command(spec: dict[str, str]) -> str:
    """Compose the Fuego fs_mark command line."""
    return f"./fs_mark -d . -n {spec['COUNT']} -s {spec['SIZE']}"


def build_fs_mark(context: BuildContext, package: PackageSpec) -> FsMarkBuild:
    """Cross-compile fs_mark with the migrated no-static patch."""
    build = build_make(context, package, patch_root=DATA_DIR)
    return FsMarkBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def fs_mark_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> FsMarkBuild:
    package = fuego_manifest["fs_mark"]
    context = fuego_build_factory("fs_mark", toolchain=fuego_toolchain)
    return build_fs_mark(context, package)


@pytest.fixture(scope="module")
def deployed_fs_mark(
    fs_mark_build: FsMarkBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.fs_mark.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/fs_mark"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(fs_mark_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_fs_mark(
    deployed_fs_mark: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego fs_mark benchmark on the DUT."""
    spec = SPECS["default"]
    result = fuego_runner.run(
        fs_mark_command(spec),
        cwd=deployed_fs_mark,
        timeout=180.0,
    )
    assert result.ok, f"fs_mark failed: {result.output}"
    metrics = check_fs_mark_output(result.stdout_text)
    record_property("fs_mark_count", spec["COUNT"])
    record_property("fs_mark_size", spec["SIZE"])
    record_property("fs_mark_FS_Mark", metrics["fs_mark.FS_Mark"])
