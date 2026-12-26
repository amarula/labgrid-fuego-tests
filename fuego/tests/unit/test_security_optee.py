# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for OP-TEE security helpers."""
from __future__ import annotations

import pytest

from fuego.helpers.optee import (
    find_process_names,
    parse_char_devices,
    parse_node_modes,
    parse_process_names,
    xtest_arguments,
    xtest_command,
)


def test_parse_char_devices() -> None:
    devices = parse_char_devices(
        "Character devices:\n"
        "  1 mem\n"
        "  5 /dev/tty\n"
        "237 tee\n"
        "Block devices:\n"
        "  8 sd\n"
    )
    assert devices == {"mem": "1", "/dev/tty": "5", "tee": "237"}


def test_process_names_and_supplicant_matching() -> None:
    names = parse_process_names("systemd\n tee-supplicant\n\ninit\n")
    assert names == ("systemd", "tee-supplicant", "init")
    assert find_process_names(names) == ("tee-supplicant",)
    assert find_process_names(names, needle="missing") == ()


def test_parse_node_modes() -> None:
    modes = parse_node_modes(
        "crw-rw---- 1 root tee 10, 60 Jan 1 00:00 /dev/tee0\n"
        "crw-r----- 1 root tee 10, 61 Jan 1 00:00 /dev/teepriv0\n"
    )
    assert modes["/dev/tee0"] == "crw-rw----"
    assert modes["/dev/teepriv0"] == "crw-r-----"


def test_xtest_arguments_and_command() -> None:
    args = xtest_arguments("--help --suite=regression")
    assert args == ("--help", "--suite=regression")
    assert xtest_command(args) == "xtest --help --suite=regression"
    assert xtest_command(xtest_arguments("")) == "xtest"
    assert xtest_command(xtest_arguments("'arg with space'")) == (
        "xtest 'arg with space'"
    )
    assert xtest_command(xtest_arguments("--name='a b'")) == (
        "xtest '--name=a b'"
    )
    with pytest.raises(ValueError, match="NUL"):
        xtest_arguments("bad\x00arg")
