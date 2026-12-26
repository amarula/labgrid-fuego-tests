# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.lmbench2 test."""
from __future__ import annotations

import re
import shlex
import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.target import resolve_target_data_dir
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_lmbench2"
REFERENCE_LOG = DATA_DIR / "reference.log"
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class _SectionSpec:
    title: str
    widths: tuple[int, ...]
    metrics: tuple[str | None, ...]


_SECTION_SPECS = (
    _SectionSpec(
        "Basic integer operations - times in nanoseconds - smaller is better",
        (6, 6, 6, 6, 6),
        (
            "Basic_Integer.Bit",
            "Basic_Integer.Add",
            "Basic_Integer.Mul",
            "Basic_Integer.Div",
            "Basic_Integer.Mod",
        ),
    ),
    _SectionSpec(
        "Basic float operations - times in nanoseconds - smaller is better",
        (6, 6, 6, 6),
        (
            "Basic_Float.Add",
            "Basic_Float.Mul",
            "Basic_Float.Div",
            "Basic_Float.Bogo",
        ),
    ),
    _SectionSpec(
        "Basic double operations - times in nanoseconds - smaller is better",
        (6, 6, 6, 6),
        (
            "Basic_Double.Add",
            "Basic_Double.Mul",
            "Basic_Double.Div",
            "Basic_Double.Bogo",
        ),
    ),
    _SectionSpec(
        "Context switching - times in microseconds - smaller is better",
        (6, 6, 6, 6, 6, 7, 7),
        (
            "Context_switching.2p/0K",
            "Context_switching.2p/16K",
            "Context_switching.2p/64K",
            "Context_switching.8p/16K",
            "Context_switching.8p/64K",
            "Context_switching.16p/16K",
            "Context_switching.16p/64K",
        ),
    ),
    _SectionSpec(
        "*Local* Communication latencies in microseconds - smaller is better",
        (5, 5, 4, 5, 5, 5, 5, 4),
        (
            "Local_Communication_latencies.2p/0K",
            "Local_Communication_latencies.Pipe",
            "Local_Communication_latencies.AF_UNIX",
            "Local_Communication_latencies.UDP",
            None,
            "Local_Communication_latencies.TCP",
            None,
            "Local_Communication_latencies.TCP_conn",
        ),
    ),
    _SectionSpec(
        "File & VM system latencies in microseconds - smaller is better",
        (6, 6, 6, 6, 7, 5, 7, 5),
        (
            "File_&_VM_system_latencies_File_Create.0K",
            "File_&_VM_system_latencies_File_Delete.0K",
            "File_&_VM_system_latencies_File_Create.10K",
            "File_&_VM_system_latencies_File_Delete.10K",
            "File_&_VM_system_latencies_Mmap.Latency",
            "File_&_VM_system_latencies.Prot_Fault",
            "File_&_VM_system_latencies.Page_Fault",
            "File_&_VM_system_latencies.100fd_select",
        ),
    ),
    _SectionSpec(
        "*Local* Communication bandwidths in MB/s - bigger is better",
        (4, 4, 4, 6, 6, 6, 6, 4, 5),
        (
            "Local_Communication_bandwidths.Pipe",
            "Local_Communication_bandwidths.AF_UNIX",
            "Local_Communication_bandwidths.TCP",
            "Local_Communication_bandwidths.File_reread",
            "Local_Communication_bandwidths.Mmap_reread",
            "Local_Communication_bandwidths_Bcopy.libc",
            "Local_Communication_bandwidths_Bcopy.hand",
            "Local_Communication_bandwidths_Mem.read",
            "Local_Communication_bandwidths_Mem.write",
        ),
    ),
)
_DATA_ROW_RE = re.compile(r"^\S+\s+Linux\s")
_MEMORY_TITLE = "Memory latencies in nanoseconds - smaller is better"
_MEMORY_METRICS = (
    ("Memory_Latencies.L1", 30, 36),
    ("Memory_Latencies.L2", 37, 43),
    ("Memory_Latencies.Main_mem", 44, 50),
    ("Memory_Latencies.Rand_mem", 51, 62),
)
_EXPECTED_METRICS = tuple(
    metric
    for spec in _SECTION_SPECS
    for metric in spec.metrics
    if metric is not None
) + tuple(metric for metric, _start, _end in _MEMORY_METRICS)


