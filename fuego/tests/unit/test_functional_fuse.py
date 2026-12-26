# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.fuse logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_fuse import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_fuse_output,
    parse_fuse_output,
)


def _passing_output() -> str:
    descriptions = (
        "write to hello filesystem",
        "read from hello file",
        "unmount hello filesystem",
        "mount fioc filesystem",
        "unmount fioc filesystem",
        "mount fsel filesystem",
        "unmount fioc filesystem",
    )
    lines = ["TAP version 13", "1..7"]
    lines.extend(
        f"ok {index} - {description}"
        for index, description in enumerate(descriptions, start=1)
    )
    return "\n".join(lines)


def test_fuse_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "aarch64.patch").is_file()
    assert (DATA_DIR / "gold-unversioned-symbol.patch").is_file()
    assert (DATA_DIR / "fuse-closefrom.patch").is_file()
    assert (
        DATA_DIR / "0001-fuse-fix-the-return-value-of-help-option.patch"
    ).is_file()


def test_fuse_tap_parsing_and_check() -> None:
    results = check_fuse_output(_passing_output())
    assert dict(results.cases) == dict.fromkeys(EXPECTED_CASES, "PASS")
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="04_mount_fioc_filesystem=FAIL"):
        check_fuse_output(
            _passing_output().replace(
                "ok 4 - mount fioc filesystem",
                "not ok 4 - mount fioc filesystem",
            )
        )
    parsed = parse_fuse_output("not ok 2 - read from hello file")
    assert parsed.cases["02_read_from_hello_file"] == "FAIL"
    with pytest.raises(AssertionError, match=r"missing=\[.*07_"):
        check_fuse_output("ok 1 - write to hello filesystem")
