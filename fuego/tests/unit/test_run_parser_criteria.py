# SPDX-License-Identifier: Apache-2.0
"""Unit tests for remote runners, parsers, and criteria evaluation."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from fuego.helpers.criteria import CriteriaError, evaluate_criteria
from fuego.helpers.parser import (
    MetricRule,
    count_matches,
    find_metric_value,
    first_match,
    first_metrics,
    parse_metrics,
    search_log,
)
from fuego.helpers.run import CommandExecutionError, RemoteRunner


@dataclass
class FakeCommand:
    stdout: list[str]
    stderr: list[str]
    returncode: int
    commands: list[tuple[str, float | None]] | None = None

    def run(self, cmd: str, timeout: float | None = 30.0, codec=None, decodeerrors=None):
        if self.commands is not None:
            self.commands.append((cmd, timeout))
        return self.stdout, self.stderr, self.returncode


def test_runner_builds_cwd_and_env() -> None:
    command = FakeCommand(["ok"], [], 0, commands=[])
    runner = RemoteRunner(command, default_timeout=12)

    result = runner.run("echo hi", cwd="/tmp/my dir", env={"FOO": "bar baz"})

    assert result.ok
    assert result.stdout == ["ok"]
    sent, timeout = command.commands[0]
    assert "export FOO='bar baz'" in sent
    assert "cd '/tmp/my dir'" in sent
    assert sent.endswith("echo hi")
    assert timeout == 12


def test_runner_check_raises() -> None:
    command = FakeCommand([], ["boom"], 2, commands=[])
    runner = RemoteRunner(command)

    with pytest.raises(CommandExecutionError) as excinfo:
        runner.run_check("false")

    assert excinfo.value.result.returncode == 2
    assert "boom" in str(excinfo.value)


def test_runner_invalid_env_name() -> None:
    runner = RemoteRunner(FakeCommand([], [], 0))
    with pytest.raises(ValueError, match="Invalid environment variable"):
        runner.run("true", env={"BAD-NAME": "x"})


def test_runner_script() -> None:
    command = FakeCommand([], [], 0, commands=[])
    runner = RemoteRunner(command)

    runner.script("echo one\necho two")

    sent, _ = command.commands[0]
    assert sent.startswith("sh <<'FUEGO_SCRIPT_EOF'")
    assert "echo one\necho two" in sent
    assert sent.endswith("FUEGO_SCRIPT_EOF")


def test_runner_helpers() -> None:
    command = FakeCommand(["present"], [], 0, commands=[])
    runner = RemoteRunner(command)
    assert runner.exists("/tmp/foo")
    assert runner.read_text("/tmp/foo") == "present"
    runner.mkdir("/tmp/foo bar")
    runner.remove("/tmp/foo bar")
    sent_commands = [item[0] for item in command.commands]
    assert "test -e /tmp/foo" in sent_commands
    assert "cat /tmp/foo" in sent_commands
    assert "mkdir -p '/tmp/foo bar'" in sent_commands
    assert "rm -rf '/tmp/foo bar'" in sent_commands


def test_parse_metrics_and_first_metrics() -> None:
    log = (
        "Microseconds for one run through Dhrystone: 12.5\n"
        "Dhrystones per Second: 80000.0\n"
        "Test result: PASS\n"
        "Test result: FAIL"
    )
    rules = [
        MetricRule("microseconds", r"Microseconds.*:\s*([\d.]+)"),
        MetricRule("score", r"Dhrystones per Second:\s*([\d.]+)"),
        MetricRule("result", r"Test result:\s*(\w+)"),
    ]
    parsed = parse_metrics(log, rules[:2])
    assert parsed == {"microseconds": [12.5], "score": [80000.0]}
    assert first_metrics(log, rules[:2]) == {"microseconds": 12.5, "score": 80000.0}
    assert count_matches(log, r"Test result: PASS") == 1
    assert len(search_log(log.splitlines(), r"Test result")) == 2
    assert first_match(log, r"PASS").group(0) == "PASS"


def test_parse_metrics_named_group() -> None:
    log = "cpu: 12.5\nmem: 34.0\n"
    rule = MetricRule(None, r"(\w+):\s*([\d.]+)", value_group=2, name_group=1)
    assert parse_metrics(log, [rule]) == {"cpu": [12.5], "mem": [34.0]}


def test_parse_metrics_errors() -> None:
    with pytest.raises(ValueError, match="not numeric"):
        parse_metrics("value N/A", [MetricRule("value", r"value\s+(\S+)")])
    with pytest.raises(ValueError, match="name is required"):
        parse_metrics("value 1", [MetricRule(None, r"value\s+(\d+)")])


def test_fuego_style_find_metric_value() -> None:
    log = "Key Metric (mAP_box): 34.56%"
    assert find_metric_value(log, r"Key Metric \(([^)]+)\):\s*([\d.]+)%") == ("mAP_box", 34.56)
    assert find_metric_value(log, r"Missing (\w+):\s*([\d.]+)") is None


def test_criteria_reference_operators() -> None:
    doc = {
        "criteria": [
            {"tguid": "score", "reference": {"value": 100, "operator": "gt"}},
            {"tguid": "score", "reference": {"value": 150, "operator": "le"}},
        ],
    }
    result = evaluate_criteria(doc, metrics={"score": 120.0})
    assert result.passed
    assert result.checked == 2

    failing = evaluate_criteria(doc, metrics={"score": 90.0})
    assert not failing.passed
    assert any("got 90.0" in failure for failure in failing.failures)

    missing = evaluate_criteria(doc, metrics={})
    assert not missing.passed
    assert any("metric missing" in failure for failure in missing.failures)


def test_criteria_counts_and_cases() -> None:
    doc = {
        "criteria": [
            {"tguid": "syscalls", "min_pass": 10, "max_fail": 1},
            {"tguid": "pty", "must_pass_list": ["hangup01"]},
            {"tguid": "timers", "fail_ok_list": ["leapsec_timer"]},
        ],
    }
    result = evaluate_criteria(
        doc,
        counts={"syscalls": {"pass": 12, "fail": 1}},
        cases={
            "pty": {"hangup01": "PASS"},
            "timers": {"leapsec_timer": "FAIL", "other": "PASS"},
        },
    )
    assert result.passed

    failing = evaluate_criteria(
        doc,
        counts={"syscalls": {"pass": 8, "fail": 2}},
        cases={
            "pty": {"hangup01": "FAIL"},
            "timers": {"leapsec_timer": "PASS", "other": "FAIL"},
        },
    )
    assert not failing.passed
    assert any("min_pass" in failure for failure in failing.failures)
    assert any("max_fail" in failure for failure in failing.failures)
    assert any("hangup01" in failure for failure in failing.failures)
    assert any("other" in failure for failure in failing.failures)


def test_criteria_malformed() -> None:
    with pytest.raises(CriteriaError, match="unsupported keys"):
        evaluate_criteria({"criteria": [{"tguid": "x", "unknown": 1}]}, metrics={"x": 1})
    with pytest.raises(CriteriaError, match="no checks"):
        evaluate_criteria({"criteria": [{"tguid": "x"}]})
    with pytest.raises(CriteriaError, match="criteria"):
        evaluate_criteria({})
