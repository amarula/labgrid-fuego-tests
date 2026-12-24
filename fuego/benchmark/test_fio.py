"""Migrated Fuego Benchmark.fio test."""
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
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_fio"
CRITERIA_PATH = DATA_DIR / "criteria.json"
SPECS = {
    "default": {
        "TIMEOUT": "10",
    },
}
RUNTIME_LIBRARIES = ("libaio.so.1",)
_PROFILE_RESULTS = (
    "Read.Seq",
    "Read.Random",
    "Write.Seq",
    "Write.Random",
    "File.Read",
    "File.Write",
)
_RESULT_RE = re.compile(r"( READ:| WRITE:).*bw=.*\(([0-9.]+)([kKM]B/s)\)")
_CONFIGURE_FLAGS = (
    "--disable-native",
    "--disable-numa",
    "--disable-rdma",
    "--disable-rados",
    "--disable-rbd",
    "--disable-http",
    "--disable-gfapi",
    "--disable-libnfs",
    "--disable-pmem",
    "--disable-shm",
    "--disable-xnvme",
    "--disable-isal",
    "--disable-isal64",
    "--disable-libblkio",
    "--disable-libzbc",
    "--disable-tcmalloc",
    "--disable-dfs",
    "--disable-lex",
)


@dataclass(frozen=True)
class FioBuild:
    """Host build artifacts for the fio test."""

    binary: Path
    runtime_libraries: dict[str, Path]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_fio_output(output: str) -> dict[str, float]:
    """Parse the six Fuego fio bandwidth results."""
    matches = _RESULT_RE.findall(output)
    if len(matches) < len(_PROFILE_RESULTS):
        raise ValueError(
            f"expected {len(_PROFILE_RESULTS)} fio READ/WRITE results, "
            f"got {len(matches)}:\n{output}"
        )
    metrics: dict[str, float] = {}
    for name, match in zip(_PROFILE_RESULTS, matches):
        speed = float(match[1])
        units = match[2]
        multiplier = 1024.0 if units.startswith("M") else 1.0
        metrics[f"{name}.speed"] = speed * multiplier
    return metrics


def check_fio_output(
    output: str,
    *,
    criteria: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse fio metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_fio_output(output)
    criteria_document = criteria if criteria is not None else load_criteria()
    criteria_result = evaluate_criteria(criteria_document, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "fio criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def _stage_runtime_libraries(
    context: BuildContext,
    names: tuple[str, ...] = RUNTIME_LIBRARIES,
) -> dict[str, Path]:
    toolchain = context.toolchain
    if toolchain is None:
        return {}
    sysroot = (
        toolchain.get("OECORE_TARGET_SYSROOT")
        or toolchain.get("SDKTARGETSYSROOT")
        or toolchain.get("STAGING_DIR")
    )
    if not sysroot:
        return {}
    sysroot_path = Path(sysroot)
    staged: dict[str, Path] = {}
    for name in names:
        for subdir in ("usr/lib", "lib"):
            relative = f"{subdir}/{name}"
            candidate = sysroot_path / relative
            if candidate.exists():
                paths = context.stage_files(
                    [relative],
                    context.workdir / "runtime",
                    base_dir=sysroot_path,
                )
                staged[name] = paths[0]
                break
    return staged


def build_fio(context: BuildContext, package: PackageSpec) -> FioBuild:
    """Cross-compile fio and stage its runtime libraries."""
    source_dir = context.prepare(package)
    toolchain = context.toolchain
    cc = (
        toolchain.get("CC")
        if toolchain is not None
        else None
    ) or "${CROSS_COMPILE}gcc"
    configure = ["./configure", f"--cc={cc}", *_CONFIGURE_FLAGS]
    context.run(configure, cwd=source_dir)
    context.make([], cwd=source_dir)
    staged = context.stage_files(
        [str(package.metadata.get("artifacts", ["fio"])[0])],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    runtime_libraries = _stage_runtime_libraries(context)
    return FioBuild(
        binary=staged[0],
        runtime_libraries=runtime_libraries,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def fio_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> FioBuild:
    package = fuego_manifest["fio"]
    context = fuego_build_factory("fio", toolchain=fuego_toolchain)
    return build_fio(context, package)


@pytest.fixture(scope="module")
def deployed_fio(
    fio_build: FioBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    data_root = resolve_target_data_dir(fuego_runner)
    remote_dir = f"{data_root}/fuego.Benchmark.fio.{uuid.uuid4().hex}"
    was_deployed = False
    try:
        fuego_deployer.mkdir(f"{remote_dir}/data")
        fuego_deployer.put_file(fio_build.binary, f"{remote_dir}/fio")
        for name, library in fio_build.runtime_libraries.items():
            fuego_deployer.put_file(library, f"{remote_dir}/{name}")
        for name in ("ssd-test.fio", "fsx.fio"):
            fuego_deployer.put_file(
                DATA_DIR / name,
                f"{remote_dir}/{name}",
            )
        data_dir = shlex.quote(f"{remote_dir}/data")
        ssd_path = shlex.quote(f"{remote_dir}/ssd-test.fio")
        fsx_path = shlex.quote(f"{remote_dir}/fsx.fio")
        fio_path = shlex.quote(f"{remote_dir}/fio")
        fuego_runner.run_check(
            f"chmod +x {fio_path} && "
            f"sed -i -e 's/libaio/posixaio/g' -e '/^direct=/d' "
            f"-e 's|/mount-point-of-ssd|{remote_dir}/data|g' "
            f"-e 's/^size=10g/size=90m/' {ssd_path} && "
            f"sed -i -e 's/libaio/posixaio/g' -e '/^direct=/d' "
            f"-e 's/^loops=500000/loops=10000/' {fsx_path} && "
            f"echo 'directory={remote_dir}/data' >> {fsx_path} && "
            f"test -d {data_dir}"
        )
        was_deployed = True
        yield remote_dir
    finally:
        if was_deployed:
            fuego_deployer.cleanup(remote_dir)


def test_fio(
    deployed_fio: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego fio ssd-test and fsx profiles on the DUT."""
    spec = SPECS["default"]
    env = {"LD_LIBRARY_PATH": deployed_fio}
    ssd_result = fuego_runner.run(
        f"./fio ssd-test.fio --timeout={spec['TIMEOUT']}",
        cwd=deployed_fio,
        timeout=120.0,
        env=env,
    )
    assert ssd_result.ok, f"fio ssd-test failed: {ssd_result.output}"
    fsx_result = fuego_runner.run(
        f"./fio fsx.fio --timeout={spec['TIMEOUT']}",
        cwd=deployed_fio,
        timeout=120.0,
        env=env,
    )
    assert fsx_result.ok, f"fio fsx failed: {fsx_result.output}"
    metrics = check_fio_output(
        ssd_result.output + "\n" + fsx_result.output
    )
    record_property("fio_timeout", spec["TIMEOUT"])
    for name, value in metrics.items():
        record_property(f"fio_{name}", value)
