# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.lmbench2 logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_lmbench2 import (
    DATA_DIR,
    check_lmbench2_output,
    load_reference_thresholds,
    parse_lmbench2_output,
)

_SECTIONS = (
    (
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
    (
        "Basic float operations - times in nanoseconds - smaller is better",
        (6, 6, 6, 6),
        (
            "Basic_Float.Add",
            "Basic_Float.Mul",
            "Basic_Float.Div",
            "Basic_Float.Bogo",
        ),
    ),
    (
        "Basic double operations - times in nanoseconds - smaller is better",
        (6, 6, 6, 6),
        (
            "Basic_Double.Add",
            "Basic_Double.Mul",
            "Basic_Double.Div",
            "Basic_Double.Bogo",
        ),
    ),
    (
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
    (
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
    (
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
    (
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
_MEMORY_METRICS = (
    "Memory_Latencies.L1",
    "Memory_Latencies.L2",
    "Memory_Latencies.Main_mem",
    "Memory_Latencies.Rand_mem",
)


def _fmt(value: str, width: int) -> str:
    return value[:width].rjust(width)


def _row(prefix: str, widths: tuple[int, ...], values: list[str]) -> str:
    return prefix + " ".join(
        _fmt(value, width) for value, width in zip(values, widths)
    )


def _output(values: dict[str, str] | None = None) -> str:
    overrides = values or {}
    host = f"{'antelao':<9}"
    system = f"{'Linux 6.1.148':<13}"
    prefix = f"{host} {system} "
    lines = [
        "",
        "                 L M B E N C H  3 . 0   S U M M A R Y",
        "",
        "Basic system parameters",
        "--------------------------------------------------------------",
        "--------- ------------- ----------------------- ---- -----",
        "antelao   Linux 6.1.148                   2400   5    64   1.0 1",
    ]
    for title, widths, metrics in _SECTIONS:
        lines.extend([
            "",
            title,
            "-" * len(title),
            "Host                 OS  header",
            "         second header",
            "--------- ------------- " + " ".join("-" * 5 for _ in widths),
            _row(
                prefix,
                widths,
                [overrides.get(name, "1") for name in metrics],
            ),
        ])
    memory_prefix = f"{host} {system}  {'2400':>4} "
    lines.extend([
        "",
        "Memory latencies in nanoseconds - smaller is better",
        "    (WARNING - may not be correct, check graphs)",
        "------------------------------------------------------------------------------",
        "Host                 OS   Mhz   L1 $   L2 $    Main mem    Rand mem    Guesses",
        "--------- -------------   ---   ----   ----    --------    --------    -------",
        _row(
            memory_prefix,
            (6, 6, 6, 11),
            [overrides.get(name, "1") for name in _MEMORY_METRICS],
        ),
        "aarch64-voyager-linux: lat_mem_rand = 1.000",
    ])
    return "\n".join(lines)


def test_lmbench2_data_assets_present() -> None:
    for name in (
        "bench.h.patch",
        "fix-build-param-quoting.patch",
        "fix-undefined-reference-llseek.patch",
        "lmbench3.config-run.patch",
        "lmbench3.mem64.patch",
        "lmbench.patch",
        "lmbench-tirpc.patch",
        "getsummary-size-anchor.patch",
        "reference.log",
    ):
        assert (DATA_DIR / name).is_file()


def test_lmbench2_parse_and_check() -> None:
    metrics = parse_lmbench2_output(_output())
    thresholds = load_reference_thresholds()
    assert set(thresholds).issubset(metrics)
    assert metrics["Local_Communication_bandwidths.Pipe"] == 1.0
    assert metrics["Memory_Latencies.Rand_mem"] == 1.0
    assert check_lmbench2_output(_output()) == metrics
    scaled = parse_lmbench2_output(
        _output({
            "Basic_Integer.Bit": "0.5K",
            "Local_Communication_latencies.TCP_conn": "133.",
        })
    )
    assert scaled["Basic_Integer.Bit"] == 500.0
    assert scaled["Local_Communication_latencies.TCP_conn"] == 133.0
    with pytest.raises(AssertionError, match="Local_Communication_bandwidths.Pipe"):
        check_lmbench2_output(_output(dict.fromkeys(metrics, "0")))
    with pytest.raises(ValueError, match="found no result values"):
        parse_lmbench2_output("no summary data")
    with pytest.raises(ValueError, match="missing metrics"):
        parse_lmbench2_output(_output().split("Memory latencies")[0])
