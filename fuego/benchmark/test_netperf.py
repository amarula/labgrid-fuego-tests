# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.netperf test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_netperf"
REFERENCE_LOG = DATA_DIR / "reference.log"
SCRIPT_NAME = "netperf-rabench_script"
SPECS = {
    "default": {
        "PERT": "15",
    },
}
_HEADER_RE = re.compile(r"^(MIGRATED TCP (?:STREAM|MAERTS)) TEST from ")
_ROW_RE = re.compile(
    r"^\s*\d+\s+\d+\s+\d+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)",
    re.MULTILINE,
)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_CONFIGURE_CFLAGS = "CFLAGS=-O2 -std=gnu89 -fcommon"


@dataclass(frozen=True)
class NetperfBuild:
    """Host and DUT build artifacts for the netperf tests."""

    binary: Path
    host_binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for the netperf metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_netperf_output(output: str) -> dict[str, float]:
    """Parse netperf throughput and local CPU utilization results."""
    metrics: dict[str, float] = {}
    lines = output.splitlines()
    for index, line in enumerate(lines):
        header = _HEADER_RE.match(line)
        if header is None:
            continue
        name = header.group(1).replace(" ", "_")
        for candidate in lines[index + 1:index + 16]:
            row = _ROW_RE.match(candidate)
            if row is not None:
                metrics[f"{name}.net"] = float(row.group(1))
                metrics[f"{name}.cpu"] = float(row.group(2))
                break
    if not metrics:
        raise ValueError(f"netperf results not found in output:\n{output}")
    return metrics


def check_netperf_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse netperf metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_netperf_output(output)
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
            "netperf criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def _configure_host(toolchain: ToolchainEnvironment) -> str:
    machine = toolchain.dump_machine()
    cpu = machine.split("-", 1)[0]
    return f"{cpu}-unknown-linux-gnu"


def build_netperf(context: BuildContext, package: PackageSpec) -> NetperfBuild:
    """Cross-compile netperf and build the host netserver binary."""
    source_dir = context.prepare(package)
    toolchain = context.toolchain
    if toolchain is None:
        raise ValueError("netperf build requires a toolchain environment")
    host_source = context.workdir / "host-src"
    if host_source.exists():
        shutil.rmtree(host_source)
    shutil.copytree(source_dir, host_source)

    context.configure(
        [_CONFIGURE_CFLAGS],
        cwd=source_dir,
        host=_configure_host(toolchain),
    )
    context.make([], cwd=source_dir)
    staged = context.stage_files(
        ["src/netperf"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    run_host_command(["./configure", _CONFIGURE_CFLAGS], cwd=host_source)
    run_host_command(["make"], cwd=host_source)
    host_binary = host_source / "src" / "netserver"
    if not host_binary.is_file():
        raise HostPeerError(
            f"Host netserver binary was not built: {host_binary}"
        )
    return NetperfBuild(
        binary=staged[0],
        host_binary=host_binary,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def netperf_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> NetperfBuild:
    package = fuego_manifest["netperf"]
    context = fuego_build_factory("netperf", toolchain=fuego_toolchain)
    return build_netperf(context, package)


@pytest.fixture(scope="module")
def deployed_netperf(
    netperf_build: NetperfBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.netperf.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/netperf"
    remote_script = f"{remote_dir}/{SCRIPT_NAME}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(netperf_build.binary, remote_binary)
        fuego_deployer.put_file(DATA_DIR / SCRIPT_NAME, remote_script)
        fuego_runner.run_check(
            f"chmod +x {remote_binary} {remote_script}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_netperf(
    deployed_netperf: str,
    netperf_build: NetperfBuild,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego netperf TCP_STREAM and TCP_MAERTS benchmarks."""
    spec = SPECS["default"]
    host_ip = discover_host_ip(fuego_runner)
    with peer_server(
        [str(netperf_build.host_binary), "-D", "-4"],
        ip=host_ip,
        port=12865,
        wait_for_port=True,
    ) as peer:
        result = fuego_runner.run(
            f"sh {SCRIPT_NAME} {host_ip}",
            cwd=deployed_netperf,
            timeout=180.0,
        )
        peer_output = peer.read_output()
    assert result.ok, (
        f"netperf failed: {result.output}\npeer:\n{peer_output}"
    )
    metrics = check_netperf_output(result.output)
    record_property("netperf_host_ip", host_ip)
    record_property("netperf_duration", spec["PERT"])
    for name, value in metrics.items():
        record_property(f"netperf_{name}", value)
