"""Migrated Fuego Benchmark.ffsb test."""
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

from fuego.helpers.build import BuildContext
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_autotools
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_ffsb"
CRITERIA_PATH = DATA_DIR / "criteria.json"
PROFILE_PATH = DATA_DIR / "profile_everything"

_MAIN_RE = re.compile(
    r"^\s*(readall|create|append|delete|stat|writeall|writeall_fsync|"
    r"open_close|create_fsync|append_fsync)\s{1}:\s*"
    r"(\d+\.?\d*)\s*(\d+\.?\d*)\s*(\d+\.?\d*)%\s*"
    r"(\d+\.?\d*)%\s*(NA|\d+\.?\d*).*$",
    re.MULTILINE,
)
_THROUGHPUT_RE = re.compile(
    r"^(Read|Write)\s{1}Throughput:\s*(\d+\.?\d*)(\D{1})B/sec$",
    re.MULTILINE,
)
_SYSCALL_RE = re.compile(
    r"^\[\s*(\D+)\]\s*(\d+\.?\d*)\s*(\d+\.?\d*)\s*(\d+\.?\d*).*$",
    re.MULTILINE,
)
_UNIT_MULTIPLIERS = {"K": 1.0, "M": 1000.0, "G": 1000000.0}


@dataclass(frozen=True)
class FfsbBuild:
    """Host build artifacts for the ffsb test."""

    binary: Path
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_ffsb_output(output: str) -> dict[str, float]:
    """Parse ffsb operation, throughput, and syscall latency metrics."""
    main_matches = _MAIN_RE.findall(output)
    if not main_matches:
        raise ValueError(f"ffsb main results not found in output:\n{output}")
    metrics: dict[str, float] = {}
    for name, transactions, tps, tpercent, opweight, _tput in main_matches:
        metrics[f"Main.{name}.Transactions"] = float(transactions)
        metrics[f"Main.{name}.TPS"] = float(tps)
        metrics[f"Main.{name}.TPercent"] = float(tpercent)
        metrics[f"Main.{name}.OpWeight"] = float(opweight)
    for direction, value, unit in _THROUGHPUT_RE.findall(output):
        multiplier = _UNIT_MULTIPLIERS.get(unit)
        if multiplier is None:
            raise ValueError(f"Unsupported ffsb throughput unit: {unit!r}")
        metrics[f"Throughput.{direction}.Throughput"] = (
            float(value) * multiplier
        )
    for name, minimum, average, maximum in _SYSCALL_RE.findall(output):
        syscall = name.strip()
        metrics[f"Syscall_latency.{syscall}.Min"] = float(minimum)
        metrics[f"Syscall_latency.{syscall}.Avg"] = float(average)
        metrics[f"Syscall_latency.{syscall}.Max"] = float(maximum)
    return metrics


def check_ffsb_output(
    output: str,
    *,
    criteria: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse ffsb metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_ffsb_output(output)
    criteria_document = criteria if criteria is not None else load_criteria()
    criteria_result = evaluate_criteria(criteria_document, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "ffsb criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_ffsb(context: BuildContext, package: PackageSpec) -> FfsbBuild:
    """Cross-compile ffsb with refreshed autotools config files."""
    build = build_autotools(
        context,
        package,
        pre_commands=(
            "cp /usr/share/misc/config.sub /usr/share/misc/config.guess .",
        ),
    )
    return FfsbBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def ffsb_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> FfsbBuild:
    package = fuego_manifest["ffsb"]
    context = fuego_build_factory("ffsb", toolchain=fuego_toolchain)
    return build_ffsb(context, package)


@pytest.fixture(scope="module")
def deployed_ffsb(
    ffsb_build: FfsbBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    disk_root = "/data"
    if not fuego_runner.run("test -d /data && test -w /data").ok:
        disk_root = "/tmp"
    remote_dir = f"{disk_root}/fuego.Benchmark.ffsb.{uuid.uuid4().hex}"
    was_deployed = False
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(ffsb_build.binary, f"{remote_dir}/ffsb")
        fuego_deployer.put_file(
            PROFILE_PATH,
            f"{remote_dir}/profile_everything",
        )
        fuego_deployer.mkdir(f"{remote_dir}/data")
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_dir + '/ffsb')} && "
            f"sed -i {shlex.quote(f's|/mnt/test1|{remote_dir}/data|g')} "
            f"{shlex.quote(remote_dir + '/profile_everything')}"
        )
        was_deployed = True
        yield remote_dir
    finally:
        if was_deployed:
            fuego_deployer.cleanup(remote_dir)


def test_ffsb(
    deployed_ffsb: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego ffsb profile_everything benchmark on the DUT."""
    result = fuego_runner.run(
        "./ffsb profile_everything",
        cwd=deployed_ffsb,
        timeout=180.0,
    )
    assert result.ok, f"ffsb failed: {result.output}"
    metrics = check_ffsb_output(result.stdout_text)
    record_property("ffsb_metrics_count", len(metrics))
    if "Throughput.Read.Throughput" in metrics:
        record_property(
            "ffsb_read_throughput",
            metrics["Throughput.Read.Throughput"],
        )
    if "Throughput.Write.Throughput" in metrics:
        record_property(
            "ffsb_write_throughput",
            metrics["Throughput.Write.Throughput"],
        )
