# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.dd logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_dd import check_dd_output, parse_dd_output

_SAMPLE_OUTPUT = """
1024000+0 records in
1024000+0 records out
1024000000 bytes (1.0 GB, 0.95 GiB) copied, 12.3456 s, 83.0 MB/s

real\t0m12.345s
user\t0m0.123s
sys\t0m2.345s
"""


def test_dd_parse_and_check_output() -> None:
    metrics = parse_dd_output(_SAMPLE_OUTPUT)
    assert metrics == {"dd_1G.time": 12.345}
    assert check_dd_output(_SAMPLE_OUTPUT) == metrics
    minutes_output = "real\t1m2.500s\n"
    assert parse_dd_output(minutes_output) == {"dd_1G.time": 62.5}


def test_dd_check_rejects_missing_and_slow_output() -> None:
    with pytest.raises(ValueError, match="dd timing not found"):
        parse_dd_output("dd failed")
    with pytest.raises(AssertionError, match="dd criteria failed"):
        check_dd_output("real\t1m0.000s\n")
