# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.OpenSSL logic."""
from __future__ import annotations

import pytest

from fuego.benchmark.test_openssl import (
    DATA_DIR,
    check_openssl_speed_output,
    load_reference_thresholds,
    parse_openssl_speed_output,
)


def _output(
    *,
    aes_name: str = "aes-192-cbc",
    values: dict[str, str] | None = None,
) -> str:
    row_values = {
        "md5.16bytes": "10724.90k",
        "md5.64bytes": "41308.61k",
        "md5.256bytes": "140281.60k",
        "md5.1024bytes": "298642.43k",
        "md5.8192bytes": "561758.21k",
        "sha512.16bytes": "4989.92k",
        "sha512.64bytes": "19445.38k",
        "sha512.256bytes": "36551.42k",
        "sha512.1024bytes": "58517.50k",
        "sha512.8192bytes": "68018.18k",
        "aes-192_cbc.16bytes": "51047.58k",
        "aes-192_cbc.64bytes": "108414.14k",
        "aes-192_cbc.256bytes": "152808.70k",
        "aes-192_cbc.1024bytes": "167122.94k",
        "aes-192_cbc.8192bytes": "171278.34k",
    }
    if values:
        row_values.update(values)
    lines = [
        "version: 4.1.1",
        "The 'numbers' are in 1000s of bytes per second processed.",
        "type             16 bytes     64 bytes    256 bytes   1024 bytes   8192 bytes  16384 bytes",
        "md5              "
        + " ".join(row_values[f"md5.{size}bytes"] for size in (16, 64, 256, 1024, 8192))
        + " 621395.97k",
        "sha512           "
        + " ".join(row_values[f"sha512.{size}bytes"] for size in (16, 64, 256, 1024, 8192))
        + " 67158.02k",
        f"{aes_name:<13s}"
        + " ".join(row_values[f"aes-192_cbc.{size}bytes"] for size in (16, 64, 256, 1024, 8192))
        + " 175128.58k",
    ]
    return "\n".join(lines)


def test_openssl_reference_asset_present() -> None:
    assert (DATA_DIR / "reference.log").is_file()


def test_openssl_parse_and_check() -> None:
    metrics = parse_openssl_speed_output(_output())
    thresholds = load_reference_thresholds()
    assert len(thresholds) == 15
    assert set(thresholds) == set(metrics)
    assert metrics["md5.16bytes"] == 10724.90
    assert metrics["aes-192_cbc.8192bytes"] == 171278.34
    assert metrics["sha512.1024bytes"] == 58517.50
    assert check_openssl_speed_output(_output()) == metrics
    named = parse_openssl_speed_output(_output(aes_name="aes-192 cbc"))
    assert named["aes-192_cbc.16bytes"] == 51047.58
    with pytest.raises(AssertionError, match="md5.16bytes"):
        check_openssl_speed_output(
            _output(values={"md5.16bytes": "0"}),
            thresholds={"md5.16bytes": ("ge", 1.0)},
        )
    with pytest.raises(ValueError, match="not found"):
        parse_openssl_speed_output("no speed data")
    with pytest.raises(ValueError, match="missing metrics"):
        parse_openssl_speed_output(
            "\n".join(_output().splitlines()[:-1])
        )
