# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.dbench3 logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_dbench3 import (
    DATA_DIR,
    SPECS,
    parse_dbench3_output,
)


def test_dbench3_data_assets_present() -> None:
    assert (DATA_DIR / "dbench_startup.patch").is_file()
    assert set(SPECS) == {"default", "testdir", "sata", "mmc", "usb"}


def test_dbench3_parse_output() -> None:
    output = "Throughput 123.45 MB/sec  2 procs\n"
    assert parse_dbench3_output(output) == 123.45
    with pytest.raises(ValueError, match="throughput not found"):
        parse_dbench3_output("no dbench result here")
