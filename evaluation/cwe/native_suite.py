"""Read only the two fixed single-file teaching subsets of SARD #112."""
from __future__ import annotations

from collections import Counter
from hashlib import file_digest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from .suite import Member, SuiteCase

SHA256 = "ada9d7e1c323d283446df3f55bdee0d00bda1fed786785fe98764d58688f38eb"
SUITE = "https://samate.nist.gov/SARD/test-suites/112"
_COUNTS = {"c": {570: 16, 571: 16}, "cpp": {390: 18, 396: 54, 397: 20}}


def _index(archive, lang):
    """Join by basename. Keep the one-based manifest order as a stable key."""
    expected = _COUNTS[lang]
    prefixes = tuple(f"CWE{n}_" for n in expected)
    paths = {}
    for path in archive.namelist():
        name = path.rsplit("/", 1)[-1]
        if path.startswith("C/testcases/") and name.startswith(prefixes) and name.endswith("." + lang):
            if name in paths:
                raise ValueError("duplicate teaching file")
            paths[name] = path

    cases, total, marked = [], 0, 0
    with archive.open("C/manifest.xml") as manifest:
        for _, case in ElementTree.iterparse(manifest):
            if case.tag != "testcase":
                continue
            total += 1
            marked += int(case.find("file/flaw") is not None)
            files = case.findall("file")
            if len(files) == 1 and (path := paths.pop(files[0].get("path"), None)):
                flaw, = files[0].findall("flaw")
                cwe = int(path.rsplit("/", 1)[1].split("_")[0][3:])
                if not flaw.get("name", "").startswith(f"CWE-{cwe}:"):
                    raise ValueError("inconsistent native lesson label")
                member = Member(path, (int(flaw.get("line", "")),))
                cases.append(SuiteCase(total, cwe, (member,)))
            case.clear()
    if (total, marked) != (64_123, 64_099) or paths or Counter(c.cwe for c in cases) != expected:
        raise ValueError("incomplete native teaching corpus")
    return cases, dict(suite=SUITE, archive_sha256=SHA256, catalog_testcases=marked,
                       manifest_testcases=total, selected_cases=len(cases))


def read(path: Path, lang: str):
    if lang not in _COUNTS:
        raise ValueError("expected c or cpp")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("Juliet C/C++ 1.3 ZIP SHA-256 mismatch")
        stream.seek(0)
        with ZipFile(stream) as archive:
            cases, meta = _index(archive, lang)
            sources = [archive.read(c.files[0].path) for c in cases]
    return cases, sources, meta