@dataclass(frozen=True)
class Lmbench2Build:
    """Host build artifacts for lmbench2."""

    scripts: Path
    bin_dir: Path
    runtime_library: Path
    os_str: str
    source_dir: Path


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego lmbench2 reference thresholds."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


_VALUE_RE = re.compile(
    r"((?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)([KMGT]?)\Z"
)
_MULTIPLIERS = {
    "": 1.0,
    "K": 1000.0,
    "M": 1000.0**2,
    "G": 1000.0**3,
    "T": 1000.0**4,
}


def _convert_value(value: str) -> float:
    match = _VALUE_RE.fullmatch(value.strip())
    if match is None:
        raise ValueError(f"invalid lmbench2 numeric value: {value!r}")
    return float(match.group(1)) * _MULTIPLIERS[match.group(2)]


def _fixed_cells(line: str, start: int, widths: tuple[int, ...]) -> list[str]:
    cells: list[str] = []
    offset = start
    for width in widths:
        cells.append(line[offset:offset + width].strip())
        offset += width + 1
    return cells


def parse_lmbench2_output(output: str) -> dict[str, float]:
    """Parse lmbench getsummary tables while preserving Fuego metric names."""
    metrics: dict[str, float] = {}
    current: _SectionSpec | None = None
    memory_section = False
    in_data = False
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r")
        stripped = line.strip()
        if not stripped:
            current = None
            memory_section = False
            in_data = False
            continue
        matched_section = False
        for spec in _SECTION_SPECS:
            if stripped.startswith(spec.title):
                current = spec
                memory_section = False
                in_data = False
                matched_section = True
                break
        if matched_section:
            continue
        if stripped.startswith(_MEMORY_TITLE):
            current = None
            memory_section = True
            in_data = False
            continue
        if stripped.startswith("--------- "):
            if current is not None or memory_section:
                in_data = True
            continue
        if not in_data or _DATA_ROW_RE.match(line) is None:
            continue
        if memory_section:
            for name, start, end in _MEMORY_METRICS:
                cell = line[start:end].strip()
                if not cell or cell.startswith("-"):
                    continue
                metrics[name] = _convert_value(cell)
            continue
        if current is None:
            continue
        cells = _fixed_cells(line, 24, current.widths)
        for name, cell in zip(current.metrics, cells):
            if name is None or not cell or cell.startswith("-"):
                continue
            metrics[name] = _convert_value(cell)
    if not metrics:
        raise ValueError(f"lmbench2 parser found no result values:\n{output}")
    missing = [name for name in _EXPECTED_METRICS if name not in metrics]
    if missing:
        raise ValueError(
            "lmbench2 parser missing metrics: "
            + ", ".join(missing)
            + f"\n{output}"
        )
    return metrics


