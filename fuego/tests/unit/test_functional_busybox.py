# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.busybox logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_busybox import (
    DATA_DIR,
    check_busybox_output,
    load_expected_cases,
)


def test_busybox_data_assets_present() -> None:
    cases = load_expected_cases()
    assert len(cases) == 90
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == 90
    assert (DATA_DIR / "busybox_test.sh").is_file()
    assert (DATA_DIR / "string-data").is_file()
    assert b"Hello World" in (DATA_DIR / "string-data").read_bytes()
    assert "jenkins" in (DATA_DIR / "wget_readme.txt").read_text(
        encoding="utf-8"
    )
    logger = (DATA_DIR / "tests" / "busybox_logger.sh").read_text(
        encoding="utf-8"
    )
    assert "/var/log/messages" in logger


def test_busybox_check_statuses_and_detects_failures() -> None:
    output = (
        " -> basename: TEST-PASS\n"
        "\x1b[H\x1b[2J -> chvt: TEST-SKIP\n"
        " -> cat: TEST-PASS\n"
    )
    statuses = check_busybox_output(
        output,
        expected_cases=("basename", "cat", "chvt"),
    )
    assert statuses == {"basename": "PASS", "cat": "PASS", "chvt": "SKIP"}
    with pytest.raises(AssertionError, match="test cases failed"):
        check_busybox_output(" -> cat: TEST-FAIL\n")
    with pytest.raises(AssertionError, match="missing=\\['chvt'\\]"):
        check_busybox_output(
            " -> basename: TEST-PASS\n",
            expected_cases=("basename", "chvt"),
        )
    with pytest.raises(AssertionError, match="produced no status"):
        check_busybox_output("")
