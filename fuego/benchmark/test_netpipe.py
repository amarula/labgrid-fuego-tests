# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.netpipe test."""
from __future__ import annotations

import json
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_netpipe"
CRITERIA_PATH = DATA_DIR / "criteria.json"
SPECS = {
    "default": {
        "PERT": "2",
    },
}
_SIZE_LIST = ("1024", "8192", "262144", "4194304")
_NETPIPE_RE = re.compile(
    r"^\s*[\d]{1,3}:\s*([\d]{1,8}) bytes .*? -->\s*([\d.]{1,8}) Mbps",
    re.MULTILINE,
)
_MAKE_COMMAND = 'make CFLAGS="$CFLAGS" LDFLAGS="$LDFLAGS" CC="$CC" LD="$LD"'


@dataclass(frozen=True)
class NetpipeBuild:
    """Host and target build artifacts for the netpipe test."""

    binary: Path
    host_binary: Path
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_netpipe_output(output: str) -> dict[str, float]:
    """Parse the Fuego NetPIPE throughput values by message size."""
    metrics: dict[str, float] = {}
    for size, throughput in _NETPIPE_RE.findall(output):
        if size in _SIZE_LIST:
            metrics[f"default.size-{size}.throughput"] = float(throughput)
    if not metrics:
        raise ValueError(f"NetPIPE throughput rows not found in output:\n{output}")
    return metrics


def check_netpipe_output(
    output: str,
    *,
    criteria: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse NetPIPE metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_netpipe_output(output)
    criteria_document = criteria if criteria is not None else load_criteria()
    entries = criteria_document.get("criteria", [])
    passed = 0
    failed = 0
    for entry in entries:
        if "reference" not in entry:
            continue
        result = evaluate_criteria({"criteria": [entry]}, metrics=metrics)
        if result.passed:
            passed += 1
        else:
            failed += 1
    criteria_result = evaluate_criteria(
        criteria_document,
        metrics=metrics,
        counts={"default": {"pass": passed, "fail": failed}},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "NetPIPE criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def build_netpipe(context: BuildContext, package: PackageSpec) -> NetpipeBuild:
    """Cross-compile NPtcp and build its host peer binary."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    host_source = context.workdir / "host-src"
    if host_source.exists():
        shutil.rmtree(host_source)
    shutil.copytree(source_dir, host_source)

    context.run(_MAKE_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        ["NPtcp"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    run_host_command(["make", "CC=gcc"], cwd=host_source)
    host_binary = host_source / "NPtcp"
    if not host_binary.is_file():
        raise HostPeerError(f"Host NPtcp binary was not built: {host_binary}")
    return NetpipeBuild(
        binary=staged[0],
        host_binary=host_binary,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def netpipe_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> NetpipeBuild:
    package = fuego_manifest["netpipe"]
    context = fuego_build_factory("netpipe", toolchain=fuego_toolchain)
    return build_netpipe(context, package)


@pytest.fixture(scope="module")
def deployed_netpipe(
    netpipe_build: NetpipeBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.netpipe.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/NPtcp"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(netpipe_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {remote_binary}")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_netpipe(
    deployed_netpipe: str,
    netpipe_build: NetpipeBuild,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego NetPIPE TCP throughput benchmark against a host peer."""
    spec = SPECS["default"]
    host_ip = discover_host_ip(fuego_runner)
    perturb = spec["PERT"]
    with peer_server(
        [str(netpipe_build.host_binary), "-p", perturb],
        ip=host_ip,
        wait_for_port=False,
        settle_time=1.0,
    ) as peer:
        result = fuego_runner.run(
            f"./NPtcp -h {host_ip} -p {perturb}",
            cwd=deployed_netpipe,
            timeout=300.0,
        )
        peer_output = peer.read_output()
    assert result.ok, (
        f"NetPIPE failed: {result.output}\npeer:\n{peer_output}"
    )
    metrics = check_netpipe_output(result.output)
    record_property("netpipe_host_ip", host_ip)
    for name, value in metrics.items():
        record_property(f"netpipe_{name}", value)
