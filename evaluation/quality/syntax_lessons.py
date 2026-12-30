"""Fixed SARD 111 classroom inventory. No execution or predictions."""
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import tree_sitter_java
from tree_sitter import Language, Parser

from evaluation.cwe import scenarios, suite

SHA256 = "d985f4177c2bcd7b03455a05c1c8f2e755f55c9eb250accd052f05f877347e60"
GROUPS = (193, 252, 253, 390, 395, 396, 397, 398, 478, 481, 482, 483,
          484, 486, 561, 563, 570, 571, 584, 597, 681)
RESULT = Path(__file__).parent / "results/syntax_lessons/registration.json"


def _methods(root):
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "method_declaration":
            yield node
        stack.extend(reversed(node.named_children))


def _case(case, roots):
    reasons = set()
    if len(roots) != 1:
        reasons.add("multiple_files")
    variant = scenarios.variant(case)
    if not variant:
        reasons.add("unknown_variant")
    groups = scenarios.scenario_groups(case, roots)
    files = []
    for i, (member, root) in enumerate(zip(case.files, roots, strict=True)):
        classes = [n for n in root.named_children if n.type == "class_declaration"]
        if root.has_error or len(classes) != 1:
            reasons.add("ambiguous_class")
        body = classes[0].child_by_field_name("body") if len(classes) == 1 else None
        methods = []
        seen = set()
        for node in _methods(root):
            field = node.child_by_field_name("name")
            name = field.text.decode() if field else ""
            direct = (name and name not in seen and node.parent == body
                      and node.child_by_field_name("body") is not None)
            if not direct:
                reasons.add("ambiguous_declaration")
            seen.add(name)
            label = None
            if re.fullmatch(r"bad|good[1-5]", name):
                if direct and groups.get(name) == ((i, node.start_byte),):
                    label = name == "bad"
                else:
                    reasons.add("ambiguous_entry")
            elif name in groups:
                reasons.add("non_numbered_entry")
            methods.append(dict(name=name, label=label, start_byte=node.start_byte,
                                end_byte=node.end_byte, start_line=node.start_point.row + 1,
                                end_line=node.end_point.row + 1))
        files.append(dict(lines=list(member.lines), methods=methods))
    positive = [(i, m) for i, f in enumerate(files) for m in f["methods"] if m["label"] is True]
    if len(positive) != 1:
        reasons.add("positive_not_unique")
    if not any(m["label"] is False for f in files for m in f["methods"]):
        reasons.add("missing_numbered_negative")
    marks = [(i, line) for i, f in enumerate(files) for line in f["lines"]]
    if not marks:
        reasons.add("missing_annotation")
    elif len(positive) != 1 or not all(
            i == positive[0][0] and positive[0][1]["start_line"] <= line <= positive[0][1]["end_line"]
            for i, line in marks):
        reasons.add("annotation_unconfirmed")
    return dict(number=case.number, family=scenarios.family(case), variant=variant,
                files=files, reasons=sorted(reasons))


def _group(code, rows):
    reasons = Counter(reason for row in rows for reason in row["reasons"])
    if not rows:
        reasons["empty_group"] = 1
    labels = [m["label"] for row in rows for f in row["files"] for m in f["methods"]]
    counts = dict(cases=len(rows), single_file=sum(len(r["files"]) == 1 for r in rows),
                  multiple_files=sum(len(r["files"]) > 1 for r in rows),
                  families=len({r["family"] for r in rows}),
                  variants=len({r["variant"] for r in rows}),
                  positive=labels.count(True), negative=labels.count(False),
                  unlabeled=labels.count(None))
    return dict(cwe=code, eligible=not reasons, reasons=dict(reasons), counts=counts, cases=rows)


def register(path: Path):
    parser = Parser(Language(tree_sitter_java.language()))
    rows = {code: [] for code in GROUPS}
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256 or suite.juliet.SHA256 != SHA256:
            raise ValueError("unexpected SARD 111 archive")
        stream.seek(0)
        with ZipFile(stream) as archive:
            cases, _ = suite._index(archive)
            for case in cases:
                if case.cwe in rows:
                    roots = tuple(parser.parse(archive.read(m.path)).root_node for m in case.files)
                    rows[case.cwe].append(_case(case, roots))
    return dict(sard=111, archive_sha256=SHA256,
                groups=[_group(code, items) for code, items in rows.items()])


def verify(path: Path, result: Path = RESULT):
    if result.read_bytes() != (json.dumps(register(path), sort_keys=True, indent=2) + "\n").encode():
        raise ValueError("registration mismatch")


if __name__ == "__main__":
    source = Path(os.environ["JULIET_JAVA_ZIP"])
    if sys.argv[1:] == ["--verify"]:
        verify(source)
    elif len(sys.argv) == 1:
        print(json.dumps(register(source), sort_keys=True, indent=2))
    else:
        raise SystemExit("expected no arguments or --verify")
