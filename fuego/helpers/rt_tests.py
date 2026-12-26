# SPDX-License-Identifier: Apache-2.0
"""Shared build, deployment, and parsing helpers for rt-tests benchmarks."""
from __future__ import annotations

import re
import shlex
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fuego.helpers.build import BuildContext
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_custom
from fuego.helpers.run import RemoteRunner

_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class RtTestBuild:
    """Host build artifacts for an rt-tests benchmark."""

    binary: Path
    source_dir: Path


def rt_build_command(target: str) -> str:
    """Return the make command for one rt-tests binary."""
    return (
        'make no_libcpupower=1 CC="${CC:-${CROSS_COMPILE:?}gcc}" '
        f'CFLAGS="${{CFLAGS:-}} -O2" {target}'
    )


def build_rt_test(
    context: BuildContext,
    package: PackageSpec,
    *,
    target: str,
) -> RtTestBuild:
    """Cross-compile one rt-tests binary and return the staged artifact."""
    build = build_custom(
        context,
        package,
        command=rt_build_command(target),
        artifacts=[target],
    )
    return RtTestBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@contextmanager
def deploy_rt_test(
    binary: Path,
    deployer: Deployer,
    runner: RemoteRunner,
    *,
    fuego_name: str,
    binary_name: str,
) -> Iterator[str]:
    """Deploy one rt-tests binary into a temporary DUT directory."""
    remote_dir = f"/tmp/fuego.{fuego_name}.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/{binary_name}"
    try:
        deployer.mkdir(remote_dir)
        deployer.put_file(binary, remote_binary)
        runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        yield remote_dir
    finally:
        deployer.cleanup(remote_dir)


@contextmanager
def rt_scheduling_context(runner: RemoteRunner) -> Iterator[None]:
    """Temporarily allow unlimited RT bandwidth when the kernel requires it.

    Kernels built with ``CONFIG_RT_GROUP_SCHED=y`` reject SCHED_FIFO
    unless a realtime budget is available. Fuego documents setting
    ``kernel.sched_rt_runtime_us=-1`` for this case; save and restore the
    original value around the test run.
    """
    sysctl = "/proc/sys/kernel/sched_rt_runtime_us"
    current = runner.run(f"cat {sysctl}")
    original = current.stdout_text.strip() if current.ok else ""
    changed = False
    if re.fullmatch(r"-?[0-9]+", original) and original != "-1":
        write = runner.run(f"echo -1 > {sysctl}")
        changed = write.ok
    try:
        yield
    finally:
        if changed:
            runner.run(f"echo {original} > {sysctl}")


def load_reference_thresholds(
    path: str | Path,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds such as ``[name|le]`` + value."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def evaluate_thresholds(
    metrics: dict[str, float],
    thresholds: dict[str, tuple[str, float]],
    *,
    namespace: str,
) -> None:
    """Evaluate Fuego reference thresholds under ``namespace``."""
    criteria = {
        "criteria": [
            {
                "tguid": f"{namespace}.{name}",
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in thresholds.items()
        ]
    }
    criteria_result = evaluate_criteria(
        criteria,
        metrics={
            f"{namespace}.{name}": value for name, value in metrics.items()
        },
    )
    if not criteria_result.passed:
        raise AssertionError(
            "rt-tests criteria failed: " + "; ".join(criteria_result.failures)
        )


def parse_latency_metrics(
    output: str,
    *,
    pattern: str,
) -> dict[str, float]:
    """Parse min/avg/max latency rows and aggregate them as Fuego does."""
    matches = re.findall(pattern, output, re.MULTILINE)
    if not matches:
        raise ValueError(f"latency rows not found in output:\n{output}")
    min_latencies = [float(match[0]) for match in matches]
    avg_latencies = [float(match[1]) for match in matches]
    max_latencies = [float(match[2]) for match in matches]
    return {
        "max_latency": max(max_latencies),
        "min_latency": min(min_latencies),
        "avg_latency": sum(avg_latencies) / len(avg_latencies),
    }


def parse_interval_metrics(
    output: str,
    *,
    max_pattern: str,
    min_pattern: str,
    avg_pattern: str,
) -> dict[str, float]:
    """Parse max/min/avg interval rows and aggregate them as Fuego does."""
    max_values = re.findall(max_pattern, output, re.MULTILINE)
    min_values = re.findall(min_pattern, output, re.MULTILINE)
    avg_values = re.findall(avg_pattern, output, re.MULTILINE)
    if not max_values or not min_values or not avg_values:
        raise ValueError(f"interval rows not found in output:\n{output}")
    maxima = [float(value) for value in max_values]
    minima = [float(value) for value in min_values]
    averages = [float(value) for value in avg_values]
    return {
        "max_interval": max(maxima),
        "min_interval": min(minima),
        "avg_interval": sum(averages) / len(averages),
    }


def check_latency_output(
    output: str,
    *,
    pattern: str,
    reference_path: str | Path,
    namespace: str = "default.latencies",
) -> dict[str, float]:
    """Parse latency metrics and evaluate the migrated Fuego thresholds."""
    metrics = parse_latency_metrics(output, pattern=pattern)
    thresholds = load_reference_thresholds(reference_path)
    evaluate_thresholds(metrics, thresholds, namespace=namespace)
    return metrics
