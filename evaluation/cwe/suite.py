"""Read-only index of the complete SARD 111 teaching suite (Juliet Java 1.3)."""
from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from . import juliet

_NATIVE = ("JNITest.dll", "libJNITest.so")
_EXPECTED = {
    "manifest_testcases": 28_881,
    "manifest_extra_closing_tags": 2,
    "manifest_files": 46_179,
    "excluded_non_java": list(_NATIVE),
    "java_files": 46_177,
    "cwes": 112,
    "flaws": 37_277,
    "cases_without_flaws": 3_455,
}


@dataclass(frozen=True, slots=True)
class Member:
    """ZIP path and original one-based flaw lines, including repeated annotations."""

    path: str
    lines: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class SuiteCase:
    """One-based manifest order. An unannotated case has no negative label."""

    number: int
    cwe: int
    files: tuple[Member, ...]


def _index(archive: ZipFile) -> tuple[tuple[SuiteCase, ...], dict]:
    # The manifest uses basenames. Unlisted drivers may share a basename,
    # but each listed Java file must resolve exactly once in both directions.
    paths: dict[str, str | None] = {}
    for path in archive.namelist():
        if path.endswith(".java"):
            name = path.rsplit("/", 1)[-1]
            paths[name] = None if name in paths else path

    raw = archive.read("Java/manifest.xml")
    cases = []
    excluded = []
    # Two unmatched </testcase> tags prevent parsing the document as a whole.
    # Parse complete blocks individually and account for every opening tag below.
    blocks = re.finditer(rb"<testcase>.*?</testcase>", raw, re.DOTALL)
    for number, match in enumerate(blocks, 1):
        try:
            block = ElementTree.fromstring(match.group())
        except ElementTree.ParseError as exc:
            raise ValueError(f"malformed Juliet testcase {number}") from exc
        members = []
        for file in block.findall("file"):
            name = file.get("path", "")
            if number == 1 and name in _NATIVE and not len(file):
                excluded.append(name)
                continue
            path = paths.pop(name, None)
            if path is None:
                raise ValueError(f"missing, ambiguous or repeated Juliet member: {name!r}")
            lines = tuple(int(flaw.get("line", "")) for flaw in file.findall("flaw"))
            members.append(Member(path, lines))
        if not members:
            raise ValueError(f"no Java file in Juliet testcase {number}")
        prefix = re.match(r"CWE(\d+)_", members[0].path.rsplit("/", 1)[-1])
        if prefix is None:
            raise ValueError(f"missing CWE prefix in {members[0].path}")
        cases.append(SuiteCase(number, int(prefix[1]), tuple(members)))

    java_files = sum(len(case.files) for case in cases)
    flaws = sum(len(file.lines) for case in cases for file in case.files)
    totals = {"testcase": len(cases), "file": java_files + len(excluded), "flaw": flaws}
    for tag, count in totals.items():
        if len(re.findall(rb"<" + tag.encode() + rb"\b", raw)) != count:
            raise ValueError(f"incomplete Juliet manifest: unaccounted <{tag}>")
    summary = {
        "manifest_testcases": len(cases),
        "manifest_extra_closing_tags": raw.count(b"</testcase>") - len(cases),
        "manifest_files": totals["file"],
        "excluded_non_java": excluded,
        "java_files": java_files,
        "cwes": len({case.cwe for case in cases}),
        "flaws": flaws,
        "cases_without_flaws": sum(not any(f.lines for f in case.files) for case in cases),
    }
    for key, expected in _EXPECTED.items():
        if summary[key] != expected:
            raise ValueError(f"unexpected Juliet {key}: {summary[key]!r}, expected {expected!r}")
    return tuple(cases), summary


def _out_of_range(archive: ZipFile, cases: tuple[SuiteCase, ...]) -> list[dict]:
    issues = []
    for case in cases:
        for file in case.files:
            if file.lines:
                length = len(archive.read(file.path).splitlines())
                for line in file.lines:
                    if not 1 <= line <= length:
                        issues.append({"case": case.number, "path": file.path,
                                       "line": line, "source_lines": length})
    return issues


@contextmanager
def open_suite(path: Path) -> Iterator[tuple[ZipFile, tuple[SuiteCase, ...], dict]]:
    """Verify the pinned archive and yield its open reader, ordered index and JSON summary.

    Read source bytes on demand with archive.read(member.path) inside this context.
    No files are extracted and no source text is kept in the index.
    """
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != juliet.SHA256:
            raise ValueError("Juliet Java 1.3 ZIP SHA-256 mismatch")
        stream.seek(0)
        with ZipFile(stream) as archive:
            cases, summary = _index(archive)
            summary.update(archive_sha256=juliet.SHA256, out_of_range_flaws=_out_of_range(archive, cases))
            yield archive, cases, summary
