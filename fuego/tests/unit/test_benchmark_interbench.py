# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.Interbench logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_interbench import (
    DATA_DIR,
    SPECS,
    build_interbench,
    check_interbench_output,
    interbench_command,
    load_reference_thresholds,
    optional_ram_kb,
    parse_interbench_output,
)
from fuego.helpers.manifest import PackageSpec

_GROUPS = ("Audio", "Video", "X", "Gaming")


def _sample_output(
    *,
    overrides: dict[str, float] | None = None,
    include_memload: bool = True,
) -> str:
    thresholds = load_reference_thresholds()
    selected = overrides or {}
    lines: list[str] = []
    for group in _GROUPS:
        lines.append(
            f"--- Benchmarking simulated cpu of {group} "
            "in the presence of simulated ---"
        )
        lines.append(
            "Load\tLatency +/- SD (ms)  Max Latency   % Desired CPU  "
            "% Deadlines Met"
        )
        loads = [
            key.split(".", 1)[1]
            for key in thresholds
            if key.startswith(f"{group}.")
        ]
        if include_memload and f"{group}.Memload" not in thresholds:
            loads.append("Memload")
        for load in loads:
            max_latency = selected.get(f"{group}.{load}", 5.0)
            lines.append(
                f"{load}\t   2.0 +/- 1.0     "
                f"{max_latency:6.1f}\t  99.9\t   98.5"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def _package() -> PackageSpec:
    return PackageSpec(
        name="interbench",
        version="0.31",
        url="https://example.org/interbench-v0.31.tar.gz",
        sha256="3" * 64,
        build_system="make",
        category="benchmark",
        fuego_name="Benchmark.Interbench",
        metadata={"artifacts": ["interbench"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "interbench"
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


def test_interbench_spec_and_command(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SPECS["default"]["EXTRA_ARGS"] == ""
    assert interbench_command(SPECS["default"]) == "../interbench -L 1"
    assert interbench_command(SPECS["default"], ram_kb="524288") == (
        "../interbench -L 1 -M 524288"
    )
    spec = {"EXTRA_ARGS": "-X Audio"}
    assert interbench_command(spec) == "../interbench -L 1 -X Audio"
    monkeypatch.delenv("FUEGO_INTERBENCH_RAM_KB", raising=False)
    assert optional_ram_kb() is None
    monkeypatch.setenv("FUEGO_INTERBENCH_RAM_KB", "524288")
    assert optional_ram_kb() == "524288"
    monkeypatch.setenv("FUEGO_INTERBENCH_RAM_KB", "0")
    with pytest.raises(ValueError, match="positive integer"):
        optional_ram_kb()


def test_interbench_parse_and_check_output() -> None:
    metrics = parse_interbench_output(_sample_output())
    thresholds = load_reference_thresholds()
    assert set(metrics) >= set(thresholds)
    assert len(thresholds) == 26
    assert metrics["Audio.None"] == 5.0
    assert metrics["Gaming.Compile"] == 5.0
    assert metrics["Audio.Memload"] == 5.0
    assert check_interbench_output(_sample_output()) == metrics


def test_interbench_check_rejects_missing_and_high_latency() -> None:
    with pytest.raises(ValueError, match="interbench latency rows not found"):
        check_interbench_output("interbench failed")
    failing = _sample_output(overrides={"Gaming.Burn": 12.0})
    with pytest.raises(AssertionError, match="interbench criteria failed"):
        check_interbench_output(failing)
    missing = _sample_output(include_memload=False)
    assert "Audio.Memload" not in parse_interbench_output(missing)


def test_interbench_reference_asset_present() -> None:
    thresholds = load_reference_thresholds()
    assert thresholds["Audio.Burn"] == ("le", 40.0)
    assert thresholds["Gaming.None"] == ("le", 10.0)
    assert (DATA_DIR / "interbench.c.patch").is_file()
    assert (DATA_DIR / "interbench-makefile.patch").is_file()


def test_interbench_build_applies_fuego_patch(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_interbench(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "interbench"
    assert context.prepare_calls == [DATA_DIR]
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("make ")
    assert 'CC="$CC"' in command
    assert "-lm -pthread" in command
