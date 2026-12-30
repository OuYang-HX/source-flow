"""Freeze SARD 111 Java 617 teaching labels independently of predictions."""
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZipFile

import tree_sitter_java
from tree_sitter import Language, Parser

from evaluation.cwe import scenarios, suite

SHA256 = "d985f4177c2bcd7b03455a05c1c8f2e755f55c9eb250accd052f05f877347e60"


def _case(case, root):
    family, variant = scenarios.family(case), scenarios.variant(case)
    groups = scenarios.scenario_groups(case, (root,))
    expected = {"bad", "good1"}
    if variant not in {"01", "12", "16", "17"}:
        expected.add("good2")
    if set(groups) != expected or any(len(v) != 1 for v in groups.values()):
        raise ValueError(f"unexpected teaching groups in {case.number}")
    names = expected | {"good", "main"}
    if variant == "08":
        names.update({"privateReturnsTrue", "privateReturnsFalse"})
    methods = []
    cls, = (n for n in root.named_children if n.type == "class_declaration")
    for node in cls.child_by_field_name("body").named_children:
        if node.type != "method_declaration":
            continue
        name = node.child_by_field_name("name").text.decode()
        if name not in names or node.child_by_field_name("body") is None:
            raise ValueError(f"ambiguous declaration in {case.number}")
        names.remove(name)
        label = None
        if name in groups:
            if groups[name] != ((0, node.start_byte),):
                raise ValueError(f"entry mismatch in {case.number}")
            label = name == "bad"
        methods.append(dict(name=name, start_byte=node.start_byte, end_byte=node.end_byte,
                            start_line=node.start_point.row + 1, end_line=node.end_point.row + 1,
                            label=label))
    if names:
        raise ValueError(f"missing declarations in {case.number}")
    member, = case.files
    bad, = (m for m in methods if m["label"] is True)
    if len(member.lines) != 1 or not bad["start_line"] <= member.lines[0] <= bad["end_line"]:
        raise ValueError(f"manifest disagreement in {case.number}")
    return dict(number=case.number, path=member.path, family=family, variant=variant,
                flaw_line=member.lines[0], methods=methods)


def register(path: Path):
    parser = Parser(Language(tree_sitter_java.language()))
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256 or suite.juliet.SHA256 != SHA256:
            raise ValueError("unexpected SARD 111 archive")
        stream.seek(0)
        with ZipFile(stream) as archive:
            # open_suite also reads other categories to validate their line ranges.
            cases, _ = suite._index(archive)
            rows = []
            for case in cases:
                if case.cwe == 617:
                    member, = case.files
                    rows.append(_case(case, parser.parse(archive.read(member.path)).root_node))
    grid = {(family, f"{i:02}") for family in ("false", "length") for i in range(1, 18)}
    if len(rows) != len(grid) or {(r["family"], r["variant"]) for r in rows} != grid:
        raise ValueError("incomplete or duplicate family/variant grid")
    labels = [m["label"] for r in rows for m in r["methods"]]
    return dict(sard=111, cwe=617, archive_sha256=SHA256, cases=rows,
                counts=dict(positive=labels.count(True), negative=labels.count(False),
                            unlabeled=labels.count(None)))


if __name__ == "__main__":
    print(json.dumps(register(Path(os.environ["JULIET_JAVA_ZIP"])), indent=2, sort_keys=True))
