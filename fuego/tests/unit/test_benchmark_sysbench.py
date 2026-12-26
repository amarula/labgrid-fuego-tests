# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.sysbench logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_sysbench import (
    DATA_DIR,
    parse_sysbench_output,
)


def _output() -> str:
    return (
        "CPU speed:\n"
        "    events per second:  1234.56\n"
        "General statistics:\n"
        "    total time:                          3.2500s\n"
        "    total number of events:              4012\n"
        "Threads fairness:\n"
        "    events (avg/stddev):           1003.0000/1.25\n"
        "    execution time (avg/stddev):   3.2500/0.01\n"
    )


def test_sysbench_data_assets_present() -> None:
    assert (DATA_DIR / "disable_libtool.patch").is_file()
    assert (DATA_DIR / "malloc_cross_compile_fix.patch").is_file()


def test_sysbench_parse_output() -> None:
    metrics = parse_sysbench_output(_output())
    assert metrics["cpu.prime_calculation"] == 3.25
    assert metrics["cpu.thread_fairness"] == 1003.0
    with pytest.raises(ValueError, match="missing total time"):
        parse_sysbench_output("no metrics here")
