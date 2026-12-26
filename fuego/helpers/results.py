# SPDX-License-Identifier: Apache-2.0
"""Shared parsing and criteria helpers for Fuego test results."""
from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fuego.helpers.criteria import CriteriaResult, evaluate_criteria

DEFAULT_STATUS_PATTERN = r"^TEST-(\d+) (.*)$"


@dataclass(frozen=True)
class StatusResults:
    """Parsed ``PASS``/``FAIL`` status for each Fuego test case."""

    cases: Mapping[str, str]

    @property
    def passed(self) -> int:
        return sum(1 for status in self.cases.values() if status == "PASS")

    @property
    def failed(self) -> int:
        return sum(1 for status in self.cases.values() if status != "PASS")

    @property
    def total(self) -> int:
        return len(self.cases)

    @property
    def failing_cases(self) -> dict[str, str]:
        return {
            name: status
            for name, status in self.cases.items()
            if status != "PASS"
        }


def parse_status_results(
    output: str,
    *,
    pattern: str = DEFAULT_STATUS_PATTERN,
    case_prefix: str = "test",
    ok_token: str = "OK",
    flags: int = re.MULTILINE,
) -> StatusResults:
    """Parse status lines into a mapping of case names to PASS/FAIL."""
    regex = re.compile(pattern, flags)
    cases: dict[str, str] = {}
    for match in regex.finditer(output):
        if match.lastindex is None or match.lastindex < 2:
            raise ValueError(
                f"Status pattern must contain at least two groups: {pattern!r}"
            )
        case_name = f"{case_prefix}{match.group(1)}"
        status = "PASS" if match.group(2).strip() == ok_token else "FAIL"
        cases[case_name] = status
    return StatusResults(cases=cases)


def validate_expected_cases(
    results: StatusResults,
    expected_cases: Sequence[str],
) -> None:
    """Raise ``AssertionError`` if cases are missing or unexpected."""
    missing = [name for name in expected_cases if name not in results.cases]
    unexpected = sorted(set(results.cases) - set(expected_cases))
    if missing or unexpected:
        raise AssertionError(
            f"Unexpected test cases: missing={missing}, unexpected={unexpected}"
        )


def check_status_results(
    output: str,
    criteria_document: Mapping[str, Any] | list[Mapping[str, Any]],
    *,
    expected_cases: Sequence[str] | None = None,
    tguid: str = "default",
    pattern: str = DEFAULT_STATUS_PATTERN,
    case_prefix: str = "test",
    ok_token: str = "OK",
) -> tuple[StatusResults, CriteriaResult]:
    """Parse test statuses, validate cases, and evaluate Fuego criteria."""
    results = parse_status_results(
        output,
        pattern=pattern,
        case_prefix=case_prefix,
        ok_token=ok_token,
    )
    if expected_cases is not None:
        validate_expected_cases(results, expected_cases)
    criteria_result = evaluate_criteria(
        criteria_document,
        counts={tguid: {"pass": results.passed, "fail": results.failed}},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "Fuego criteria failed: " + "; ".join(criteria_result.failures)
        )
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"Test cases failed: {details}")
    return results, criteria_result


def record_status_properties(
    record_property: Callable[[str, object], None],
    results: StatusResults,
    *,
    prefix: str,
) -> None:
    """Record per-case and summary statuses as pytest properties."""
    for name, status in results.cases.items():
        record_property(f"{prefix}_{name}", status)
    record_property(f"{prefix}_passed", results.passed)
    record_property(f"{prefix}_failed", results.failed)
