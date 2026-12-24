"""Migrated Fuego Benchmark.IOzone test."""
from __future__ import annotations

import json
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
from fuego.helpers.recipes import build_custom
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_iozone"
CRITERIA_PATH = DATA_DIR / "criteria.json"
SPECS = {
    "default": {
        "MOUNT_BLOCKDEV": "ROOT",
        "MOUNT_POINT": "$BOARD_TESTDIR/work",
        "FILE_SIZE": "2M",
        "TESTS": "-i 0 -i 1 -i 2 -i 6 -i 7 -i 8 -i 9",
    },
}
_IOZONE_FILE_SIZE = "2048"
_IOZONE_RECORD_SIZE = "2048"
_REPORT_METRICS = {
    "Writer report": "2048_Kb_Record_Write.Write",
    "Re-writer report": "2048_Kb_Record_Write.ReWrite",
    "Reader report": "2048_Kb_Record_Read.Read",
    "Re-Reader report": "2048_Kb_Record_Read.ReRead",
    "Random read report": "2048_Kb_Record_Read.Random_read",
    "Random write report": "2048_Kb_Record_Write.Random_write",
    "Fwrite report": "2048_Kb_Record_Write.Fwrite",
    "Re-Fwrite report": "2048_Kb_Record_Write.ReFwrite",
    "Fread report": "2048_Kb_Record_Read.Fread",
    "Re-Fread report": "2048_Kb_Record_Read.ReFread",
}


@dataclass(frozen=True)
class IOzoneBuild:
    """Host build artifacts for the IOzone test."""

    binaries: dict[str, Path]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def iozone_make_target(toolchain: ToolchainEnvironment) -> str:
    """Select the IOzone makefile target for the SDK architecture."""
    arch = (toolchain.get("ARCH") or "").lower()
    if not arch:
        arch = toolchain.dump_machine().lower()
    if "aarch64" in arch or arch == "arm64":
        return "linux-aarch64"
    if arch.startswith("arm"):
        return "linux-arm"
    if arch in {"x86_64", "amd64"}:
        return "linux-AMD64"
    raise ValueError(f"Unsupported IOzone architecture: {arch!r}")


def parse_iozone_output(output: str) -> dict[str, float]:
    """Parse the Fuego IOzone report cells from the Excel report text."""
    lines = output.splitlines()
    metrics: dict[str, float] = {}
    current_metric: str | None = None
    record_sizes: list[str] | None = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue
        title = stripped.strip('"')
        if title in _REPORT_METRICS:
            current_metric = _REPORT_METRICS[title]
            record_sizes = None
            continue
        if current_metric is None:
            continue
        if not stripped.startswith('"'):
            continue
        fields = [field.strip('"') for field in stripped.split()]
        if record_sizes is None:
            if fields and all(field.isdigit() for field in fields):
                record_sizes = fields
            continue
        if not fields or fields[0] != _IOZONE_FILE_SIZE:
            continue
        try:
            column = record_sizes.index(_IOZONE_RECORD_SIZE)
        except ValueError:
            continue
        values = fields[1:]
        if column >= len(values):
            continue
        try:
            score = float(values[column])
        except ValueError:
            continue
        metrics[f"{current_metric}.Score"] = score
        current_metric = None

    missing = [
        f"{metric}.Score"
        for metric in _REPORT_METRICS.values()
        if f"{metric}.Score" not in metrics
    ]
    if missing:
        raise ValueError(
            f"expected IOzone metrics missing: {missing}\n{output}"
        )
    return metrics


def check_iozone_output(
    output: str,
    *,
    criteria: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse IOzone metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_iozone_output(output)
    criteria_document = criteria if criteria is not None else load_criteria()
    criteria_result = evaluate_criteria(criteria_document, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "IOzone criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_iozone(context: BuildContext, package: PackageSpec) -> IOzoneBuild:
    """Cross-compile IOzone, fileop, and pit_server with the SDK toolchain."""
    toolchain = context.toolchain
    if toolchain is None:
        raise ValueError("IOzone build requires a toolchain environment")
    target = iozone_make_target(toolchain)
    command = (
        f'cd src/current && make {target} GCC="$CC" CC="$CC" '
        'AR="$AR" RANLIB="$RANLIB" CXX="$CXX" CPP="$CPP" '
        'CXXCPP="$CXXCPP"'
    )
    build = build_custom(context, package, command=command)
    binaries = {path.name: path for path in build.artifacts}
    return IOzoneBuild(binaries=binaries, source_dir=build.source_dir)


@pytest.fixture(scope="module")
def iozone_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> IOzoneBuild:
    package = fuego_manifest["iozone"]
    context = fuego_build_factory("iozone", toolchain=fuego_toolchain)
    return build_iozone(context, package)


@pytest.fixture(scope="module")
def deployed_iozone(
    iozone_build: IOzoneBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    data_root = resolve_target_data_dir(fuego_runner)
    remote_dir = f"{data_root}/fuego.Benchmark.IOzone.{uuid.uuid4().hex}"
    was_deployed = False
    try:
        fuego_deployer.mkdir(f"{remote_dir}/work")
        for name, binary in iozone_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in iozone_build.binaries
        )
        fuego_runner.run_check(f"chmod +x {remote_binaries}")
        was_deployed = True
        yield remote_dir
    finally:
        if was_deployed:
            fuego_deployer.cleanup(remote_dir)


def test_iozone(
    deployed_iozone: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego IOzone filesystem benchmark on the DUT."""
    spec = SPECS["default"]
    command = (
        f"../iozone -a {spec['TESTS']} -O -R -b results.xls "
        f"-g {spec['FILE_SIZE']}"
    )
    result = fuego_runner.run(
        command,
        cwd=f"{deployed_iozone}/work",
        timeout=600.0,
    )
    assert result.ok, f"IOzone failed: {result.output}"
    metrics = check_iozone_output(result.output)
    record_property("iozone_file_size", spec["FILE_SIZE"])
    for name, value in metrics.items():
        record_property(f"iozone_{name}", value)