def check_lmbench2_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse lmbench2 metrics and evaluate Fuego reference thresholds."""
    metrics = parse_lmbench2_output(output)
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
            "lmbench2 criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


def build_lmbench2(context: BuildContext, package: PackageSpec) -> Lmbench2Build:
    """Cross-compile lmbench3 with the migrated Fuego patches."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    toolchain = context.toolchain
    if toolchain is None:
        raise BuildError("lmbench2 build requires a toolchain environment")
    sysroot = (
        toolchain.get("OECORE_TARGET_SYSROOT")
        or toolchain.get("SDKTARGETSYSROOT")
        or toolchain.get("STAGING_DIR")
    )
    if not sysroot:
        raise BuildError("lmbench2 build requires a target sysroot")
    (source_dir / "SCCS").mkdir(exist_ok=True)
    (source_dir / "SCCS" / "s.ChangeSet").touch()
    os_str = toolchain.dump_machine()
    cppflags = f"-I{Path(sysroot) / 'usr' / 'include' / 'tirpc'}"
    context.run(
        f"make OS={shlex.quote(os_str)} CC=\"$CC\" AR=\"$AR\" "
        "RANLIB=\"$RANLIB\" CXX=\"$CXX\" CPP=\"$CPP\" CXXCPP=\"$CXXCPP\" "
        "CFLAGS=\"$CFLAGS -g -O\" CPPFLAGS=\"$CPPFLAGS\"",
        cwd=source_dir,
        env={"CPPFLAGS": cppflags},
    )
    stage_dir = context.workdir / "stage"
    scripts = context.stage_files(
        ["scripts"],
        stage_dir,
        base_dir=source_dir,
    )[0]
    staged_bin = context.stage_files(
        [f"bin/{os_str}"],
        stage_dir,
        base_dir=source_dir,
    )[0]
    bin_dir = stage_dir / "bin" / os_str
    if bin_dir.exists():
        shutil.rmtree(bin_dir)
    bin_dir.parent.mkdir(parents=True, exist_ok=True)
    staged_bin.rename(bin_dir)
    runtime_library = context.stage_files(
        ["usr/lib/libtirpc.so.3"],
        stage_dir,
        base_dir=Path(sysroot),
    )[0]
    return Lmbench2Build(
        scripts=scripts,
        bin_dir=bin_dir,
        runtime_library=runtime_library,
        os_str=os_str,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def lmbench2_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Lmbench2Build:
    package = fuego_manifest["lmbench2"]
    context = fuego_build_factory("lmbench2", toolchain=fuego_toolchain)
    return build_lmbench2(context, package)


@pytest.fixture
def deployed_lmbench2(
    lmbench2_build: Lmbench2Build,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[tuple[str, str]]:
    remote_dir = f"/tmp/fuego.Benchmark.lmbench2.{uuid.uuid4().hex}"
    fs_dir = (
        f"{resolve_target_data_dir(fuego_runner).rstrip('/')}/"
        f"fuego.Benchmark.lmbench2.{uuid.uuid4().hex}"
    )
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.mkdir(f"{remote_dir}/lib")
        fuego_deployer.put_file(
            lmbench2_build.runtime_library,
            f"{remote_dir}/lib/libtirpc.so.3",
        )
        fuego_deployer.put_directory(
            lmbench2_build.scripts,
            f"{remote_dir}/scripts",
        )
        fuego_deployer.put_directory(
            lmbench2_build.bin_dir,
            f"{remote_dir}/bin/{lmbench2_build.os_str}",
        )
        fuego_deployer.mkdir(f"{remote_dir}/results")
        fuego_runner.run_check(
            f"chmod +x scripts/* bin/{lmbench2_build.os_str}/*",
            cwd=remote_dir,
        )
        fuego_runner.run_check(f"mkdir -p {shlex.quote(fs_dir)}")
        yield remote_dir, fs_dir
    finally:
        try:
            fuego_runner.remove(fs_dir)
        finally:
            fuego_deployer.cleanup(remote_dir)


def test_lmbench2(
    deployed_lmbench2: tuple[str, str],
    lmbench2_build: Lmbench2Build,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego lmbench2 suite on the DUT."""
    remote_dir, fs_dir = deployed_lmbench2
    scripts_dir = f"{remote_dir}/scripts"
    os_str = lmbench2_build.os_str
    env = {
        "LD_LIBRARY_PATH": f"{remote_dir}/lib",
        "OUTPUT": "/dev/null",
        "FSDIR": fs_dir,
    }
    config_run = fuego_runner.run(
        f"OS={shlex.quote(os_str)} ./config-run",
        cwd=scripts_dir,
        env=env,
        timeout=300.0,
    )
    assert config_run.ok, f"config-run failed: {config_run.output}"
    results_run = fuego_runner.run(
        f"OS={shlex.quote(os_str)} ./results",
        cwd=scripts_dir,
        env=env,
        timeout=1800.0,
    )
    assert results_run.ok, f"results failed: {results_run.output}"
    summary = fuego_runner.run(
        f"./getsummary ../results/{shlex.quote(os_str)}/*.0",
        cwd=scripts_dir,
        env=env,
        timeout=120.0,
    )
    assert summary.ok, f"getsummary failed: {summary.output}"
    try:
        metrics = check_lmbench2_output(summary.output)
    except (AssertionError, ValueError) as exc:
        raise AssertionError(f"{exc}\nsummary output:\n{summary.output}") from exc
    for name, value in metrics.items():
        record_property(f"lmbench2.{name}", value)
