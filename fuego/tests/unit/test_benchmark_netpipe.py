# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.netpipe logic."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fuego.benchmark import test_netpipe as netpipe_module
from fuego.benchmark.test_netpipe import (
    DATA_DIR,
    build_netpipe,
    check_netpipe_output,
    load_criteria,
    parse_netpipe_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """\
  0:    1024 bytes   1000 times -->  50.00 Mbps in   10.00 usec
  1:    8192 bytes   1000 times --> 200.00 Mbps in   20.00 usec
  2:  262144 bytes   1000 times --> 500.00 Mbps in   30.00 usec
  3: 4194304 bytes   1000 times --> 600.00 Mbps in   40.00 usec
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="netpipe",
        version="3.7.1",
        url="https://example.org/NetPIPE-3.7.1.tar.gz",
        sha256="1" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.netpipe",
        metadata={"artifacts": ["NPtcp"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "netpipe"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_netpipe_parse_and_check_output() -> None:
    metrics = parse_netpipe_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "default.size-1024.throughput": 50.0,
        "default.size-8192.throughput": 200.0,
        "default.size-262144.throughput": 500.0,
        "default.size-4194304.throughput": 600.0,
    }
    assert check_netpipe_output(_SAMPLE_OUTPUT) == metrics


def test_netpipe_check_rejects_missing_and_low_throughput() -> None:
    with pytest.raises(ValueError, match="NetPIPE throughput rows not found"):
        parse_netpipe_output("NetPIPE failed")
    low = _SAMPLE_OUTPUT.replace("500.00", "10.00")
    with pytest.raises(AssertionError, match="NetPIPE criteria failed"):
        check_netpipe_output(low)
    with pytest.raises(AssertionError, match="NetPIPE criteria failed"):
        check_netpipe_output(
            _SAMPLE_OUTPUT,
            criteria={
                "criteria": [
                    {
                        "tguid": "default.size-1024.throughput",
                        "reference": {"operator": "gt", "value": 1000},
                    },
                    {"tguid": "default", "min_pass": 1},
                ]
            },
        )


def test_netpipe_criteria_asset_present() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    assert (DATA_DIR / "netpipe-makefile.patch").is_file()
    assert len(criteria["criteria"]) == 5


def test_netpipe_build_targets_and_host(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "makefile").write_text("makefile\n")
    context = _FakeBuildContext(source, tmp_path / "work")
    host_calls: list[tuple[list[str], Path | None]] = []

    def fake_host_command(command, *, cwd=None, timeout=300.0):
        host_calls.append((list(command), Path(cwd) if cwd else None))
        (Path(cwd) / "NPtcp").write_bytes(b"host-binary")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(
        netpipe_module,
        "run_host_command",
        fake_host_command,
    )

    build = build_netpipe(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "NPtcp"
    assert build.host_binary == tmp_path / "work" / "host-src" / "NPtcp"
    assert context.prepare_calls == [DATA_DIR]
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("make ")
    assert 'CC="$CC"' in command
    assert host_calls == [(["make", "CC=gcc"], tmp_path / "work" / "host-src")]
