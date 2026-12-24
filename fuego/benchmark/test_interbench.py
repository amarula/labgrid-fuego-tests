"""Migrated Fuego Benchmark.Interbench test."""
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
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_custom
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_interbench"
REFERENCE_LOG = DATA_DIR / "reference.log"
SPECS = {
    "default": {
        "MOUNT_BLOCKDEV": "ROOT",
        "MOUNT_POINT": "$BOARD_TESTDIR/work",
        "EXTRA_ARGS": "",
    },
}
_MAKE_COMMAND = (
    'make CC="$CC" CFLAGS="$CFLAGS" '
    'LDFLAGS="$LDFLAGS" LDLIBS="-lrt -lm -pthread"'
)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_GROUP_RE = re.compile(r"^--- Benchmarking simulated cpu of ([A-Za-z]+)\b")
_ROW_RE = re.compile(
    r"^(?P<load>[A-Za-z]+)\s+(?P<avg>[0-9.]+)\s+\+/-\s+"
    r"(?P<sd>[0-9.]+)\s+(?P<max>[0-9.]+)(?:\s+.*)?$"
)


@dataclass(frozen=True)
class InterbenchBuild:
    """Host build artifacts for the interbench test."""

    binary: Path
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for the interbench metrics."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def interbench_command(
    spec: dict[str, str],
    *,
    ram_kb: str | None = None,
) -> str:
    """Compose the Fuego interbench command line."""
    command = "../interbench -L 1"
    if ram_kb:
        command += f" -M {ram_kb}"
    extra_args = spec.get("EXTRA_ARGS", "").strip()
    if extra_args:
        command += f" {extra_args}"
    return command


def optional_ram_kb() -> str | None:
    """Return the optional simulated RAM size override for the DUT."""
    value = os.environ.get("FUEGO_INTERBENCH_RAM_KB")
    if value is None or not value.strip():
        return None
    value = value.strip()
    if not value.isdigit() or int(value) <= 0:
        raise ValueError(
            f"FUEGO_INTERBENCH_RAM_KB must be a positive integer, got {value!r}"
        )
    return value


def parse_interbench_output(output: str) -> dict[str, float]:
    """Parse the maximum latency for each interbench group/load row."""
    metrics: dict[str, float] = {}
    current_group: str | None = None
    for line in output.splitlines():
        stripped = line.strip()
        group_match = _GROUP_RE.match(stripped)
        if group_match is not None:
            current_group = group_match.group(1)
            continue
        if current_group is None:
            continue
        row_match = _ROW_RE.match(stripped)
        if row_match is None:
            continue
        load = row_match.group("load")
        if load == current_group:
            continue
        metrics[f"{current_group}.{load}"] = float(row_match.group("max"))
    if not metrics:
        raise ValueError(f"interbench latency rows not found in output:\n{output}")
    return metrics


def check_interbench_output(
    output: str,
    *,
    reference_path: str | Path = REFERENCE_LOG,
) -> dict[str, float]:
    """Parse interbench max latencies and evaluate the migrated criteria."""
    metrics = parse_interbench_output(output)
    thresholds = load_reference_thresholds(reference_path)
    criteria = {
        "criteria": [
            {
                "tguid": name,
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in thresholds.items()
        ]
    }
    criteria_result = evaluate_criteria(criteria, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "interbench criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def build_interbench(context: BuildContext, package: PackageSpec) -> InterbenchBuild:
    """Cross-compile interbench with the migrated Fuego source patch."""
    build = build_custom(
        context,
        package,
        command=_MAKE_COMMAND,
        patch_root=DATA_DIR,
    )
    return InterbenchBuild(binary=build.artifacts[0], source_dir=build.source_dir)


@pytest.fixture(scope="module")
def interbench_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> InterbenchBuild:
    package = fuego_manifest["interbench"]
    context = fuego_build_factory("interbench", toolchain=fuego_toolchain)
    return build_interbench(context, package)


@pytest.fixture(scope="module")
def deployed_interbench(
    interbench_build: InterbenchBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    data_root = resolve_target_data_dir(fuego_runner)
    remote_dir = f"{data_root}/fuego.Benchmark.Interbench.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/interbench"
    was_deployed = False
    try:
        fuego_deployer.mkdir(f"{remote_dir}/work")
        fuego_deployer.put_file(interbench_build.binary, remote_binary)
        fuego_runner.run_check(f"chmod +x {shlex.quote(remote_binary)}")
        was_deployed = True
        yield remote_dir
    finally:
        if was_deployed:
            fuego_deployer.cleanup(remote_dir)


def test_interbench(
    deployed_interbench: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego interbench interactivity benchmark on the DUT."""
    spec = SPECS["default"]
    command = interbench_command(spec, ram_kb=optional_ram_kb())
    result = fuego_runner.run(
        command,
        cwd=f"{deployed_interbench}/work",
        timeout=3000.0,
    )
    assert result.ok, f"interbench failed: {result.output}"
    metrics = check_interbench_output(result.output)
    record_property("interbench_command", command)
    for name, value in metrics.items():
        record_property(f"interbench_{name}", value)
