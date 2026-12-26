# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.bonnie test."""
from __future__ import annotations

import json
import os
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
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_bonnie"
CRITERIA_PATH = DATA_DIR / "criteria.json"
SPECS = {
    "default": {
        "SIZE": "32",
        "RAM": "0",
        "NUM_FILES": "16:0:0:1",
    },
}
_IO_GROUPS = (
    ("Sequential_Output.PerChr", 9),
    ("Sequential_Output.Block", 11),
    ("Sequential_Output.Rewrite", 13),
    ("Sequential_Input.PerChr", 15),
    ("Sequential_Input.Block", 17),
    ("Random.Seeks", 19),
)
_FILE_GROUPS = (
    "Sequential_Create.Create",
    "Sequential_Create.Read",
    "Sequential_Create.Delete",
    "Random_Create.Create",
    "Random_Create.Read",
    "Random_Create.Delete",
)
_MEASURE_NAMES = ("speed", "CPU")
_MIN_PASS_GROUPS = (
    "Sequential_Output.PerChr",
    "Sequential_Input.PerChr",
)


@dataclass(frozen=True)
class BonnieBuild:
    """Host build artifacts for the bonnie test."""

    binary: Path
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _add_metric(
    metrics: dict[str, float],
    group: str,
    measure: str,
    value: str,
) -> None:
    value = value.strip()
    if not value or "+" in value:
        return
    try:
        metrics[f"{group}.{measure}"] = float(value)
    except ValueError:
        return


def parse_bonnie_output(output: str) -> dict[str, float]:
    """Parse the latest bonnie++ CSV result line into Fuego metrics."""
    lines = [line for line in output.splitlines() if line.strip()]
    if not lines:
        raise ValueError("bonnie++ produced no output")
    fields = lines[-1].split(",")
    if len(fields) < 44:
        raise ValueError(
            f"bonnie++ CSV line has too few fields ({len(fields)}): "
            f"{lines[-1]}"
        )
    if not fields[0].replace(".", "").isdigit():
        raise ValueError(f"last bonnie++ line is not CSV: {lines[-1]}")
    metrics: dict[str, float] = {}
    for group, offset in _IO_GROUPS:
        for index, measure in enumerate(_MEASURE_NAMES):
            _add_metric(metrics, group, measure, fields[offset + index])
    file_fields = fields[-24:-12]
    for index, group in enumerate(_FILE_GROUPS):
        offset = index * 2
        for measure_index, measure in enumerate(_MEASURE_NAMES):
            _add_metric(
                metrics,
                group,
                measure,
                file_fields[offset + measure_index],
            )
    return metrics


def check_bonnie_output(
    output: str,
    *,
    criteria: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Parse bonnie++ metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_bonnie_output(output)
    criteria_document = criteria if criteria is not None else load_criteria()
    counts = {
        group: {
            "pass": 1
            if any(
                f"{group}.{measure}" in metrics
                for measure in _MEASURE_NAMES
            )
            else 0
        }
        for group in _MIN_PASS_GROUPS
    }
    criteria_result = evaluate_criteria(
        criteria_document,
        metrics=metrics,
        counts=counts,
    )
    if not criteria_result.passed:
        raise AssertionError(
            "bonnie criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def build_bonnie(context: BuildContext, package: PackageSpec) -> BonnieBuild:
    """Cross-compile bonnie++ and return the staged binary."""
    build = build_autotools(
        context,
        package,
        patch_root=DATA_DIR,
        make_targets=("bonnie++",),
    )
    return BonnieBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def bonnie_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> BonnieBuild:
    package = fuego_manifest["bonnie"]
    context = fuego_build_factory("bonnie", toolchain=fuego_toolchain)
    return build_bonnie(context, package)


@pytest.fixture(scope="module")
def deployed_bonnie(
    bonnie_build: BonnieBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    data_root = resolve_target_data_dir(fuego_runner)
    remote_dir = f"{data_root}/fuego.Benchmark.bonnie.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(f"{remote_dir}/data")
        fuego_deployer.put_file(
            bonnie_build.binary,
            f"{remote_dir}/bonnie++",
        )
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_dir + '/bonnie++')}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_bonnie(
    deployed_bonnie: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego bonnie++ default benchmark on the DUT."""
    spec = SPECS["default"]
    machine = (
        os.environ.get("FUEGO_PLACE")
        or os.environ.get("labgridPlace")
        or "fuego"
    )
    result = fuego_runner.run(
        f"./bonnie++ -d {shlex.quote(deployed_bonnie + '/data')} "
        f"-u 0:0 -s {spec['SIZE']} -r {spec['RAM']} "
        f"-n {spec['NUM_FILES']} -m {shlex.quote(machine)}",
        cwd=deployed_bonnie,
        timeout=300.0,
    )
    assert result.ok, f"bonnie++ failed: {result.output}"
    metrics = check_bonnie_output(result.stdout_text)
    record_property("bonnie_size", spec["SIZE"])
    record_property("bonnie_ram", spec["RAM"])
    for name, value in metrics.items():
        record_property(f"bonnie_{name}", value)
