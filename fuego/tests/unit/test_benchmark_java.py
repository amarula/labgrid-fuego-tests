# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.Java logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_java import (
    REFERENCE_LOG,
    check_java_output,
    load_reference_thresholds,
    parse_java_output,
)


def _passing_output() -> str:
    lines = [
        "FFT             Mflops:   330.13    (NFFT=1024)",
        "LU              Mflops:   525.75    (N=100, BS=32)",
        "SOR             Mflops:   308.41    (1000 x 1000)",
        "Monte Carlo     Mflops:    17.23    (1000000 samples)",
        "Sparse matmult  Mflops:   261.18    (N=1000, nz=5000)",
        "Composite Score: 288.54 Mflops",
    ]
    lines.extend(
        f"===== DaCapo 9.12 {name} PASSED in {1000 + index} msec ====="
        for index, name in enumerate(
            ("avrora", "jython", "luindex", "lusearch", "xalan")
        )
    )
    return "\n".join(lines)


def test_java_reference_thresholds() -> None:
    thresholds = load_reference_thresholds()
    assert len(thresholds) == 11
    assert thresholds["DaCapo.avrora"] == ("le", 1_000_000.0)
    assert thresholds["SciMark.Composite_Score"] == ("ge", 0.0)
    assert REFERENCE_LOG.is_file()


def test_java_parse_and_check() -> None:
    metrics = parse_java_output(_passing_output())
    assert metrics["SciMark.FFT"] == 330.13
    assert metrics["SciMark.Composite_Score"] == 288.54
    assert metrics["DaCapo.avrora"] == 1000.0
    checked = check_java_output(_passing_output())
    assert checked == metrics
    with pytest.raises(AssertionError, match="DaCapo.avrora"):
        check_java_output(
            _passing_output().replace(
                "PASSED in 1000 msec",
                "PASSED in 2000000 msec",
            )
        )
    with pytest.raises(ValueError, match="missing metrics"):
        parse_java_output("Composite Score: 1.0\n")
