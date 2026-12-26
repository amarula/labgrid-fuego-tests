# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for read-only SELinux helpers."""
from __future__ import annotations

import pytest

from fuego.helpers.selinux import (
    is_unconfined_context,
    parse_avc_denials,
    parse_selinux_context,
    parse_selinux_enforce,
    parse_selinux_policyvers,
)


def test_parse_selinux_enforce() -> None:
    assert parse_selinux_enforce("1\n") == "enforcing"
    assert parse_selinux_enforce("0\n") == "permissive"
    with pytest.raises(ValueError, match="invalid SELinux enforce"):
        parse_selinux_enforce("2")


def test_parse_selinux_policyvers() -> None:
    assert parse_selinux_policyvers("33\n") == 33
    assert parse_selinux_policyvers("0") == 0
    with pytest.raises(ValueError, match="invalid SELinux policyvers"):
        parse_selinux_policyvers("bad")
    with pytest.raises(ValueError, match="invalid SELinux policyvers"):
        parse_selinux_policyvers("-1")


def test_parse_selinux_context() -> None:
    context = parse_selinux_context(
        "system_u:system_r:init_t:s0\x00\n"
    )
    assert context == "system_u:system_r:init_t:s0"
    assert not is_unconfined_context(context)
    assert is_unconfined_context(
        "unconfined_u:unconfined_r:unconfined_t:s0"
    )
    with pytest.raises(ValueError, match="invalid SELinux context"):
        parse_selinux_context("system_u")
    with pytest.raises(ValueError, match="invalid SELinux context"):
        parse_selinux_context(":::")


def test_parse_avc_denials() -> None:
    output = (
        "[ 1.23] audit: type=1400 audit(1.0:2): avc:  denied  { read } "
        "for pid=1 comm=\"init\" scontext=system_u:system_r:init_t:s0\n"
        "normal kernel line\n"
        "[ 2.34] audit: type=1400 audit(1.0:3): avc:  denied  { write } "
        "for pid=2 comm=\"app\"\n"
    )
    denials = parse_avc_denials(output)
    assert len(denials) == 2
    assert "read" in denials[0]
    assert "write" in denials[1]
    assert parse_avc_denials("no denials here") == ()
