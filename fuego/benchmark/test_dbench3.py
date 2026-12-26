# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.dbench3 test."""
from __future__ import annotations

import os
import re
import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_dbench3"
_DBENCH_RE = re.compile(
    r"^Throughput\s+([0-9]+(?:\.[0-9]+)?)\s+MB/sec\b.*$",
    re.MULTILINE,
)
SPECS = {
    "default": {"mode": "data", "subdir": "", "timelimit": "10", "nprocs": "2"},
    "testdir": {"mode": "data", "subdir": "work", "timelimit": "10", "nprocs": "2"},
    "sata": {"mode": "device", "device": "sata", "timelimit": "10", "nprocs": "2"},
    "mmc": {"mode": "device", "device": "mmc", "timelimit": "10", "nprocs": "2"},
    "usb": {"mode": "device", "device": "usb", "timelimit": "10", "nprocs": "2"},
}
_DEVICE_ENV = {
    "sata": ("FUEGO_DBENCH3_SATA_DEV", "FUEGO_DBENCH3_SATA_MP"),
    "mmc": ("FUEGO_DBENCH3_MMC_DEV", "FUEGO_DBENCH3_MMC_MP"),
    "usb": ("FUEGO_DBENCH3_USB_DEV", "FUEGO_DBENCH3_USB_MP"),
}


@dataclass(frozen=True)
class Dbench3Build:
    """Host build artifacts for dbench3."""

    binary: Path
    client: Path
    source_dir: Path


def parse_dbench3_output(output: str) -> float:
    """Parse dbench throughput in MB/sec."""
    match = _DBENCH_RE.search(output)
    if match is None:
        raise ValueError(f"dbench throughput not found in output:\n{output}")
    return float(match.group(1))


def build_dbench3(context: BuildContext, package: PackageSpec) -> Dbench3Build:
    """Cross-compile dbench with the migrated startup patch."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    context.configure([], cwd=source_dir)
    context.make([], cwd=source_dir)
    staged = context.stage_files(
        ["dbench", "client.txt"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    by_name = {path.name: path for path in staged}
    return Dbench3Build(
        binary=by_name["dbench"],
        client=by_name["client.txt"],
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def dbench3_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Dbench3Build:
    package = fuego_manifest["dbench3"]
    context = fuego_build_factory("dbench3", toolchain=fuego_toolchain)
    return build_dbench3(context, package)


@pytest.fixture
def dbench3_deployed(
    dbench3_build: Dbench3Build,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.dbench3.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            dbench3_build.binary,
            f"{remote_dir}/dbench",
        )
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_dir + '/dbench')}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_dbench3(
    spec_name: str,
    spec: dict[str, str],
    dbench3_build: Dbench3Build,
    dbench3_deployed: str,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the selected Fuego dbench3 spec on the DUT."""
    mounted_mount = None
    if spec["mode"] == "device":
        device_name = spec["device"]
        dev_env, mp_env = _DEVICE_ENV[device_name]
        device = os.environ.get(dev_env)
        mount_point = os.environ.get(mp_env)
        if not device or not mount_point:
            pytest.skip(
                f"set {dev_env} and {mp_env} to run the {spec_name} spec"
            )
        if device != "ROOT":
            fuego_runner.run(
                f"umount -f {shlex.quote(device)} >/dev/null 2>&1 || true"
            )
            fuego_runner.run_check(
                f"mount {shlex.quote(device)} {shlex.quote(mount_point)}"
            )
            mounted_mount = mount_point
        work_dir = (
            f"{mount_point.rstrip('/')}/fuego.dbench3.{uuid.uuid4().hex}"
        )
    else:
        base = resolve_target_data_dir(fuego_runner).rstrip("/")
        subdir = spec["subdir"]
        prefix = f"{subdir}/" if subdir else ""
        work_dir = f"{base}/{prefix}fuego.dbench3.{uuid.uuid4().hex}"
    try:
        fuego_runner.run_check(f"mkdir -p {shlex.quote(work_dir)}")
        fuego_deployer.put_file(
            dbench3_build.client,
            f"{work_dir}/client.txt",
        )
        result = fuego_runner.run(
            f"./dbench -t {spec['timelimit']} "
            f"-D {shlex.quote(work_dir)} "
            f"-c {shlex.quote(work_dir + '/client.txt')} "
            f"{spec['nprocs']}",
            cwd=dbench3_deployed,
            timeout=120.0,
        )
    finally:
        try:
            fuego_runner.remove(work_dir)
        finally:
            if mounted_mount is not None:
                fuego_runner.run(
                    f"umount {shlex.quote(mounted_mount)} "
                    ">/dev/null 2>&1 || true"
                )
    assert result.ok, f"dbench failed: {result.output}"
    throughput = parse_dbench3_output(result.output)
    record_property("dbench3_spec", spec_name)
    record_property("dbench3_throughput", throughput)
