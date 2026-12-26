# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.ffsb logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_ffsb import (
    DATA_DIR,
    check_ffsb_output,
    load_criteria,
    parse_ffsb_output,
)

_SAMPLE_OUTPUT = """
             Op Name   Transactions\t Trans/sec\t% Trans\t    % Op Weight\t   Throughput
             =======   ============\t =========\t=======\t    ===========\t   ==========
               create :         1000\t    100.00\t 50.000%\t\t  10.000%\t           NA
                stat :          500\t     50.00\t 25.000%\t\t  10.000%\t           NA
-
100.00 Transactions per Second

Throughput Results
===================
Read Throughput: 12.5MB/sec
Write Throughput: 1.5GB/sec

System Call Latency statistics in millisecs
=====
[   open]\t0.001000\t0.002000\t0.003000\t          10
"""


def test_ffsb_parse_and_check_output() -> None:
    metrics = parse_ffsb_output(_SAMPLE_OUTPUT)
    assert metrics["Main.create.Transactions"] == 1000.0
    assert metrics["Main.create.TPS"] == 100.0
    assert metrics["Main.create.TPercent"] == 50.0
    assert metrics["Main.create.OpWeight"] == 10.0
    assert metrics["Throughput.Read.Throughput"] == 12500.0
    assert metrics["Throughput.Write.Throughput"] == 1500000.0
    assert metrics["Syscall_latency.open.Min"] == 0.001
    assert metrics["Syscall_latency.open.Avg"] == 0.002
    assert metrics["Syscall_latency.open.Max"] == 0.003
    criteria = {
        "criteria": [
            {
                "tguid": "Main.create.Transactions",
                "reference": {"operator": "ge", "value": 1},
            },
            {
                "tguid": "Throughput.Read.Throughput",
                "reference": {"operator": "ge", "value": 1},
            },
        ]
    }
    assert check_ffsb_output(_SAMPLE_OUTPUT, criteria=criteria) == metrics
    assert len(load_criteria()["criteria"]) > 0


def test_ffsb_check_rejects_missing_and_failed_criteria() -> None:
    with pytest.raises(ValueError, match="main results not found"):
        parse_ffsb_output("ffsb failed")
    with pytest.raises(AssertionError, match="ffsb criteria failed"):
        check_ffsb_output(
            _SAMPLE_OUTPUT,
            criteria={
                "criteria": [
                    {
                        "tguid": "Main.create.Transactions",
                        "reference": {"operator": "gt", "value": 1000},
                    }
                ]
            },
        )


def test_ffsb_assets_present() -> None:
    assert (DATA_DIR / "profile_everything").is_file()
    assert (DATA_DIR / "criteria.json").is_file()
