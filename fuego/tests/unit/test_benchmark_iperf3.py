# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.iperf3 logic."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fuego.benchmark import test_iperf3 as iperf3_module
from fuego.benchmark.test_iperf3 import (
    DATA_DIR,
    build_iperf3,
    check_iperf3_output,
    load_criteria,
    parse_iperf3_json,
)
from fuego.helpers.manifest import PackageSpec

_CPU = {
    "host_total": 10.0,
    "host_system": 2.0,
    "host_user": 8.0,
    "remote_total": 20.0,
    "remote_system": 3.0,
    "remote_user": 17.0,
}
_TCP_SAMPLE = {
    "end": {
        "sum_sent": {
            "bits_per_second": 500_000_000.0,
            "retransmits": 2,
        },
        "sum_received": {"bits_per_second": 490_000_000.0},
        "cpu_utilization_percent": _CPU,
    }
}
_UDP_SAMPLE = {
    "end": {
        "sum": {
            "bits_per_second": 400_000_000.0,
            "jitter_ms": 0.5,
        },
        "sum_sent": {"bits_per_second": 400_000_000.0},
        "sum_received": {"bits_per_second": 390_000_000.0},
        "cpu_utilization_percent": _CPU,
    }
}


def _package() -> PackageSpec:
    return PackageSpec(
        name="iperf3",
        version="3.22.2",
        url="https://example.org/iperf-3.22.2.tar.gz",
        sha256="2" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.iperf3",
        metadata={"artifacts": ["src/iperf3"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "iperf3"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append((list(args), cwd))

    def make(self, args=(), *, cwd=None, jobs=None, timeout=None, **kwargs) -> None:
        self.make_calls.append((list(args), cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_iperf3_parse_and_check_tcp_udp() -> None:
    tcp = parse_iperf3_json(json.dumps(_TCP_SAMPLE))
    assert tcp["sum.sent.bits_per_second"] == 500.0
    assert tcp["sum.sent.retransmits"] == 2.0
    assert tcp["sum.received.bits_per_second"] == 490.0
    assert tcp["cpu_utilization.remote.user"] == 17.0
    assert check_iperf3_output(json.dumps(_TCP_SAMPLE)) == tcp

    udp = parse_iperf3_json(json.dumps(_UDP_SAMPLE))
    assert udp["sum.udp.bits_per_second"] == 400.0
    assert udp["sum.udp.jitter_ms"] == 0.5
    assert check_iperf3_output(json.dumps(_UDP_SAMPLE), udp=True) == udp


def test_iperf3_check_rejects_missing_and_failures() -> None:
    with pytest.raises(ValueError, match="iperf3 JSON output not found"):
        parse_iperf3_json("iperf3 failed")
    with pytest.raises(AssertionError, match="iperf3 metrics missing"):
        check_iperf3_output(json.dumps(_TCP_SAMPLE), udp=True)
    failing = json.loads(json.dumps(_TCP_SAMPLE))
    failing["end"]["sum_sent"]["retransmits"] = 200
    with pytest.raises(AssertionError, match="iperf3 criteria failed"):
        check_iperf3_output(json.dumps(failing))
    udp_failing = json.loads(json.dumps(_UDP_SAMPLE))
    udp_failing["end"]["sum"]["jitter_ms"] = 50.0
    with pytest.raises(AssertionError, match="iperf3 criteria failed"):
        check_iperf3_output(json.dumps(udp_failing), udp=True)


def test_iperf3_criteria_asset_present() -> None:
    criteria = load_criteria()
    assert len(criteria["criteria"]) == 11
    assert (DATA_DIR / "criteria.json").is_file()


def test_iperf3_build_targets_and_host(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "configure").write_text("#!/bin/sh\n")
    context = _FakeBuildContext(source, tmp_path / "work")
    host_calls: list[tuple[list[str], Path | None]] = []

    def fake_host_command(command, *, cwd=None, timeout=300.0):
        host_calls.append((list(command), Path(cwd) if cwd else None))
        out = Path(cwd) / "src"
        out.mkdir(parents=True, exist_ok=True)
        (out / "iperf3").write_bytes(b"host-binary")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(
        iperf3_module,
        "run_host_command",
        fake_host_command,
    )

    build = build_iperf3(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "iperf3"
    assert build.host_binary == tmp_path / "work" / "host-src" / "src" / "iperf3"
    assert context.prepare_calls == [None]
    assert context.configure_calls == [(["--disable-shared"], source)]
    assert context.make_calls == [([], source)]
    assert host_calls == [
        (["./configure", "--disable-shared"], tmp_path / "work" / "host-src"),
        (["make"], tmp_path / "work" / "host-src"),
    ]
