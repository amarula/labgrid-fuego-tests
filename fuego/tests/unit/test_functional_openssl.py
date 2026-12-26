# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.OpenSSL logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_openssl import (
    MINIMUM_PASS_MARKERS,
    check_functional_openssl_output,
    openssl_test_commands,
)


def test_functional_openssl_commands() -> None:
    commands = openssl_test_commands()
    names = {command[0] for command in commands}
    assert "bin/bftest" in names
    assert "bin/rsa_test" in names
    assert "bin/sha_test" in names
    assert "bin/evp_test" in names
    evp = next(command for command in commands if command[0] == "bin/evp_test")
    assert evp[1].startswith("data/")


def test_functional_openssl_output_criteria() -> None:
    passing_output = "\n".join(
        "ok 1 - test" for _ in range(MINIMUM_PASS_MARKERS)
    )
    assert (
        check_functional_openssl_output(passing_output)
        == MINIMUM_PASS_MARKERS
    )
    with pytest.raises(AssertionError, match="expected at least"):
        check_functional_openssl_output("ok 1 - short")
    with pytest.raises(AssertionError, match="TAP failures"):
        check_functional_openssl_output(
            passing_output + "\nnot ok 1 - failed"
        )
