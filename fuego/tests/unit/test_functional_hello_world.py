# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.hello_world logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_hello_world import (
    SPECS,
    check_hello_result,
    parse_hello_result,
)

_SUCCEEDING_OUTPUT = (
    "Hello World!\n\n"
    "This is a test program, to demonstrate test success and failure\n"
    "Test result: SUCCESS\n"
)
_FAILING_OUTPUT = _SUCCEEDING_OUTPUT.replace("SUCCESS", "FAIL")


def test_hello_world_specs_match_fuego() -> None:
    assert SPECS == {
        "default": {"args": "", "expected": "SUCCESS"},
        "hello-fail": {"args": "-f", "expected": "FAIL"},
        "hello-random": {"args": "-r", "expected": None},
    }


def test_hello_world_parse_and_check_result() -> None:
    assert parse_hello_result(_SUCCEEDING_OUTPUT) == "SUCCESS"
    assert parse_hello_result(_FAILING_OUTPUT) == "FAIL"
    assert check_hello_result(_SUCCEEDING_OUTPUT, "SUCCESS") == "SUCCESS"
    assert check_hello_result(_FAILING_OUTPUT, "FAIL") == "FAIL"
    assert check_hello_result(_FAILING_OUTPUT, None) == "FAIL"


def test_hello_world_check_rejects_mismatch_and_missing_result() -> None:
    with pytest.raises(AssertionError, match="expected hello result SUCCESS"):
        check_hello_result(_FAILING_OUTPUT, "SUCCESS")
    with pytest.raises(ValueError, match="result not found"):
        parse_hello_result("Hello World!\n")
