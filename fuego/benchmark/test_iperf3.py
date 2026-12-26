# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.iperf3 test."""
from __future__ import annotations

import json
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_iperf3"
CRITERIA_PATH = DATA_DIR / "criteria.json"
SPECS = {
    "default": {
        "CLIENT_PARAMS": "-O 4 -t 64",
        "UDP": False,
    },
    "zerocopy": {
        "CLIENT_PARAMS": "-O 4 -t 64 -Z",
        "UDP": False,
    },
    "udp": {
        "CLIENT_PARAMS": "-t 60 -u -b 400M",
        "UDP": True,
    },
}
_CPU_FIELDS = (
    ("host", "host_total", "total"),
    ("host", "host_system", "system"),
    ("host", "host_user", "user"),
    ("remote", "remote_total", "total"),
    ("remote", "remote_system", "system"),
    ("remote", "remote_user", "user"),
)
_TCP_REQUIRED = {
    "sum.sent.bits_per_second",
    "sum.sent.retransmits",
    "sum.received.bits_per_second",
    *(f"cpu_utilization.{side}.{part}" for side, _key, part in _CPU_FIELDS),
}
_UDP_REQUIRED = {
    "sum.sent.bits_per_second",
    "sum.received.bits_per_second",
    "sum.udp.bits_per_second",
    "sum.udp.jitter_ms",
    *(f"cpu_utilization.{side}.{part}" for side, _key, part in _CPU_FIELDS),
}


@dataclass(frozen=True)
class Iperf3Build:
    """Host and DUT build artifacts for the iperf3 test."""

    binary: Path
    host_binary: Path
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _load_json_output(output: str) -> dict[str, Any]:
    text = output.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError(f"iperf3 JSON output not found:\n{output}") from None
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"invalid iperf3 JSON output: {exc}\n{output}"
            ) from exc
    if not isinstance(data, dict):
        raise TypeError(f"iperf3 JSON output is not an object:\n{output}")
    return data


def parse_iperf3_json(output: str) -> dict[str, float]:
    """Parse the Fuego iperf3 JSON measurements."""
    data = _load_json_output(output)
    end = data.get("end")
    if not isinstance(end, dict):
        raise TypeError(f"iperf3 JSON output lacks 'end':\n{output}")
    metrics: dict[str, float] = {}
    sum_sent = end.get("sum_sent")
    if isinstance(sum_sent, dict):
        if "bits_per_second" in sum_sent:
            metrics["sum.sent.bits_per_second"] = (
                float(sum_sent["bits_per_second"]) / 1_000_000.0
            )
        if "retransmits" in sum_sent:
            metrics["sum.sent.retransmits"] = float(sum_sent["retransmits"])
    sum_received = end.get("sum_received")
    if isinstance(sum_received, dict) and "bits_per_second" in sum_received:
        metrics["sum.received.bits_per_second"] = (
            float(sum_received["bits_per_second"]) / 1_000_000.0
        )
    udp_sum = end.get("sum")
    if isinstance(udp_sum, dict):
        if "bits_per_second" in udp_sum:
            metrics["sum.udp.bits_per_second"] = (
                float(udp_sum["bits_per_second"]) / 1_000_000.0
            )
        if "jitter_ms" in udp_sum:
            metrics["sum.udp.jitter_ms"] = float(udp_sum["jitter_ms"])
    cpu = end.get("cpu_utilization_percent")
    if isinstance(cpu, dict):
        for side, key, part in _CPU_FIELDS:
            if key in cpu:
                metrics[f"cpu_utilization.{side}.{part}"] = float(cpu[key])
    if not metrics:
        raise ValueError(f"iperf3 metrics not found in output:\n{output}")
    return metrics


def check_iperf3_output(
    output: str,
    *,
    udp: bool = False,
    criteria: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse iperf3 metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_iperf3_json(output)
    required = _UDP_REQUIRED if udp else _TCP_REQUIRED
    missing = sorted(name for name in required if name not in metrics)
    if missing:
        raise AssertionError(f"iperf3 metrics missing: {missing}")
    criteria_document = criteria if criteria is not None else load_criteria()
    filtered = {
        "criteria": [
            entry
            for entry in criteria_document.get("criteria", [])
            if entry.get("tguid") in required
        ]
    }
    criteria_result = evaluate_criteria(filtered, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "iperf3 criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def build_iperf3(context: BuildContext, package: PackageSpec) -> Iperf3Build:
    """Cross-compile iperf3 and build its host peer binary."""
    source_dir = context.prepare(package)
    host_source = context.workdir / "host-src"
    if host_source.exists():
        shutil.rmtree(host_source)
    shutil.copytree(source_dir, host_source)

    context.configure(["--disable-shared"], cwd=source_dir)
    context.make([], cwd=source_dir)
    staged = context.stage_files(
        ["src/iperf3"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    run_host_command(["./configure", "--disable-shared"], cwd=host_source)
    run_host_command(["make"], cwd=host_source)
    host_binary = host_source / "src" / "iperf3"
    if not host_binary.is_file():
        raise HostPeerError(f"Host iperf3 binary was not built: {host_binary}")
    return Iperf3Build(
        binary=staged[0],
        host_binary=host_binary,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def iperf3_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Iperf3Build:
    package = fuego_manifest["iperf3"]
    context = fuego_build_factory("iperf3", toolchain=fuego_toolchain)
    return build_iperf3(context, package)


@pytest.fixture(scope="module")
def deployed_iperf3(
    iperf3_build: Iperf3Build,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.iperf3.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/iperf3"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(iperf3_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {remote_binary}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_iperf3(
    spec_name: str,
    spec: dict[str, Any],
    deployed_iperf3: str,
    iperf3_build: Iperf3Build,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run an iperf3 spec against a host peer on the DUT."""
    host_ip = discover_host_ip(fuego_runner)
    with peer_server(
        [str(iperf3_build.host_binary), "-s"],
        ip=host_ip,
        port=5201,
        wait_for_port=True,
    ) as peer:
        result = fuego_runner.run(
            f"./iperf3 -V -c {host_ip} -J --get-server-output "
            f"{spec['CLIENT_PARAMS']}",
            cwd=deployed_iperf3,
            timeout=180.0,
        )
        peer_output = peer.read_output()
    assert result.ok, (
        f"iperf3 {spec_name} failed: {result.output}\npeer:\n{peer_output}"
    )
    metrics = check_iperf3_output(
        result.stdout_text,
        udp=bool(spec["UDP"]),
    )
    record_property("iperf3_spec", spec_name)
    record_property("iperf3_host_ip", host_ip)
    for name, value in metrics.items():
        record_property(f"iperf3_{name}", value)
