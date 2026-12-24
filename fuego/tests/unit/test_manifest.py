"""Unit tests for Fuego package manifest loading."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.helpers.manifest import ManifestError, PatchSpec, load_manifest

_DIGEST = "a" * 64


def _write_manifest(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "packages.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_valid_manifest(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"""
packages:
  dhrystone:
    fuego_name: Benchmark.Dhrystone
    category: benchmark
    upstream: https://example.org/dhrystone
    version: 2.2.0
    url: https://example.org/dhrystone-2.2.0.tar.gz
    sha256: {_DIGEST}
    build_system: make
    patches:
      - path: fix.patch
        strip: 0
      - extra.patch
    expected_arch: aarch64
    tags: [benchmark, cpu]
    custom_field: kept
""",
    )

    packages = load_manifest(path)

    spec = packages["dhrystone"]
    assert spec.version == "2.2.0"
    assert spec.fuego_name == "Benchmark.Dhrystone"
    assert spec.category == "benchmark"
    assert spec.expected_arch == "aarch64"
    assert spec.tags == ("benchmark", "cpu")
    assert spec.patches == (PatchSpec("fix.patch", 0), PatchSpec("extra.patch", 1))
    assert spec.metadata["custom_field"] == "kept"
    assert spec.resolve_patches(Path("/patches")) == [
        (Path("/patches/fix.patch"), 0),
        (Path("/patches/extra.patch"), 1),
    ]


def test_in_target_package_does_not_require_source(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        """
packages:
  busybox:
    fuego_name: Functional.busybox
    version: "1.36"
    build_system: none
""",
    )

    spec = load_manifest(path)["busybox"]
    assert spec.build_system == "none"
    assert spec.toolchain_required is False
    assert spec.url is None


def test_missing_version_rejected(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    url: https://example.org/a.tar.gz\n    sha256: {_DIGEST}\n",
    )
    with pytest.raises(ManifestError, match="version"):
        load_manifest(path)


@pytest.mark.parametrize("digest", ["short", "z" * 64, ""])
def test_invalid_sha256_rejected(tmp_path: Path, digest: str) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n    url: https://example.org/a.tar.gz\n    sha256: '{digest}'\n",
    )
    with pytest.raises(ManifestError, match="sha256"):
        load_manifest(path)


def test_missing_url_rejected(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n    sha256: {_DIGEST}\n",
    )
    with pytest.raises(ManifestError, match="url"):
        load_manifest(path)


def test_invalid_patch_entry_rejected(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n    url: https://example.org/a.tar.gz\n"
        f"    sha256: {_DIGEST}\n    patches: [123]\n",
    )
    with pytest.raises(ManifestError, match="patch entry"):
        load_manifest(path)


def test_empty_manifest(tmp_path: Path) -> None:
    path = _write_manifest(tmp_path, "packages: {}\n")
    assert load_manifest(path) == {}


def test_default_manifest_is_valid() -> None:
    manifest = Path(__file__).resolve().parents[2] / "manifests" / "packages.yaml"
    packages = load_manifest(manifest)
    assert "bc" in packages
    assert packages["bc"].fuego_name == "Functional.bc"
    assert packages["bc"].build_system == "none"
    assert packages["bc"].toolchain_required is False
