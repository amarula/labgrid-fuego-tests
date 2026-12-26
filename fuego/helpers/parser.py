# SPDX-License-Identifier: Apache-2.0
"""Reusable regex parsing helpers for migrated Fuego output parsers."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MetricRule:
    """Rule describing how to extract one or more metric values from log output."""

    name: str | None
    pattern: str
    value_group: int | str = 1
    name_group: int | str | None = None
    flags: int = 0


def as_text(value: str | Iterable[str]) -> str:
    """Normalize a string or line iterable into text."""
    if isinstance(value, str):
        return value
    return "\n".join(str(line) for line in value)


def search_log(
    value: str | Iterable[str],
    pattern: str,
    *,
    flags: int = 0,
) -> list[re.Match[str]]:
    """Return all non-overlapping regex matches across text or lines."""
    return list(re.finditer(pattern, as_text(value), flags))


def first_match(
    value: str | Iterable[str],
    pattern: str,
    *,
    flags: int = 0,
) -> re.Match[str] | None:
    """Return the first regex match or ``None``."""
    return re.search(pattern, as_text(value), flags)


def parse_metric(value: str | Iterable[str], rule: MetricRule) -> list[float]:
    """Extract numeric values from ``value`` using ``rule``."""
    text = as_text(value)
    results: list[float] = []
    for match in re.finditer(rule.pattern, text, rule.flags):
        raw = match.group(rule.value_group)
        try:
            results.append(float(raw))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Metric {rule.name!r}: value {raw!r} is not numeric (pattern {rule.pattern!r})"
            ) from exc
    return results


def parse_metrics(value: str | Iterable[str], rules: Iterable[MetricRule]) -> dict[str, list[float]]:
    """Extract all metrics described by ``rules``."""
    text = as_text(value)
    metrics: dict[str, list[float]] = {}
    for rule in rules:
        if rule.name_group is not None:
            for match in re.finditer(rule.pattern, text, rule.flags):
                name = str(match.group(rule.name_group)).strip()
                raw = match.group(rule.value_group)
                try:
                    value_float = float(raw)
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"Metric {name!r}: value {raw!r} is not numeric (pattern {rule.pattern!r})"
                    ) from exc
                metrics.setdefault(name, []).append(value_float)
        else:
            if not rule.name:
                raise ValueError("MetricRule.name is required when name_group is not set")
            metrics.setdefault(rule.name, []).extend(parse_metric(text, rule))
    return metrics


def first_metrics(value: str | Iterable[str], rules: Iterable[MetricRule]) -> dict[str, float]:
    """Extract the first value found for every metric rule."""
    extracted = parse_metrics(value, rules)
    return {name: values[0] for name, values in extracted.items() if values}


def count_matches(
    value: str | Iterable[str],
    pattern: str,
    *,
    flags: int = 0,
) -> int:
    """Count regex matches in log output."""
    return len(search_log(value, pattern, flags=flags))


def find_metric_value(
    value: str | Iterable[str],
    regex: str,
    *,
    value_group: int | str = 2,
    name_group: int | str = 1,
) -> tuple[str, float] | None:
    """Fuego-style helper returning the first ``(name, float)`` match."""
    match = first_match(value, regex)
    if match is None:
        return None
    try:
        return str(match.group(name_group)).strip(), float(match.group(value_group))
    except (IndexError, TypeError, ValueError):
        return None


def record_metric(metrics: dict[str, Any], name: str, value: float) -> None:
    """Store a metric value, creating a list for repeated names."""
    metrics.setdefault(name, []).append(value)
