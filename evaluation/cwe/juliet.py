"""Read the fixed, method-local teaching subset of SARD 111 (Juliet Java 1.3)."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree
from zipfile import ZipFile

from tree_sitter import Parser

from jstring.languages import grammar

SHA256 = "d985f4177c2bcd7b03455a05c1c8f2e755f55c9eb250accd052f05f877347e60"
_DIRS = {369: "CWE369_Divide_by_Zero", 476: "CWE476_NULL_Pointer_Dereference"}
_POINT = ("binary_if", "deref_after_check", "null_check_after_deref")
_FAMILIES = {
    369: ("int_random_divide", "int_random_modulo", "int_zero_divide", "int_zero_modulo"),
    476: ("Integer", "String", "StringBuilder", "int_array", *_POINT),
}


class _Member(NamedTuple):
    file: str
    cwe: int
    family: str
    variant: str


@dataclass(frozen=True)
class Case:
    """One method in the original ZIP member. Offsets are half-open UTF-8 bytes."""

    file: str
    source: bytes = field(repr=False)
    cwe: int
    variant: str
    family: str
    method: str
    label: bool
    start: int
    end: int
    flaw_lines: tuple[int, ...] = ()

    @property
    def start_line(self) -> int:
        return self.source.count(b"\n", 0, self.start) + 1

    @property
    def end_line(self) -> int:
        return self.source.count(b"\n", 0, self.end) + 1


def _frame():
    # 01–17 keep the operation in the labeled method. 31 copies its value
    # within that method and exists only for the source/sink templates.
    for cwe, families in _FAMILIES.items():
        directory = _DIRS[cwe]
        for family in families:
            subdir = ""
            if cwe == 369:
                subdir = "s03/" if family.startswith("int_random_") else "s04/"
            variants = range(1, 18) if family in _POINT else (*range(1, 18), 31)
            for number in variants:
                variant = f"{number:02}"
                name = f"{directory}__{family}_{variant}.java"
                file = f"Java/src/testcases/{directory}/{subdir}{name}"
                yield name, _Member(file, cwe, family, variant)


def _manifest(raw: bytes, frame: dict[str, _Member]) -> tuple[dict, dict]:
    # The pinned release has stray </testcase> tags on lines 50084 and
    # 66737 (CWE190 and CWE191). Parse each target block strictly in isolation.
    stats = {str(cwe): {"manifest_testcases": 0, "manifest_files": 0} for cwe in _DIRS}
    stats["369"].update(integer_testcases=0, float_testcases=0)
    labels = {}
    total = 0
    for match in re.finditer(rb"<testcase>.*?</testcase>", raw, re.DOTALL):
        total += 1
        block = match.group()
        if b"CWE369_" not in block and b"CWE476_" not in block:
            continue
        files = ElementTree.fromstring(block).findall("file")
        name = files[0].attrib["path"]
        cwe = name[3:6]
        bucket = stats[cwe]
        bucket["manifest_testcases"] += 1
        bucket["manifest_files"] += len(files)
        if cwe == "369":
            kind = name.split("__", 1)[1].split("_", 1)[0]
            bucket[{"int": "integer_testcases", "float": "float_testcases"}[kind]] += 1
        if name not in frame:
            continue
        if len(files) != 1 or name in labels:
            raise ValueError(f"expected one unique single-file testcase for {name}")
        flaws = files[0].findall("flaw")
        lines = tuple(int(f.attrib["line"]) for f in flaws)
        expected = 1 if frame[name].family in _POINT else 2
        if len(set(lines)) != expected or len(lines) != expected or any(
            not f.attrib["name"].startswith(f"CWE-{cwe}:") for f in flaws
        ):
            raise ValueError(f"missing or inconsistent flaw metadata for {name}")
        labels[name] = lines
    if labels.keys() != frame.keys() or total != raw.count(b"<testcase>"):
        raise ValueError("incomplete Juliet manifest or selected testcase missing")
    return labels, {
        "manifest_testcases": total,
        "manifest_extra_closing_tags": raw.count(b"</testcase>") - total,
        "by_cwe": stats,
    }


def _methods(parser: Parser, member: _Member, source: bytes, lines: tuple[int, ...]):
    # Juliet's good() only dispatches to the individually labeled methods.
    # Fix their expected names by template, including methods with no operation.
    file, cwe, family, variant = member
    single_pair = variant in {"01", "12", "16", "17", "31"}
    if family in _POINT:
        negatives = ("good1",) if single_pair else ("good1", "good2")
    else:
        negatives = ("goodG2B", "goodB2G") if single_pair else (
            "goodG2B1", "goodG2B2", "goodB2G1", "goodB2G2",
        )
    root = parser.parse(source).root_node
    classes = [node for node in root.named_children if node.type == "class_declaration"]
    if root.has_error or len(classes) != 1:
        raise ValueError(f"invalid Java test class in {file}")
    body = classes[0].child_by_field_name("body")
    methods = {}
    for node in body.named_children:
        if node.type != "method_declaration":
            continue
        name = node.child_by_field_name("name").text.decode()
        if name.startswith(("bad", "good")):
            if name in methods:
                raise ValueError(f"duplicate method in {file}")
            methods[name] = node
    if methods.keys() != {"bad", "good", *negatives}:
        raise ValueError(f"unexpected Juliet method set in {file}")
    for name, node in methods.items():
        if name == "good":
            continue
        label = name == "bad"
        case = Case(file, source, cwe, variant, family, name, label,
                    node.start_byte, node.end_byte, lines if label else ())
        if any(not case.start_line <= line <= case.end_line for line in case.flaw_lines):
            raise ValueError(f"manifest flaw outside bad method in {file}")
        yield case


def _counts(cases: list[Case]) -> dict:
    positive = sum(case.label for case in cases)
    return {
        "selected_files": len({case.file for case in cases}),
        "selected_methods": len(cases),
        "positive": positive,
        "negative": len(cases) - positive,
        "flaw_lines": sum(len(case.flaw_lines) for case in cases),
    }


def load_juliet(path: Path) -> tuple[list[Case], dict]:
    """Verify and read one immutable snapshot, without extracting or running Java."""
    with path.open("rb") as stream:
        data = stream.read(76_798_417 + 1)  # Published ZIP length plus one byte for oversized inputs.
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Juliet Java 1.3 ZIP SHA-256 mismatch")
    frame = dict(_frame())
    parser = Parser(grammar("java"))
    cases = []
    with ZipFile(BytesIO(data)) as archive:
        labels, stats = _manifest(archive.read("Java/manifest.xml"), frame)
        for name, member in frame.items():
            cases.extend(_methods(parser, member, archive.read(member.file), labels[name]))
    for cwe, bucket in stats["by_cwe"].items():
        bucket.update(_counts([case for case in cases if case.cwe == int(cwe)]))
    stats.update(archive_sha256=SHA256, **_counts(cases))
    for attr in ("family", "variant"):
        groups = {}
        for case in cases:
            groups.setdefault(getattr(case, attr), []).append(case)
        stats[f"by_{attr}"] = {key: _counts(group) for key, group in sorted(groups.items())}
    return cases, stats
