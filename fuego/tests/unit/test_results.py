# SPDX-License-Identifier: Apache-2.0
"""Unit tests for shared Fuego test-result helpers."""
from __future__ import annotations

import pytest

from fuego.helpers.results import (
    StatusResults,
    check_status_results,
    parse_status_results,
    record_status_properties,
    validate_expected_cases,
)

_CRITERIA = {
    "criteria": [
        {"tguid": "default", "min_pass": 3},
    ]
}
_OUTPUT = "some log\nTEST-1 OK\nTEST-2 OK\nTEST-3 OK"


def test_parse_status_results() -> None:
    results = parse_status_results(_OUTPUT)
    assert results.cases == {
        "test1": "PASS",
        "test2": "PASS",
        "test3": "PASS",
    }
    assert results.total == 3
    assert results.passed == 3
    assert results.failed == 0
    assert results.failing_cases == {}


def test_parse_status_results_custom_pattern() -> None:
    results = parse_status_results(
        "RESULT: alpha PASS\nRESULT: beta FAIL\n",
        pattern=r"^RESULT: (\w+) (\w+)$",
        case_prefix="case_",
        ok_token="PASS",
    )
    assert results.cases == {"case_alpha": "PASS", "case_beta": "FAIL"}
    assert results.passed == 1
    assert results.failed == 1
    assert results.failing_cases == {"case_beta": "FAIL"}


def test_parse_status_results_requires_groups() -> None:
    with pytest.raises(ValueError, match="at least two groups"):
        parse_status_results("TEST-1 OK", pattern=r"^TEST-\d+ OK$")


def test_check_status_results_passes() -> None:
    results, criteria = check_status_results(
        _OUTPUT,
        _CRITERIA,
        expected_cases=("test1", "test2", "test3"),
    )
    assert results.passed == 3
    assert criteria.passed
    assert criteria.checked == 1


def test_check_status_results_rejects_criteria_failure_and_failing_case() -> None:
    failing = "TEST-1 OK\nTEST-2 FAIL\nTEST-3 OK\n"
    with pytest.raises(AssertionError, match="Fuego criteria failed"):
        check_status_results(failing, _CRITERIA)

    permissive = {
        "criteria": [
            {"tguid": "default", "min_pass": 1, "max_fail": 1},
        ]
    }
    with pytest.raises(AssertionError, match="Test cases failed: test2=FAIL"):
        check_status_results(failing, permissive)


def test_validate_expected_cases() -> None:
    results = StatusResults(cases={"test1": "PASS"})
    validate_expected_cases(results, ("test1",))
    with pytest.raises(AssertionError, match="missing=\\['test2'\\]"):
        validate_expected_cases(results, ("test1", "test2"))
    with pytest.raises(AssertionError, match="unexpected=\\['test3'\\]"):
        validate_expected_cases(
            StatusResults(cases={"test1": "PASS", "test3": "PASS"}),
            ("test1",),
        )


def test_record_status_properties() -> None:
    properties: list[tuple[str, object]] = []
    results = parse_status_results(_OUTPUT)
    record_status_properties(
        lambda key, value: properties.append((key, value)),
        results,
        prefix="demo",
    )
    assert ("demo_test1", "PASS") in properties
    assert ("demo_passed", 3) in properties
    assert ("demo_failed", 0) in properties
