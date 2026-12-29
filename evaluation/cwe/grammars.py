"""Load only the pinned prebuilt grammars for the ArkTS and SQL exercises."""

from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import platform
import tarfile


# Constants are from the upstream npm tarballs, not the project under review.
# Archive validation precedes both tar parsing and dynamic library loading.
ARCHIVES = {
    "arkts": (
        "https://registry.npmjs.org/tree-sitter-arkts/-/tree-sitter-arkts-0.3.0.tgz",
        "5dfe999cd6f43c85ee20e68db7fc6d6e28e7616b5692cbacb08a5c106b8ff9a4",
    ),
    "sql": (
        "https://registry.npmjs.org/@ast-grep/lang-sql/-/lang-sql-0.0.9.tgz",
        "c795077657cbb38072e447f428d696ee046d499fd71fb01a1fef5160b90c22a7",
    ),
}
_PLATFORMS = {
    ("Linux", "x86_64"): ("linux-x64", "Linux-X64"),
    ("Windows", "amd64"): ("win32-x64", "Windows-X64"),
    ("Windows", "x86_64"): ("win32-x64", "Windows-X64"),
    ("Darwin", "arm64"): ("darwin-arm64", "macOS-ARM64"),
}


def _member(language, system, arch):
    try:
        ark, sql = _PLATFORMS[system, arch.lower()]
    except KeyError as exc:
        raise ValueError(f"no pinned grammar pair for {system} {arch}") from exc
    if language == "arkts":
        return f"package/prebuilds/{ark}/tree-sitter-arkts.node"
    if language == "sql":
        return f"package/prebuilds/prebuild-{sql}/parser.so"
    raise ValueError("unknown custom grammar")


def _library(language, directory):
    url, digest = ARCHIVES[language]
    src = Path(directory) / f"{language}.tgz"
    try:
        with src.open("rb") as file:
            raw = file.read(4 * 1024 * 1024)
    except FileNotFoundError as exc:
        raise ValueError(f"expected {src.name} under CWE_GRAMMARS, from {url}") from exc
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"{src.name} SHA-256 mismatch, expected {digest} from {url}")
    member = _member(language, platform.system(), platform.machine())
    with tarfile.open(fileobj=BytesIO(raw), mode="r:gz") as archive:
        item = archive.getmember(member)
        if not item.isfile() or not 0 < item.size <= 8 * 1024 * 1024:
            raise ValueError("invalid grammar member")
        return archive.extractfile(item).read()


def arguments(language, temp):
    """The caller owns a fresh temporary directory. Do not read project configs."""
    if language not in ARCHIVES:
        return []
    directory = os.environ.get("CWE_GRAMMARS")
    if not directory:
        raise ValueError("set CWE_GRAMMARS to the directory containing arkts.tgz and sql.tgz")
    extension = "ets" if language == "arkts" else "sql"
    library = "grammar.node" if language == "arkts" else "grammar.so"
    (temp / library).write_bytes(_library(language, directory))
    config = temp / "sgconfig.yml"
    spec = ("ruleDirs: []\ncustomLanguages:\n"
            f"  {language}:\n    libraryPath: ./{library}\n"
            f"    languageSymbol: tree_sitter_{language}\n    extensions: [{extension}]\n")
    if language == "sql":
        spec += "    expandoChar: _\n"
    config.write_bytes(spec.encode())
    return ["--config", str(config.resolve()), "--custom-languages", "allow"]
