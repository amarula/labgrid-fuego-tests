# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.libogg logic."""
from __future__ import annotations

import json

import pytest

from fuego.functional.test_libogg import (
    DATA_DIR,
    TEST_NAMES,
    load_criteria,
)
from fuego.helpers.results import check_status_results

_PASSING_OUTPUT = "TEST-1 OK\nTEST-2 OK\n"


def test_libogg_data_and_criteria() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    assert (DATA_DIR / "1.wav").is_file()
    assert (DATA_DIR / "speex-device.sh").is_file()
    status, result = check_status_results(
        _PASSING_OUTPUT,
        criteria,
        expected_cases=TEST_NAMES,
    )
    assert status.passed == 2
    assert result.passed


def test_libogg_check_detects_failure() -> None:
    with pytest.raises(AssertionError, match="Fuego criteria failed"):
        check_status_results(
            _PASSING_OUTPUT.replace("TEST-2 OK", "TEST-2 FAILED"),
            load_criteria(),
            expected_cases=TEST_NAMES,
        )
