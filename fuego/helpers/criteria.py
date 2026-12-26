# SPDX-License-Identifier: Apache-2.0
"""Evaluate Fuego criteria documents inside pytest-based tests."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class CriteriaError(ValueError):
    """Raised for malformed or unsupported criteria."""


@dataclass(frozen=True)
class CriteriaResult:
    """Outcome of evaluating a criteria document."""

    passed: bool
    failures: tuple[str, ...] = ()
    checked: int = 0

    def __bool__(self) -> bool:
        return self.passed


_OPERATORS = {
    "gt": lambda left, right: left > right,
    "ge": lambda left, right: left >= right,
    "gte": lambda left, right: left >= right,
    "lt": lambda left, right: left < right,
    "le": lambda left, right: left <= right,
    "lte": lambda left, right: left <= right,
    "eq": lambda left, right: left == right,
    "ne": lambda left, right: left != right,
}

_KNOWN_CRITERION_KEYS = {
    "tguid",
    "reference",
    "min_pass",
    "max_fail",
    "must_pass_list",
    "fail_ok_list",
    "comment",
}


def _lookup_metric(metrics: Mapping[str, Any] | None, tguid: str) -> float | None:
    if not metrics or tguid not in metrics:
        return None
    value = metrics[tguid]
    if isinstance(value, (list, tuple)):
        if not value:
            return None
        value = value[0]
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _status_is_pass(status: Any) -> bool:
    if isinstance(status, bool):
        return status
    if isinstance(status, str):
        return status.strip().upper() in {"PASS", "PASSED", "OK", "SUCCESS"}
    return False


def _status_is_fail(status: Any) -> bool:
    if isinstance(status, bool):
        return not status
    if isinstance(status, str):
        return status.strip().upper() in {"FAIL", "FAILED", "ERROR", "ERR"}
    return False


def _case_map(cases: Mapping[str, Any] | None, tguid: str) -> Mapping[str, Any]:
    if not cases:
        return {}
    value = cases.get(tguid)
    if isinstance(value, Mapping):
        return value
    if value is None:
        return cases
    return {tguid: value}


def _counts_for(counts: Mapping[str, Any] | None, tguid: str) -> Mapping[str, int]:
    if not counts:
        return {}
    value = counts.get(tguid)
    if isinstance(value, Mapping):
        return value
    if isinstance(value, int):
        return {"pass": value}
    return {}


def _evaluate_reference(criterion: Mapping[str, Any], metrics: Mapping[str, Any] | None) -> tuple[bool, str | None]:
    tguid = criterion.get("tguid")
    if not isinstance(tguid, str) or not tguid:
        raise CriteriaError("Criteria entry with 'reference' requires a non-empty 'tguid'")
    reference = criterion["reference"]
    if not isinstance(reference, Mapping) or "value" not in reference:
        raise CriteriaError(f"Criterion {tguid!r}: reference requires 'value'")
    operator = str(reference.get("operator", "ge"))
    if operator not in _OPERATORS:
        raise CriteriaError(f"Criterion {tguid!r}: unsupported operator {operator!r}")
    expected = float(reference["value"])
    actual = _lookup_metric(metrics, tguid)
    if actual is None:
        return False, f"{tguid}: metric missing while checking {operator} {expected}"
    if not _OPERATORS[operator](actual, expected):
        return False, f"{tguid}: got {actual}, expected {operator} {expected}"
    return True, None


def _evaluate_counts(criterion: Mapping[str, Any], counts: Mapping[str, Any] | None) -> tuple[bool, str | None, int]:
    tguid = criterion.get("tguid")
    if not isinstance(tguid, str) or not tguid:
        raise CriteriaError("Count criterion requires a non-empty 'tguid'")
    values = _counts_for(counts, tguid)
    failures = []
    checked = 0
    if "min_pass" in criterion:
        checked += 1
        min_pass = int(criterion["min_pass"])
        passed = int(values.get("pass", values.get("passed", 0)))
        if passed < min_pass:
            failures.append(f"{tguid}: pass count {passed} < min_pass {min_pass}")
    if "max_fail" in criterion:
        checked += 1
        max_fail = int(criterion["max_fail"])
        failed = int(values.get("fail", values.get("failed", 0)))
        if failed > max_fail:
            failures.append(f"{tguid}: fail count {failed} > max_fail {max_fail}")
    return (not failures, "; ".join(failures) or None, checked)


def _evaluate_cases(criterion: Mapping[str, Any], cases: Mapping[str, Any] | None) -> tuple[bool, str | None, int]:
    tguid = criterion.get("tguid")
    if not isinstance(tguid, str) or not tguid:
        raise CriteriaError("Case criterion requires a non-empty 'tguid'")
    mapping = _case_map(cases, tguid)
    failures = []
    checked = 0
    if "fail_ok_list" in criterion:
        checked += 1
        fail_ok = set(criterion["fail_ok_list"])
        for name, status in mapping.items():
            if _status_is_fail(status) and name not in fail_ok:
                failures.append(f"{tguid}: case {name!r} failed and is not in fail_ok_list")
    if "must_pass_list" in criterion:
        checked += 1
        for name in criterion["must_pass_list"]:
            if name not in mapping:
                failures.append(f"{tguid}: required case {name!r} missing")
            elif not _status_is_pass(mapping[name]):
                failures.append(f"{tguid}: required case {name!r} did not pass (status {mapping[name]!r})")
    return (not failures, "; ".join(failures) or None, checked)


def evaluate_criterion(
    criterion: Mapping[str, Any],
    *,
    metrics: Mapping[str, Any] | None = None,
    counts: Mapping[str, Any] | None = None,
    cases: Mapping[str, Any] | None = None,
) -> tuple[bool, str | None, int]:
    """Evaluate one criterion entry and return ``(passed, failure, checked)``."""
    if not isinstance(criterion, Mapping):
        raise CriteriaError(f"Criteria entry must be a mapping, got {criterion!r}")
    unknown = set(criterion) - _KNOWN_CRITERION_KEYS
    if unknown:
        raise CriteriaError(f"Criterion {criterion.get('tguid')!r}: unsupported keys {sorted(unknown)}")

    checked = 0
    failures: list[str] = []
    if "reference" in criterion:
        passed, failure = _evaluate_reference(criterion, metrics)
        checked += 1
        if not passed and failure:
            failures.append(failure)
    if "min_pass" in criterion or "max_fail" in criterion:
        passed, failure, count = _evaluate_counts(criterion, counts)
        checked += count
        if not passed and failure:
            failures.append(failure)
    if "must_pass_list" in criterion or "fail_ok_list" in criterion:
        passed, failure, count = _evaluate_cases(criterion, cases)
        checked += count
        if not passed and failure:
            failures.append(failure)
    if checked == 0:
        raise CriteriaError(f"Criterion {criterion.get('tguid')!r} contains no checks")
    return not failures, "; ".join(failures) or None, checked


def evaluate_criteria(
    criteria_document: Mapping[str, Any] | list[Mapping[str, Any]],
    *,
    metrics: Mapping[str, Any] | None = None,
    counts: Mapping[str, Any] | None = None,
    cases: Mapping[str, Any] | None = None,
) -> CriteriaResult:
    """Evaluate all criteria entries in a Fuego criteria document."""
    if isinstance(criteria_document, Mapping):
        entries = criteria_document.get("criteria")
    else:
        entries = criteria_document
    if not isinstance(entries, list):
        raise CriteriaError("Criteria document must contain a 'criteria' list")

    failures: list[str] = []
    checked = 0
    for criterion in entries:
        passed, failure, count = evaluate_criterion(
            criterion,
            metrics=metrics,
            counts=counts,
            cases=cases,
        )
        checked += count
        if not passed and failure:
            failures.append(failure)
    return CriteriaResult(passed=not failures, failures=tuple(failures), checked=checked)
