# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.iperf test."""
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
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.host_peer import (
    HostPeerError,
    discover_host_ip,
    peer_server,
    run_host_command,
)
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_iperf"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": {
        "DURATION": "15",
    },
}
_IPERF_LINE_RE = re.compile(
    r"^\[\s*\d+\]\s+[0-9.]+-[0-9.]+\s+sec\s+\S+\s+\S+\s+"
    r"([0-9.]+)\s+Mbits/sec",
    re.MULTILINE,
)
_METRIC_ORDER = ("tcp.tx", "tcp.bi_tx", "tcp.bi_rx")
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class IperfBuild:
    """Host and DUT build artifacts for the iperf test."""

    binary: Path
    host_binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for the iperf metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_iperf_output(output: str) -> dict[str, float]:
    """Parse the Fuego iperf TCP throughput values."""
    values = [float(value) for value in _IPERF_LINE_RE.findall(output)]
    if len(values) < len(_METRIC_ORDER):
        raise ValueError(
            f"expected 3 iperf Mbits/sec rows, got {len(values)}:\n{output}"
        )
    return dict(zip(_METRIC_ORDER, values, strict=True))


def check_iperf_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse iperf metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_iperf_output(output)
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
            "iperf criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def build_iperf(context: BuildContext, package: PackageSpec) -> IperfBuild:
    """Cross-compile iperf and build its host peer binary."""
    source_dir = context.prepare(package)
    host_source = context.workdir / "host-src"
    if host_source.exists():
        shutil.rmtree(host_source)
    shutil.copytree(source_dir, host_source)

    context.configure(["--disable-shared"], cwd=source_dir)
    context.make([], cwd=source_dir)
    staged = context.stage_files(
        ["src/iperf"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    run_host_command(["./configure", "--disable-shared"], cwd=host_source)
    run_host_command(["make"], cwd=host_source)
    host_binary = host_source / "src" / "iperf"
    if not host_binary.is_file():
        raise HostPeerError(f"Host iperf binary was not built: {host_binary}")
    return IperfBuild(
        binary=staged[0],
        host_binary=host_binary,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def iperf_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> IperfBuild:
    package = fuego_manifest["iperf"]
    context = fuego_build_factory("iperf", toolchain=fuego_toolchain)
    return build_iperf(context, package)


@pytest.fixture(scope="module")
def deployed_iperf(
    iperf_build: IperfBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.iperf.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/iperf"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(iperf_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {remote_binary}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_iperf(
    deployed_iperf: str,
    iperf_build: IperfBuild,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego iperf unidirectional and bidirectional tests."""
    spec = SPECS["default"]
    host_ip = discover_host_ip(fuego_runner)
    duration = spec["DURATION"]
    with peer_server(
        [str(iperf_build.host_binary), "-s"],
        ip=host_ip,
        port=5001,
        wait_for_port=True,
    ) as peer:
        result = fuego_runner.run(
            f"./iperf -c {host_ip} -t {duration}; "
            f"./iperf -c {host_ip} -d -t {duration}",
            cwd=deployed_iperf,
            timeout=180.0,
        )
        peer_output = peer.read_output()
    metrics = check_iperf_output(result.output)
    assert result.ok, (
        f"iperf failed: {result.output}\npeer:\n{peer_output}"
    )
    record_property("iperf_host_ip", host_ip)
    for name, value in metrics.items():
        record_property(f"iperf_{name}", value)
