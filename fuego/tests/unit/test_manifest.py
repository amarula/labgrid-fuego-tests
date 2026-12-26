# SPDX-License-Identifier: Apache-2.0
"""Unit tests for Fuego package manifest loading."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.helpers.manifest import ManifestError, PatchSpec, load_manifest

_DIGEST = "a" * 64
_COMMIT = "0123456789abcdef0123456789abcdef01234567"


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
    assert spec.source_type == "archive"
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


def test_single_file_source_type(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n"
        f"    url: https://example.org/demo.c\n    sha256: {_DIGEST}\n"
        "    source_type: file\n    build_system: custom\n",
    )
    spec = load_manifest(path)["demo"]
    assert spec.source_type == "file"
    assert spec.build_system == "custom"


def test_invalid_source_type_rejected(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n"
        f"    url: https://example.org/demo.tar.gz\n    sha256: {_DIGEST}\n"
        "    source_type: directory\n",
    )
    with pytest.raises(ManifestError, match="source_type"):
        load_manifest(path)


def test_git_source_type(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '2026.09.02'\n"
        "    url: https://example.org/demo.git\n"
        f"    git_commit: {_COMMIT.upper()}\n"
        "    git_ref: v2026.09.02\n"
        "    source_type: git\n    build_system: custom\n",
    )
    spec = load_manifest(path)["demo"]
    assert spec.source_type == "git"
    assert spec.url == "https://example.org/demo.git"
    assert spec.sha256 is None
    assert spec.git_commit == _COMMIT
    assert spec.git_ref == "v2026.09.02"


def test_git_source_requires_commit(tmp_path: Path) -> None:
    path = _write_manifest(
        tmp_path,
        "packages:\n  demo:\n    version: '1.0'\n"
        "    url: https://example.org/demo.git\n"
        "    source_type: git\n    build_system: custom\n",
    )
    with pytest.raises(ManifestError, match="git_commit"):
        load_manifest(path)


@pytest.mark.parametrize("commit", ["short", "z" * 40, ""])
def test_invalid_git_commit_rejected(tmp_path: Path, commit: str) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n"
        "    url: https://example.org/demo.git\n"
        f"    git_commit: '{commit}'\n"
        "    source_type: git\n    build_system: custom\n",
    )
    with pytest.raises(ManifestError, match="git_commit"):
        load_manifest(path)


@pytest.mark.parametrize("ref", ["-bad", "bad ref", ""])
def test_invalid_git_ref_rejected(tmp_path: Path, ref: str) -> None:
    path = _write_manifest(
        tmp_path,
        f"packages:\n  demo:\n    version: '1.0'\n"
        "    url: https://example.org/demo.git\n"
        f"    git_commit: {_COMMIT}\n"
        f"    git_ref: '{ref}'\n"
        "    source_type: git\n    build_system: custom\n",
    )
    with pytest.raises(ManifestError, match="git_ref"):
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

    dhrystone = packages["dhrystone"]
    assert dhrystone.fuego_name == "Benchmark.Dhrystone"
    assert dhrystone.category == "benchmark"
    assert dhrystone.version == "2.2"
    assert dhrystone.build_system == "custom"
    assert dhrystone.toolchain_required is True
    assert dhrystone.sha256 == (
        "d853a151fda4955c199ea54c66262b15472905b1861bd210d5edcc22aeaf1c41"
    )
    assert dhrystone.url is not None
    assert dhrystone.url.endswith(
        "/archive/66bb9df1a5dea67f33437b856bf68ae52bd5c90f.tar.gz"
    )
    assert dhrystone.metadata["source_file"] == "v2.2/dry.c"

    bzip2 = packages["bzip2"]
    assert bzip2.fuego_name == "Functional.bzip2"
    assert bzip2.category == "functional"
    assert bzip2.version == "1.0.8"
    assert bzip2.build_system == "make"
    assert bzip2.toolchain_required is True
    assert bzip2.sha256 == (
        "ab5a03176ee106d3f0fa90e381da478ddae405918153cca248e682cd0c4a2269"
    )
    assert bzip2.url == "https://sourceware.org/pub/bzip2/bzip2-1.0.8.tar.gz"
    assert "sample1.bz2" in bzip2.metadata["sample_files"]

    zlib = packages["zlib"]
    assert zlib.fuego_name == "Functional.zlib"
    assert zlib.category == "functional"
    assert zlib.version == "1.4"
    assert zlib.build_system == "custom"
    assert zlib.toolchain_required is True
    assert zlib.sha256 == (
        "02dd159783677a749c04adbdd02b55b8a2bcc7e054f51b76b549199a916ad584"
    )
    assert zlib.url == "https://github.com/madler/zlib/releases/download/v1.4/zlib-1.4.tar.gz"
    assert zlib.metadata["binaries"] == ["example", "minigzip"]

    stream = packages["stream"]
    assert stream.fuego_name == "Benchmark.Stream"
    assert stream.category == "benchmark"
    assert stream.version == "5.10"
    assert stream.build_system == "custom"
    assert stream.toolchain_required is True
    assert stream.sha256 == (
        "977651ffb22de4f5a2fc8a0d8d647b84f3f007c0a77bbdc36ce583872b203f67"
    )
    assert stream.url is not None
    assert stream.url.endswith(
        "/archive/6703f7504a38a8da96b353cadafa64d3c2d7a2d3.tar.gz"
    )
    assert stream.metadata["source_file"] == "stream.c"

    whetstone = packages["whetstone"]
    assert whetstone.fuego_name == "Benchmark.Whetstone"
    assert whetstone.category == "benchmark"
    assert whetstone.version == "1.2"
    assert whetstone.source_type == "file"
    assert whetstone.build_system == "custom"
    assert whetstone.toolchain_required is True
    assert whetstone.sha256 == (
        "333e4ceca042c146f63eec605573d16ae8b07166cbc44a17bec1ea97c6f1efbf"
    )
    assert whetstone.url == "https://netlib.org/benchmark/whetstone.c"
    assert whetstone.metadata["source_file"] == "whetstone.c"

    jpeg = packages["jpeg"]
    assert jpeg.fuego_name == "Functional.jpeg"
    assert jpeg.category == "functional"
    assert jpeg.version == "10"
    assert jpeg.build_system == "autotools"
    assert jpeg.toolchain_required is True
    assert jpeg.sha256 == (
        "8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5"
    )
    assert jpeg.url == "https://www.ijg.org/files/jpegsrc.v10.tar.gz"
    assert "testorig.jpg" in jpeg.metadata["test_files"]

    linpack = packages["linpack"]
    assert linpack.fuego_name == "Benchmark.linpack"
    assert linpack.category == "benchmark"
    assert linpack.version == "2009-08-27"
    assert linpack.source_type == "file"
    assert linpack.build_system == "custom"
    assert linpack.toolchain_required is True
    assert linpack.sha256 == (
        "a63f2ec86512959f1fd926bfafb85905b2d7b7402942ffae3af374d48745e97e"
    )
    assert linpack.url == "https://netlib.org/benchmark/linpackc.new"
    assert linpack.metadata["source_filename"] == "linpack.c"
    assert linpack.patches == (PatchSpec("linpack.c.patch", 0),)

    assert packages["tar"].fuego_name == "Functional.tar"
    assert packages["tar"].build_system == "none"
    assert packages["year2038"].fuego_name == "Functional.year2038"
    assert packages["year2038"].build_system == "none"
    hello = packages["hello_world"]
    assert hello.fuego_name == "Functional.hello_world"
    assert hello.version == "1.1"
    assert hello.build_system == "make"
    assert hello.sha256 == (
        "e1c8a92990ae0800fd49a3c8c2af43bef43f96621483aae30f234d160ecc75cc"
    )
    assert hello.metadata["artifacts"] == ["hello"]
    himeno = packages["himeno"]
    assert himeno.fuego_name == "Benchmark.himeno"
    assert himeno.category == "benchmark"
    assert himeno.version == "2.0"
    assert himeno.build_system == "make"
    assert himeno.sha256 == (
        "4ab68b6d982dfbd192a68ef4c603edb1504f2c49f9b19d2cf8ef16e7fba5c5fa"
    )
    assert himeno.metadata["artifacts"] == ["bmt"]
    croco = packages["croco"]
    assert croco.fuego_name == "Functional.croco"
    assert croco.version == "0.6.13"
    assert croco.build_system == "autotools"
    assert croco.sha256 == (
        "767ec234ae7aa684695b3a735548224888132e063f92db585759b422570621d4"
    )
    assert "src/.libs/libcroco-0.6.so.3" in croco.metadata["artifacts"]
    speex = packages["speex"]
    assert speex.fuego_name == "Functional.libspeex"
    assert speex.version == "1.2.1"
    assert speex.build_system == "autotools"
    assert speex.sha256 == (
        "4b44d4f2b38a370a2d98a78329fefc56a0cf93d1c1be70029217baae6628feea"
    )
    assert speex.metadata["artifacts"] == ["src/speexenc", "src/speexdec"]
    libogg = packages["libogg"]
    assert libogg.fuego_name == "Functional.libogg"
    assert libogg.version == "1.2.1"
    assert libogg.sha256 == speex.sha256
    assert libogg.metadata["tested_package"] == "speex"
    libtar = packages["libtar"]
    assert libtar.fuego_name == "Functional.libtar"
    assert libtar.version == "1.2.20"
    assert libtar.sha256 == (
        "3152fc61cf03c82efbf99645596efdadba297eac3e85a52ae189902a072c9a16"
    )
    assert "lib/.libs/libtar.so.0" in libtar.metadata["artifacts"]
    ebizzy = packages["ebizzy"]
    assert ebizzy.fuego_name == "Benchmark.ebizzy"
    assert ebizzy.version == "0.3"
    assert ebizzy.sha256 == (
        "77286029d6348f3d9b3f04eae1feadb5ad1ad07b9f688f4d9f002960862467f2"
    )
    assert ebizzy.metadata["artifacts"] == ["ebizzy"]
    stress = packages["stress"]
    assert stress.fuego_name == "Functional.stress"
    assert stress.version == "1.0.4"
    assert stress.sha256 == (
        "4e67b827a82e13b3d5f6ccd451d6d8bb1a12fa14c6865d1388c6eb69a7d67d22"
    )
    assert stress.metadata["artifacts"] == ["src/stress"]
    assert packages["nss"].fuego_name == "Functional.nss"
    assert packages["nss"].build_system == "none"
    linus_stress = packages["linus_stress"]
    assert linus_stress.fuego_name == "Functional.linus_stress"
    assert linus_stress.version == "1"
    assert linus_stress.sha256 == (
        "7c0d3137fc55582b40e3d6e42f37bf375f276f6e7eb4e83a5b367d087dc1a566"
    )
    assert linus_stress.metadata["artifacts"] == ["linus_stress"]
    tiobench = packages["tiobench"]
    assert tiobench.fuego_name == "Benchmark.tiobench"
    assert tiobench.version == "0.3.3"
    assert tiobench.sha256 == (
        "8ad011059a35ac70cdb5e3d3999ceee44a8e8e9078926844b0685b7ea9db2bcc"
    )
    assert tiobench.patches == (
        PatchSpec("tiobench-fix-conflicting-types.patch", 1),
    )
    assert packages["brctl"].fuego_name == "Functional.brctl"
    assert packages["brctl"].build_system == "none"
    ipv6connect = packages["ipv6connect"]
    assert ipv6connect.fuego_name == "Functional.ipv6connect"
    assert ipv6connect.version == "1"
    assert ipv6connect.sha256 == (
        "253e7b16b2f260cb067cf50a243a0137277fa5db2105f268af82ec5e208ec407"
    )
    assert ipv6connect.metadata["artifacts"] == ["ipv6connect"]
    nbench = packages["nbench_byte"]
    assert nbench.fuego_name == "Benchmark.nbench_byte"
    assert nbench.version == "2.2.3"
    assert nbench.build_system == "make"
    assert nbench.sha256 == (
        "723dd073f80e9969639eb577d2af4b540fc29716b6eafdac488d8f5aed9101ac"
    )
    assert nbench.metadata["artifacts"] == ["nbench"]
    assert nbench.patches == (PatchSpec("nbench.Makefile.patch", 0),)
    tiff = packages["tiff"]
    assert tiff.fuego_name == "Functional.tiff"
    assert tiff.version == "4.7.1"
    assert tiff.build_system == "autotools"
    assert tiff.sha256 == (
        "f698d94f3103da8ca7438d84e0344e453fe0ba3b7486e04c5bf7a9a3fabe9b69"
    )
    assert "tools/tiff2bw" in tiff.metadata["artifacts"]
    linaro = packages["functional_linaro"]
    assert linaro.fuego_name == "Functional.linaro"
    assert linaro.category == "functional"
    assert linaro.version == "2026.09.02"
    assert linaro.url == "https://github.com/Linaro/test-definitions.git"
    assert linaro.source_type == "git"
    assert linaro.git_ref == "2026.09.02"
    assert linaro.git_commit == "b8dff53b93a905353ef61e1ad2358e1c7dc280a5"
    assert linaro.sha256 is None
    assert linaro.build_system == "custom"
    assert linaro.toolchain_required is False
