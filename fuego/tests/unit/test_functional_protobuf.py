# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.protobuf logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_protobuf import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_protobuf_output,
)


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES) + 1)
    )


def test_protobuf_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "examples" / "addressbook.proto").is_file()


def test_protobuf_check_passes_and_detects_failure() -> None:
    results = check_protobuf_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test4=FAIL"):
        check_protobuf_output(
            _passing_output().replace("TEST-4 OK", "TEST-4 FAILED")
        )
    missing = "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES))
    )
    with pytest.raises(AssertionError, match=r"missing=\['test4'\]"):
        check_protobuf_output(missing)
