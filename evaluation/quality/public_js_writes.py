"""Static registration and positional replay of one pinned ESLint classroom suite.

The provider's JavaScript is only ever UTF-8 data. Only predict imports
Inspector. No labels, rule code, runtime or plugin are passed to the analyzer.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path


REVISION = "e2772811a8595d161870835ff04822b25a2cdf45"
FIXTURE = "fb65553403d05b41e1ca61ab03bf9ab0c39480001b824107aa52985f7fbf7f7e"
LICENSE = "3b6be04f862a077a4b97929dbf247299360824d9365f8603c263769303ace18c"
INPUTS = "400ec2e9570a56f8430bbafe9dc1f07f03b1784674b7bcf340d4e759eca3c4f6"
LABELS = "6bcfbc35d92864d2ce0c70fc075189c036fab85d8dfa7c92ab47b8a3d61e6130"
FACTS = ("obligations", "uses")
FILE = "Example.js"
_FUNCTIONS = {"function_declaration", "function_expression", "arrow_function", "method_definition"}
_OWNERS = _FUNCTIONS | {"program", "class_static_block"}


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def digest(value):
    return sha256(encode(value)).hexdigest()


def _require(test, message):
    if not test:
        raise ValueError(message)


def _children(node):
    return [child for child in node.named_children if child.type != "comment"]


def _walk(node):
    yield node
    for child in _children(node):
        yield from _walk(child)


def _fields(node):
    _require(node.type == "object", "expected literal object")
    fields = {}
    for pair in _children(node):
        _require(pair.type == "pair", "computed property")
        key = pair.child_by_field_name("key")
        _require(key.type == "property_identifier" and key.text not in fields, "unexpected key")
        fields[key.text] = pair.child_by_field_name("value")
    return fields


def _literal(node):
    # Refuse substitutions, escapes and CR normalization. This fixture needs
    # none of them, so the raw bytes between the delimiters are exact.
    _require(node.type in {"string", "template_string"}
             and [c.type for c in node.named_children] == ["string_fragment"]
             and b"\r" not in node.text and b"\\" not in node.text, "non-literal fixture")
    return node.text[1:-1].decode("utf-8")


def _entries(root):
    statement = _children(root)[-1]
    call, = _children(statement)
    _require(call.type == "call_expression" and call.child_by_field_name("function").text == b"ruleTester.run",
             "unexpected test container")
    name, _, options = _children(call.child_by_field_name("arguments"))
    _require(_literal(name) == "no-useless-assignment", "unexpected rule")
    groups = _fields(options)
    _require(groups.keys() == {b"valid", b"invalid"}, "unexpected suite")
    for key, array in groups.items():
        _require(array.type == "array", "expected test array")
        for ordinal, entry in enumerate(_children(array), 1):
            table = _fields(entry) if entry.type == "object" else {b"code": entry}
            expected = {b"code", b"errors"} if key == b"invalid" else {b"code"}
            _require(table.keys() - {b"languageOptions"} == expected, "unexpected case fields")
            errors = []
            if b"errors" in table:
                _require(table[b"errors"].type == "array", "expected errors array")
                for error in _children(table[b"errors"]):
                    item = _fields(error)
                    _require(item.keys() == {b"messageId", b"line", b"column"}
                             and _literal(item[b"messageId"]) == "unnecessaryAssignment", "unknown diagnostic")
                    errors.append((int(item[b"line"].text), int(item[b"column"].text)))
                _require(errors, "empty error list")
            config = table.get(b"languageOptions")
            yield (key.decode(), ordinal, entry.start_point.row + 1, _literal(table[b"code"]),
                   config.text if config is not None else b"", errors)


def _coordinate(data, offset):
    prefix = data[:offset].decode("utf-8")
    line = prefix.count("\n") + 1
    return line, 1 + len(prefix.rsplit("\n", 1)[-1].encode("utf-16-le")) // 2


def _site(node, data, kind):
    line, column = _coordinate(data, node.start_byte)
    return dict(line=line, column=column, span=[node.start_byte, node.end_byte], kind=kind)


def _targets(node):
    if node.type in {"identifier", "shorthand_property_identifier_pattern", "member_expression",
                     "subscript_expression"}:
        yield node
    elif node.type in {"object_pattern", "array_pattern", "rest_pattern"}:
        for child in _children(node):
            yield from _targets(child)
    elif node.type in {"object_assignment_pattern", "assignment_pattern", "pair_pattern"}:
        field = "value" if node.type == "pair_pattern" else "left"
        yield from _targets(node.child_by_field_name(field))
    else:
        raise ValueError("unregistered target syntax")


def _owners(node):
    for_owner = node.parent
    while for_owner is not None:
        if for_owner.type in _OWNERS:
            yield for_owner
        for_owner = for_owner.parent


def _after_jump(node):
    while node.parent is not None and node.type not in _OWNERS:
        if node.parent.type in {"program", "statement_block"}:
            for child in _children(node.parent):
                if child == node:
                    break
                if child.type in {"return_statement", "throw_statement", "continue_statement", "break_statement"}:
                    return True
        node = node.parent
    return False


def _category(types):
    for group, kinds in (
        ("exports", {"export_statement"}), ("exceptions", {"try_statement"}),
        ("patterns", {"object_pattern", "array_pattern"}), ("loops", {"for_statement", "while_statement"}),
        ("static", {"class_static_block"}), ("updates", {"update_expression"}),
        ("branches", {"if_statement"}), ("function", _FUNCTIONS),
    ):
        if types & kinds:
            return group
    return "module"


def _sites(root, body, config):
    """A source-only census. Boundaries describe syntax, not liveness."""
    nodes = list(_walk(root))
    types = {n.type for n in nodes}
    writes, skipped = [], []
    bindings, reads = defaultdict(set), defaultdict(set)
    nonreads = set()
    fields = {"variable_declarator": ("name", "init"), "assignment_expression": ("left", "assign"),
              "update_expression": ("argument", "update"),
              "augmented_assignment_expression": ("left", "update")}
    for node in nodes:
        if node.type in {"class_declaration", "function_declaration"}:
            ident = node.child_by_field_name("name")
            nonreads.add(ident.byte_range)
            bindings[ident.text].add(next(_owners(node)).byte_range)
        if node.type not in fields:
            continue
        field, kind = fields[node.type]
        target = node.child_by_field_name(field)
        for leaf in _targets(target):
            if leaf.type in {"member_expression", "subscript_expression"}:
                skipped.append(_site(leaf, body, "property"))
                continue
            if kind != "update":
                nonreads.add(leaf.byte_range)
            if kind == "init":
                bindings[leaf.text].add(next(_owners(leaf)).byte_range)
                if node.child_by_field_name("value") is None:
                    skipped.append(_site(leaf, body, "no-initializer"))
                    continue
            writes.append((leaf, kind if leaf == target else "pattern-" + kind))
    for node in nodes:
        if node.type in {"identifier", "shorthand_property_identifier"} and node.byte_range not in nonreads:
            if node.parent.type not in {"catch_clause", "formal_parameters", "export_specifier"}:
                reads[node.text].add(next(_owners(node)).byte_range)
    writes.sort(key=lambda pair: pair[0].start_byte)
    sites, boundaries = [], []
    for leaf, kind in writes:
        sites.append(_site(leaf, body, kind))
        name = leaf.text
        # These short files have no ambiguous bindings across owners. A
        # file-wide same-spelling census alone is not a scope resolver.
        if b"/*eslint test/" in body:
            reason = "plugin"
        elif "export_statement" in types or b"/* exported" in body:
            reason = "export"
        elif not bindings[name]:
            reason = "global" if b"globals" in body or b"globals" in config else "unbound"
        elif next(_owners(leaf)).byte_range not in bindings[name]:
            reason = "outer-write"
        elif reads[name] - bindings[name]:
            reason = "outer-read"
        elif not reads[name]:
            reason = "lexically-unread"
        elif _after_jump(leaf):
            reason = "after-jump"
        else:
            reason = None
        boundaries.append(reason)
    return sites, boundaries, skipped, _category(types)


def _align(sites, errors):
    starts = defaultdict(list)
    for i, site in enumerate(sites):
        starts[(site["line"], site["column"])].append(i)
    aligned = []
    for line, column in errors:
        indices = starts[line, column]
        aligned.append(dict(line=line, column=column, site=indices[0] if len(indices) == 1 else None))
    return aligned


def freeze(fixture, license_text):
    _require(sha256(fixture).hexdigest() == FIXTURE and sha256(license_text).hexdigest() == LICENSE,
             "unexpected source or license")
    from tree_sitter import Language, Parser
    import tree_sitter_javascript

    parser = Parser(Language(tree_sitter_javascript.language()))
    root = parser.parse(fixture).root_node
    _require(not root.has_error, "fixture syntax")
    pairs = []
    for section, ordinal, upstream, source, config, errors in _entries(root):
        data = source.encode()
        tree = parser.parse(data).root_node
        _require(not tree.has_error, "sample syntax")
        sites, boundaries, skipped, group = _sites(tree, data, config)
        query = dict(sha256=sha256(data).hexdigest(), source=source, sites=sites)
        label = dict(section=section, ordinal=ordinal, upstreamLine=upstream, group=group,
                     options=sha256(config).hexdigest() if config else None, boundaries=boundaries,
                     skipped=skipped, errors=_align(sites, errors))
        pairs.append((query, label))
    inputs, labels = [], []
    for i, (query, label) in enumerate(sorted(pairs, key=lambda pair: pair[0]["sha256"]), 1):
        inputs.append(dict(id=i, **query))
        labels.append(dict(id=i, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(revision=REVISION, fixture=FIXTURE, license=LICENSE, inputs=digest(inputs), labels=digest(labels),
                cases=Counter(row["section"] for row in labels),
                distinct=len({q["sha256"] for q in inputs}),
                groups=Counter(row["group"] for row in labels),
                targets=Counter(site["kind"] for q in inputs for site in q["sites"]),
                boundaries=Counter(tag or "comparable" for row in labels for tag in row["boundaries"]),
                skipped=Counter(site["kind"] for row in labels for site in row["skipped"]),
                diagnostics=sum(len(row["errors"]) for row in labels),
                unaligned=sum(e["site"] is None for row in labels for e in row["errors"]))


def _engine(root):
    fingerprint = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        name = path.relative_to(root).as_posix()
        fingerprint.update(encode([name, sha256(path.read_text(encoding="utf-8").encode()).hexdigest()]))
    return fingerprint.hexdigest()


def predict(inputs, inspector):
    _require(digest(inputs) == INPUTS, "changed inputs")
    rows = []
    for query in inputs:
        for fact in FACTS:
            try:
                view = inspector({FILE: query["source"]})
            except Exception as exc:
                view = None
                init_error = type(exc).__name__
            for index, site in enumerate(query["sites"]):
                try:
                    answer = (view.at(FILE, *site["span"], facts=fact)
                              if view is not None else {"exception": init_error})
                    answer = json.loads(encode(answer))
                except Exception as exc:
                    answer = {"exception": type(exc).__name__}
                rows.append(dict(id=query["id"], site=index, fact=fact, answer=answer))
    return dict(inputs=INPUTS, rows=rows)


def _located(row, site):
    offset = row.get("byteOffset")
    return (isinstance(offset, dict) and all(type(offset.get(k)) is int for k in ("start", "end"))
            and [offset["start"], offset["end"]] == site["span"])


def _strings(seq):
    return isinstance(seq, list) and all(isinstance(s, str) and s.strip() for s in seq)


def project(answer, site, fact):
    """Only one complete, matching definition can supply a direction."""
    if not isinstance(answer, dict):
        return "invalid", []
    if "exception" in answer:
        return "exception", []
    if (answer.get("file") != FILE or answer.get("language") != "javascript"
            or type(answer.get("line")) is not int or answer["line"] != site["line"] or not _located(answer, site)):
        return "misplaced", []
    facts = answer.get("facts")
    row = facts.get(fact) if isinstance(facts, dict) else None
    if not isinstance(row, dict):
        return "absent", []
    status = row.get("status")
    if row.get("complete") is False:
        return ("unknown" if status in (None, "unknown") else "incomplete"), []
    if row.get("complete") is not True or status not in ("never", "must", "may") or row.get("reasons") != []:
        return "invalid", []
    if fact == "obligations":
        ids, definitions = row.get("selectedDefinitions"), row.get("definitions")
        if (not isinstance(ids, list) or len(ids) != 1 or type(ids[0]) is not int
                or not isinstance(definitions, list) or len(definitions) != 1):
            return "ambiguous", []
        definition = definitions[0]
        if (not isinstance(definition, dict) or type(definition.get("id")) is not int
                or ids[0] != definition["id"] or definition.get("status") != status
                or definition.get("reasons") != []):
            return "invalid", []
        evidence = definition
    else:
        definition, evidence = row.get("definition"), row
    if not isinstance(definition, dict) or not _located(definition, site):
        return "misplaced-definition", []
    first, stops = evidence.get("firstUses"), evidence.get("stops")
    if (not isinstance(first, list) or not isinstance(stops, list)
            or bool(first) != (status != "never") or bool(stops) != (status != "must")):
        return "inconsistent-evidence", []
    assumptions = []
    for container in (answer, row, definition):
        extra = container.get("assumptions", [])
        if not _strings(extra):
            return "invalid", []
        assumptions.extend(extra)
    return status, sorted(set(assumptions))


def _metrics(rows, include_conditions):
    result = Counter()
    scenes = defaultdict(list)
    for item in rows:
        status = item["status"]
        usable = include_conditions or not item["assumptions"]
        report = usable and status == "never"
        read = usable and status in {"may", "must"}
        expected = item["expected"]
        scenes[item["id"]].append((expected, report, read))
        result["targets"] += 1
        if item["assumptions"]:
            result["conditional"] += 1
        if expected:
            result["labelled"] += 1
            result["tp" if report else "fn"] += 1
            if not report:
                result["missRead" if read else "missOpen"] += 1
        else:
            result["silent"] += 1
            result["fp" if report else "silentRead" if read else "silentOpen"] += 1
    scene = Counter()
    for items in scenes.values():
        marked = any(e for e, _, _ in items)
        flagged = any(p for _, p, _ in items)
        aligned = any(e and p for e, p, _ in items)
        extra = any(not e and p for e, p, _ in items)
        open_site = any(not p and not r for _, p, r in items)
        scene["cases"] += 1
        if marked:
            scene["labelled"] += 1
            scene["anyTP" if flagged else "anyFN"] += 1
            scene["alignedTP" if aligned else "alignedFN"] += 1
            if flagged and not aligned:
                scene["offTargetOnly"] += 1
            if extra:
                scene["extraInLabelled"] += 1
            if aligned and all(p == e for e, p, _ in items):
                scene["exactAlerts"] += 1
        else:
            scene["silent"] += 1
            scene["fp" if flagged else "silentOpen" if open_site else "silentRead"] += 1
        if open_site:
            scene["withOpen"] += 1
    return dict(positions=result, scenes=scene)


def _totals(rows):
    comparable = [row for row in rows if not row["boundary"]]
    return dict(status=Counter(item["status"] for item in rows),
                byBoundary=Counter((item["boundary"] or "comparable") + "/" + item["status"] for item in rows),
                raw=_metrics(rows, False), rawIncludingConditions=_metrics(rows, True),
                comparable=_metrics(comparable, False), comparableIncludingConditions=_metrics(comparable, True))


def score(inputs, labels, predictions):
    _require((digest(inputs), digest(labels), predictions.get("inputs")) == (INPUTS, LABELS, INPUTS),
             "changed registration")
    rows = {fact: [] for fact in FACTS}
    results = iter(predictions["rows"])
    for query, label in zip(inputs, labels, strict=True):
        _require(query["id"] == label["id"], "reordered labels")
        expected = {e["site"] for e in label["errors"] if e["site"] is not None}
        for fact in FACTS:
            for index, site in enumerate(query["sites"]):
                result = next(results, None)
                _require(isinstance(result, dict) and type(result.get("id")) is int
                         and result["id"] == query["id"] and type(result.get("site")) is int
                         and result["site"] == index and result.get("fact") == fact, "missing or reordered response")
                status, assumptions = project(result.get("answer"), site, fact)
                rows[fact].append(dict(id=query["id"], site=index, group=label["group"], **site,
                                       boundary=label["boundaries"][index], expected=index in expected,
                                       status=status, assumptions=assumptions))
            for error in label["errors"]:
                if error["site"] is None:
                    rows[fact].append(dict(id=query["id"], group=label["group"], **error, boundary=None,
                                           expected=True, status="unaligned-label", assumptions=[]))
    _require(next(results, ...) is ..., "extra response")
    return dict(inputs=INPUTS, labels=LABELS, predictions=digest(predictions),
                engine=predictions.get("engine"), rows=rows, totals={k: _totals(v) for k, v in rows.items()})


def _save(path, data):
    with path.open("xb") as stream:
        stream.write(encode(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, options in (("freeze", "fixture license inputs labels"), ("predict", "inputs predictions"),
                             ("score", "inputs labels predictions out")):
        command = commands.add_parser(command)
        for flag in options.split():
            command.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze(args.fixture.read_bytes(), args.license.read_bytes())
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "changed registration")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        print(encode(summary(inputs, labels)).decode(), end="")
        return
    inputs = json.loads(args.inputs.read_bytes())
    _require(digest(inputs) == INPUTS, "unexpected inputs")
    if args.command == "predict":
        import jstring
        root = Path(jstring.__file__).parent
        engine = _engine(root)
        predictions = predict(inputs, jstring.Inspector)
        _require(engine == _engine(root), "engine changed during measurement")
        _save(args.predictions, dict(engine=engine, **predictions))
    else:
        labels = json.loads(args.labels.read_bytes())
        predictions = json.loads(args.predictions.read_bytes())
        _save(args.out, score(inputs, labels, predictions))


if __name__ == "__main__":
    main()
