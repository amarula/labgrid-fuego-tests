# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.curl logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_curl import (
    CURL_SCRIPT,
    EXPECTED_CASES,
    check_curl_output,
)


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, 7)
    )


def test_curl_script_matches_fuego_cases() -> None:
    for index in range(1, 7):
        assert f"TEST-{index} OK" in CURL_SCRIPT
        assert f"TEST-{index} FAILED" in CURL_SCRIPT
    assert "www.baidu.com" in CURL_SCRIPT
    assert "http://www.sina.com.cn" in CURL_SCRIPT


def test_curl_check_passes_and_detects_failure() -> None:
    results = check_curl_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test5=FAIL"):
        check_curl_output(
            _passing_output().replace("TEST-5 OK", "TEST-5 FAILED")
        )
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 6))
    with pytest.raises(AssertionError, match="missing=\\['test6'\\]"):
        check_curl_output(missing)
