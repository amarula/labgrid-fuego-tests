# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.aim7 logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_aim7 import (
    DATA_DIR,
    check_aim7_output,
    load_reference_thresholds,
    parse_aim7_output,
)


def _output(short: float = 123.45, utime: float = 678.90) -> str:
    return (
        "Some preamble\n"
        f"Max Jobs per Minute {short}\n"
        "Some middle output\n"
        f"Max Jobs per Minute {utime}\n"
    )


def test_aim7_data_assets_present() -> None:
    assert (DATA_DIR / "nsig-remove-printf.patch").is_file()
    thresholds = load_reference_thresholds()
    assert thresholds == {"short": ("ge", 1.0), "utime": ("ge", 1.0)}


def test_aim7_parse_and_check() -> None:
    assert parse_aim7_output(_output()) == {
        "short": 123.45,
        "utime": 678.90,
    }
    assert check_aim7_output(_output()) == {
        "short": 123.45,
        "utime": 678.90,
    }
    with pytest.raises(ValueError, match="did not contain both"):
        parse_aim7_output("Max Jobs per Minute 12.34\n")
    with pytest.raises(AssertionError, match="short"):
        check_aim7_output(_output(short=0.5, utime=2.0))
