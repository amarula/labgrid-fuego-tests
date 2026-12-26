# SPDX-License-Identifier: Apache-2.0
"""Shared build and runtime helpers for the migrated OpenSSL tests."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from fuego.helpers.architecture import openssl_target
from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.toolchain import ToolchainEnvironment

OPENSSL_TEST_PROGRAMS = (
    "bftest",
    "bntest",
    "casttest",
    "destest",
    "dhtest",
    "dsatest",
    "ecdsatest",
    "ectest",
    "evp_test",
    "exptest",
    "hmactest",
    "ideatest",
    "igetest",
    "mdc2test",
    "rand_status_test",
    "rc2test",
    "rc4test",
    "rsa_test",
    "sha_test",
)
EVP_TEST_DATA = "test/recipes/30-test_evp_data/evpmd_sha.txt"
EVP_TEST_DATA_NAME = Path(EVP_TEST_DATA).name


@dataclass(frozen=True)
class OpenSslBuild:
    """Host build artifacts for the OpenSSL benchmark and functional tests."""

    source_dir: Path
    version: str
    openssl: Path
    bin_dir: Path
    lib_dir: Path
    data_dir: Path


def _host_perl() -> str:
    for candidate in ("/usr/bin/perl",):
        if Path(candidate).is_file():
            return candidate
    perl = shutil.which("perl")
    if not perl:
        raise BuildError("OpenSSL build requires a host Perl interpreter")
    return perl


def _strip_command(toolchain: ToolchainEnvironment) -> str:
    cross_compile = toolchain.get("CROSS_COMPILE")
    if cross_compile:
        return f"{cross_compile}strip"
    strip = toolchain.get("STRIP")
    if strip:
        return strip
    return "strip"


def build_openssl(
    context: BuildContext,
    package: PackageSpec,
    *,
    with_tests: bool = False,
) -> OpenSslBuild:
    """Cross-compile OpenSSL 4.x for the target architecture."""
    source_dir = context.prepare(package)
    toolchain = context.toolchain
    if toolchain is None:
        raise BuildError("OpenSSL build requires a toolchain environment")
    try:
        configure_target = openssl_target(toolchain)
    except ValueError as exc:
        raise BuildError(str(exc)) from exc

    configure_args = [
        configure_target,
        "--prefix=/usr/local",
        "--openssldir=/etc/ssl",
        "shared",
        "no-docs",
    ]
    if not with_tests:
        configure_args.append("no-tests")
    context.run(
        [_host_perl(), "./Configure", *configure_args],
        cwd=source_dir,
        env={"CROSS_COMPILE": ""},
    )
    if with_tests:
        context.make(["build_generated"], cwd=source_dir)
        context.make(
            [
                "apps/openssl",
                "providers/legacy.so",
                *(f"test/{program}" for program in OPENSSL_TEST_PROGRAMS),
            ],
            cwd=source_dir,
        )
    else:
        context.make([], cwd=source_dir)

    stage_dir = context.workdir / "stage"
    bin_dir = stage_dir / "bin"
    lib_dir = stage_dir / "lib"
    data_dir = stage_dir / "data"
    for directory in (bin_dir, lib_dir, data_dir):
        directory.mkdir(parents=True, exist_ok=True)

    staged_paths: list[Path] = []
    openssl = context.stage_files(
        ["apps/openssl"],
        bin_dir,
        base_dir=source_dir,
    )[0]
    staged_paths.append(openssl)
    libs = context.stage_files(
        ["libcrypto.so.4", "libssl.so.4"],
        lib_dir,
        base_dir=source_dir,
    )
    staged_paths.extend(libs)
    legacy = context.stage_files(
        ["providers/legacy.so"],
        lib_dir / "ossl-modules",
        base_dir=source_dir,
    )[0]
    staged_paths.append(legacy)

    if with_tests:
        for program in OPENSSL_TEST_PROGRAMS:
            source = source_dir / "test" / program
            if not source.is_file():
                raise BuildError(
                    f"OpenSSL test program was not built: {source}"
                )
            destination = bin_dir / program
            shutil.copy2(source, destination)
            staged_paths.append(destination)
        data_source = source_dir / EVP_TEST_DATA
        if not data_source.is_file():
            raise BuildError(f"OpenSSL EVP test data missing: {data_source}")
        data_destination = data_dir / EVP_TEST_DATA_NAME
        shutil.copy2(data_source, data_destination)
        staged_paths.append(data_destination)

    strip = _strip_command(toolchain)
    for path in staged_paths:
        if path.is_file() and path.stat().st_mode & 0o111:
            context.run([strip, "--strip-unneeded", str(path)], cwd=stage_dir)

    return OpenSslBuild(
        source_dir=source_dir,
        version=package.version,
        openssl=openssl,
        bin_dir=bin_dir,
        lib_dir=lib_dir,
        data_dir=data_dir,
    )
