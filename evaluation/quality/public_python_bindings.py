"""Offline agreement with explicit mypy annotations. Never load the fixture as Python."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns

from tree_sitter import Language, Parser
import tree_sitter_python


REVISION = "df05f05555ee62dbdb9960c64cad186172e92be1"
SOURCE = "check-possibly-undefined.test"
DIGESTS = {
    SOURCE: "e8d9e30284391c3d6d07efcc9b4857ea6ab8e5bc777219ca07564a3c7134c768",
    "LICENSE": "de341f6e031d021aab9eb27bdf713cc6fb844dee832ef3bcd4688bff5517220b",
}
ENGINE = "cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0"
FROZEN = "4edecdbf4854b11b63ba1422a272d0a0c9082f88f76d11dac37b9a5948ab38d4"
POLICY = "mypy-1.18.2-explicit-python-reads-v1"
FACTS = ("initialization", "binding")
LABELS = ("possibly-undefined", "used-before-def", "other-error", "silent", "suppressed")
FILE = "subject.py"


def _digest(value):
    return sha256(value).hexdigest()


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def engine_digest(directory):
    """Same relative names and normalized bytes as evaluation.cwe.replay.engine_digest."""
    h = sha256()
    for path in sorted(directory.rglob("*.py"), key=lambda p: p.relative_to(directory).as_posix()):
        name = path.relative_to(directory).as_posix()
        h.update(_encode([name, _digest(path.read_text(encoding="utf-8").encode())]) + b"\n")
    return h.hexdigest()


def _cases(data):
    lines = data.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if re.fullmatch(rb"\[case \w+\]", line.strip())]
    if not starts or starts[0] or len({lines[i].strip() for i in starts}) != len(starts):
        raise ValueError("unexpected or repeated case header")
    for case, first in enumerate(starts, 1):
        last = starts[case] if case < len(starts) else len(lines)
        boundary = last
        for i in range(first + 1, last):
            item = lines[i].strip()
            if re.fullmatch(rb"\[(typing|builtins) [^\]]+\]", item):
                boundary = min(i, boundary)
            elif item.startswith((b"[file ", b"[out", b"[case ")) or (i >= boundary and item):
                raise ValueError("unsupported fixture section")
        yield case, first + 1, lines[first], lines[first + 1:boundary], lines[boundary:last]


def _walk(root):
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def _role(identifier):
    """Restrict a diagnostic to the name in read position, including bare callees."""
    node = identifier
    while node.parent:
        parent = node.parent
        kind = parent.type
        if kind in {"type", "parameters", "lambda_parameters", "decorator"}:
            return "header"
        if kind in {"import_statement", "import_from_statement", "global_statement", "nonlocal_statement"}:
            return "declaration"
        if kind in {"function_definition", "class_definition", "lambda"}:
            return "read" if parent.child_by_field_name("body") == node else "header"
        if (kind == "attribute" and parent.child_by_field_name("attribute") == node
                or kind == "keyword_argument" and parent.child_by_field_name("name") == node):
            return "label"
        if (kind in {"assignment", "for_statement", "for_in_clause"}
                and parent.child_by_field_name("left") == node
                and node.type in {"identifier", "list_pattern", "pattern_list", "tuple_pattern",
                                  "list_splat_pattern", "dictionary_splat_pattern"}):
            return "write"
        if kind == "as_pattern_target":
            return "write"
        node = parent
    return "read"


def _scope(node):
    while node:
        if node.type in {"module", "function_definition", "class_definition", "lambda"}:
            return node.type
        node = node.parent
    raise ValueError("missing owner")


def _reference(comment):
    """Recognize only explicit upstream markers. Never assign labels by code pattern."""
    comment = comment.removeprefix(b"#").strip()
    if comment.startswith(b"E:"):
        names = re.findall(rb'"([^"]+)"', comment)
        if len(names) != 1:
            raise ValueError("unrecognized diagnostic")
        if comment.endswith(b"may be undefined"):
            return "possibly-undefined", names[0], "diagnostic"
        if comment.endswith(b"is used before definition"):
            return "used-before-def", names[0], "diagnostic"
        return "other-error", names[0], "deleted" if b"deleted" in comment else "other"
    if comment.startswith(b"No error") or comment == b"OK":
        return "silent", None, "explicit"
    if comment.startswith(b"No ") and b" error" in comment:
        return "suppressed", None, "untyped" if b"untyped" in comment else "other-check"
    if comment.startswith(b"We ") and b"first occurrence" in comment:
        return "suppressed", None, "first-only"
    if comment.startswith(b"We ") and b"not detect" in comment:
        return "suppressed", None, "known-gap"
    return None, None, None


def _line(row, raw, identifiers, comment, previous, parse_error):
    code = raw[:comment.start_point.column].strip() if comment else raw.strip()
    annotation = comment.text if comment else b""
    label, name, detail = _reference(annotation)
    reads = [node for node in identifiers if _role(node) == "read"]
    row.update(roles=Counter(_role(n) for n in identifiers))
    if label is None:
        if code:
            row["excluded"] = "unlabeled code"
        elif annotation.startswith(b"# flags:"):
            row["excluded"] = "flags"
        else:
            row["excluded"] = "comment" if annotation else "blank"
        return
    row.update(label=label, detail=detail, codeSha256=_digest(code))
    if b"false positive" in previous.lower():
        row["upstreamCaveat"] = True
    matches = [item for item in reads if name is None or item.text == name]
    if parse_error:
        row["excluded"] = "parse error"
    elif not code:
        row["excluded"] = "standalone marker"
    elif not reads:
        row["excluded"] = "header only" if "header" in row["roles"] else "no identifier read"
    elif len(matches) != 1:
        row["excluded"] = "ambiguous read" if matches else "missing named read"
    else:
        node = matches[0]
        row.update(scope=_scope(node), span=list(node.byte_range), column=node.start_point.column + 1)


def inventory(data):
    """A complete ledger of physical fixture lines, with no source fragments in the report."""
    parser = Parser(Language(tree_sitter_python.language()))
    records, cases = [], []
    for case, header, name, body, tail in _cases(data):
        source = b"".join(body)
        root = parser.parse(source).root_node
        names, comments = defaultdict(list), {}
        for item in _walk(root):
            if item.type == "identifier":
                names[item.start_point.row].append(item)
            if item.type == "comment":
                comments[item.start_point.row] = item
        records.append(dict(case=case, fixtureLine=header, excluded="case header"))
        current = []
        for i, line in enumerate(body):
            row = dict(case=case, fixtureLine=header + i + 1, line=i + 1)
            _line(row, line, names[i], comments.get(i), body[i - 1] if i else b"", root.has_error)
            current.append(row)
        records.extend(current)
        for i, line in enumerate(tail):
            records.append(dict(case=case, fixtureLine=header + len(body) + i + 1,
                                excluded="stub directive" if line.strip() else "blank"))
        cases.append(dict(case=case, fixtureLine=header, nameSha256=_digest(name.strip()),
                          sourceSha256=_digest(source), parseError=root.has_error, sourceLines=len(body),
                          stubDirective=bool(tail), imports=any(n.type in {"import_statement", "import_from_statement"}
                                                               for n in _walk(root)),
                          references=Counter(r["label"] for r in current if "label" in r),
                          selected=Counter(r["label"] for r in current if "span" in r)))
    if [row["fixtureLine"] for row in records] != list(range(1, len(data.splitlines()) + 1)):
        raise ValueError("line accounting mismatch")
    summary = {}
    for label in LABELS:
        marked = [r for r in records if r.get("label") == label]
        selected = [r for r in marked if "span" in r]
        summary[label] = dict(markers=len(marked), cases=len({r["case"] for r in marked}),
                              selected=len(selected), selectedCases=len({r["case"] for r in selected}),
                              distinctCode=len({r["codeSha256"] for r in selected}),
                              scopes=Counter(r["scope"] for r in selected),
                              excluded=Counter(r["excluded"] for r in marked if "excluded" in r))
    manifest = dict(policy=POLICY, revision=REVISION, sourceSha256=_digest(data), cases=cases, lines=records,
                    summary=summary, lineCount=len(records), caseCount=len(cases),
                    selected=sum("span" in r for r in records),
                    selectedCases=sum(bool(c["selected"]) for c in cases),
                    exclusions=Counter(r["excluded"] for r in records if "excluded" in r))
    manifest["sha256"] = _digest(_encode(manifest))
    return manifest


def load_fixture(directory):
    files = {}
    for name, expected in DIGESTS.items():
        data = (directory / name).read_bytes()
        if _digest(data) != expected:
            raise ValueError(f"wrong pinned file digest for {name}")
        files[name] = data
    manifest = inventory(files[SOURCE])
    if manifest["sha256"] != FROZEN:
        raise ValueError("frozen inventory changed")
    snippets = {case: b"".join(body) for case, _, _, body, _ in _cases(files[SOURCE])}
    return snippets, manifest


def classify(answer, fact, point):
    """Project an independent public fact, without reading the reference label."""
    if fact not in FACTS:
        raise ValueError(fact)
    span = dict(start=point["span"][0], end=point["span"][1])
    if (answer.get("file") != FILE or answer.get("language") != "python"
            or answer.get("byteOffset") != span or answer.get("line") != point["line"]):
        return "invalid", "incorrect public selection"
    item = answer.get("facts", {}).get(fact, {})
    if item.get("complete") is not True or item.get("reasons") != []:
        return "unknown", (item.get("reasons") or ["incomplete"])[0]
    if fact == "binding":
        if item.get("byteOffset") != span:
            return "invalid", "incorrect binding position"
        status = item.get("status")
        if status in {"assigned", "missing", "mixed"}:
            return status, None
        return "unknown", "missing binding decision"

    ids, uses = item.get("selectedUses"), item.get("uses")
    if not ids or not uses:
        return "unknown", "no exact selected use"
    selected = [u for u in uses if u["id"] in ids]
    if (len(ids) != len(set(ids)) or len(ids) != len(selected)
            or {u["id"] for u in selected} != set(ids)
            or any(u.get("byteOffset") != span or u.get("line") != point["line"] for u in selected)):
        return "invalid", "incorrect use position"
    statuses = set()
    for use in selected:
        status = use.get("status")
        if (use.get("reasons") != [] or status not in {"assigned", "mixed", "unassigned"}
                or use.get("definitelyInitialized") is not (status == "assigned")):
            return "unknown", "incomplete initialization evidence"
        statuses.add(status)
    if statuses == {"unassigned"}:
        return "missing", None
    return ("assigned" if statuses == {"assigned"} else "mixed"), None


def summarize(rows, all_cases):
    """Nonexclusive marker groups. Never merge facts or count a silent line as truth."""
    labels = {}
    for key in LABELS:
        group = [r for r in rows if r["label"] == key]
        cases, scopes = defaultdict(Counter), defaultdict(Counter)
        for item in group:
            status = item["status"]
            outcome = "review" if status in {"missing", "mixed"} else status
            cases[item["case"]][outcome] += 1
            scopes[item["scope"]][status] += 1
        labels[key] = dict(lines=len(group), cases=len(cases), status=Counter(r["status"] for r in group),
                           caseOutcomes=Counter("+".join(sorted(result)) for result in cases.values()),
                           byScope=dict(scopes),
                           unknown=Counter(r["reason"] for r in group if r["status"] == "unknown"))
    by_case = {}
    for case in all_cases:
        relevant = [row for row in rows if row["case"] == case["case"]]
        by_case[str(case["case"])] = {key: Counter(r["status"] for r in relevant if r["label"] == key)
                                      for key in LABELS if any(r["label"] == key for r in relevant)}
    return dict(labels=labels, byCase=by_case)


def evaluate(directory, *, expected_engine=ENGINE, reverse=False):
    snippets, manifest = load_fixture(directory)
    import jstring
    from jstring import Inspector

    module = Path(jstring.__file__).parent
    if engine_digest(module) != expected_engine:
        raise ValueError("analyzer digest mismatch")
    reports = {}
    selected = [row for row in manifest["lines"] if "span" in row]
    if reverse:
        selected.reverse()
    for fact in (reversed(FACTS) if reverse else FACTS):
        first, repeat, records = 0, 0, []
        for point in selected:
            item = {k: point[k] for k in ("case", "fixtureLine", "line", "span", "label", "detail", "scope")}
            try:
                start = perf_counter_ns()
                inspector = Inspector({FILE: snippets[point["case"]]})
                answer = inspector.at(FILE, *point["span"], facts=fact)
                middle = perf_counter_ns()
                replay = inspector.at(FILE, *point["span"], facts=fact)
                end = perf_counter_ns()
                first += middle - start
                repeat += end - middle
                item.update(answerSha256=_digest(_encode(answer)), repeatSha256=_digest(_encode(replay)),
                            evidence=answer["facts"][fact])
                status, reason = classify(answer, fact, point)
                if answer != replay:
                    status, reason = "unstable", "repeat mismatch"
            except Exception as exc:
                status, reason = "error", type(exc).__name__
            records.append(dict(item, status=status, reason=reason))
        records.sort(key=lambda r: r["fixtureLine"])
        reports[fact] = dict(rows=records, rowsSha256=_digest(_encode(records)),
                             firstMs=round(first / 1e6, 3), repeatMs=round(repeat / 1e6, 3),
                             **summarize(records, manifest["cases"]))
    if engine_digest(module) != expected_engine:
        raise ValueError("analyzer changed during replay")
    return dict(policy=POLICY, engineSha256=expected_engine, manifestSha256=manifest["sha256"],
                reverse=reverse, facts=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--mode", choices=("inventory", "evaluate"), default="inventory")
    parser.add_argument("--engine-sha256", default=ENGINE)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "inventory":
        _, report = load_fixture(args.directory)
        preview = {k: v for k, v in report.items() if k not in {"cases", "lines"}}
    else:
        report = evaluate(args.directory, expected_engine=args.engine_sha256, reverse=args.reverse)
        preview = {key: {k: v for k, v in item.items() if k not in {"rows", "byCase"}}
                   for key, item in report["facts"].items()}
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps(preview, sort_keys=True))
