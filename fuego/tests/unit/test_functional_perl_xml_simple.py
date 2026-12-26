# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.perl-xml-simple logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_perl_xml_simple import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_perl_xml_simple_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_perl_xml_simple_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "tests" / "perl-xml-simple_01.sh").is_file()
    assert (DATA_DIR / "data" / "xml-simple-test").is_file()


def test_perl_xml_simple_check_passes_and_detects_failure() -> None:
    results = check_perl_xml_simple_output(_passing_output())
    assert results.passed == 1
    with pytest.raises(AssertionError, match="xml-simple-test01=FAIL"):
        check_perl_xml_simple_output(" -> xml-simple-test01: TEST-FAIL")
    with pytest.raises(AssertionError, match=r"missing=\['xml-simple-test01'\]"):
        check_perl_xml_simple_output("")
