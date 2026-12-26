# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.Java test."""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_java"
REFERENCE_LOG = DATA_DIR / "reference.log"

_REQUIRED_PROGRAMS = ("java",)
_JARS = ("scimark2lib.jar", "dacapo-9.12-bach.jar")
_JAVA_COMMANDS = (
    "java -cp scimark2lib.jar jnt.scimark2.commandline",
    "java -jar dacapo-9.12-bach.jar avrora",
    "java -jar dacapo-9.12-bach.jar jython",
    "java -jar dacapo-9.12-bach.jar luindex",
    "java -jar dacapo-9.12-bach.jar lusearch",
    "java -jar dacapo-9.12-bach.jar xalan",
)
_SCIMARK_RE = re.compile(
    r"^\s*(Composite Score|FFT|SOR|Monte Carlo|Sparse matmult|LU)\s*"
    r"(?:Mflops)?\s*:\s*([0-9]+(?:\.[0-9]+)?)",
    re.MULTILINE | re.IGNORECASE,
)
_SCIMARK_NAMES = {
    "composite score": "SciMark.Composite_Score",
    "fft": "SciMark.FFT",
    "sor": "SciMark.SOR",
    "monte carlo": "SciMark.Monte_Carlo",
    "sparse matmult": "SciMark.Sparse_matmult",
    "lu": "SciMark.LU",
}
_DACAPO_RE = re.compile(
    r"^===== DaCapo 9\.12 (\w+) PASSED in (\d{1,7})",
    re.MULTILINE,
)
_DACAPO_GOALS = ("avrora", "jython", "luindex", "lusearch", "xalan")
_EXPECTED_METRICS = (
    "SciMark.Composite_Score",
    "SciMark.FFT",
    "SciMark.SOR",
    "SciMark.Monte_Carlo",
    "SciMark.Sparse_matmult",
    "SciMark.LU",
    *(f"DaCapo.{name}" for name in _DACAPO_GOALS),
)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for the Java benchmarks."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_java_output(output: str) -> dict[str, float]:
    """Parse SciMark2 and DaCapo metrics from Java benchmark output."""
    metrics: dict[str, float] = {}
    for match in _SCIMARK_RE.finditer(output):
        label = re.sub(r"\s+", " ", match.group(1).strip().lower())
        name = _SCIMARK_NAMES.get(label)
        if name is not None:
            metrics[name] = float(match.group(2))
    for match in _DACAPO_RE.finditer(output):
        metrics[f"DaCapo.{match.group(1)}"] = float(match.group(2))
    missing = [name for name in _EXPECTED_METRICS if name not in metrics]
    if missing:
        raise ValueError(
            "Java benchmark output is missing metrics "
            + ", ".join(missing)
        )
    return metrics


def check_java_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse Java benchmark metrics and evaluate Fuego criteria."""
    metrics = parse_java_output(output)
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
            "Java criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


@pytest.fixture(scope="module")
def deployed_java(
    fuego_runner: RemoteRunner,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    require_programs(fuego_runner, _REQUIRED_PROGRAMS)
    package = fuego_manifest["benchmark_java"]
    context = fuego_build_factory("benchmark_java")
    source_dir = context.prepare(package)
    remote_dir = f"/tmp/fuego.Benchmark.Java.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        for jar in _JARS:
            source = source_dir / jar
            if not source.is_file():
                raise AssertionError(f"Java benchmark jar not found: {source}")
            fuego_deployer.put_file(source, f"{remote_dir}/{jar}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_java(
    deployed_java: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego Java benchmark commands on the DUT."""
    result = fuego_runner.run(
        "\n".join(_JAVA_COMMANDS),
        cwd=deployed_java,
        timeout=900.0,
    )
    assert result.ok, f"Java benchmarks failed: {result.output}"
    metrics = check_java_output(result.output)
    for name, value in metrics.items():
        record_property(f"java_{name}", value)
