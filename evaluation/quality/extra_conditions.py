"""Freeze, query and compare one pinned typescript-eslint condition fixture.

Only the predict command imports Source Flow. The other commands use the
fixture as data and never run JavaScript, TypeScript, helper or tag functions.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path


COMMIT = "d520b88990e1b20674dcfa3db3b0461c1d6d9aa2"
FIXTURE = "no-unnecessary-condition.test.ts"
SOURCE = "2a8445ee2c58dcb2c5ad8aace84822233a5b5c0524dfd739689c0fe93bceea1c"
LICENSE = "2eb5c7a0bba9deb77a98c81bf6b9d3fb1c67118eebf968b6b1a787b3f8928ee0"
INPUTS = "0a42031bb188632a599b12af5cbc5061c91241c816709a73d63513fee6b63ca0"
LABELS = "7cca7a414b77e6a01aaa7d69cf0cc473114670d36a5ff42b7344629d9d49f24b"
FILE = "Page.ts"


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def _digest(raw):
    return sha256(raw).hexdigest()


def _checked(path, expected):
    raw = path.read_bytes()
    if _digest(raw) != expected:
        raise ValueError(f"unexpected digest for {path.name}")
    return raw


def _parser():
    from tree_sitter import Language, Parser
    from tree_sitter_typescript import language_typescript
    return Parser(Language(language_typescript()))


def _children(node):
    return [x for x in node.named_children if x.type != "comment"]


def _walk(node):
    yield node
    for child in _children(node):
        yield from _walk(child)


def _text(node):
    return node.text.decode("utf-8")


def _object(node):
    if node.type != "object":
        raise ValueError("expected a static object")
    result = {}
    for child in _children(node):
        if child.type == "pair":
            key = _text(child.child_by_field_name("key"))
            value = child.child_by_field_name("value")
        elif child.type == "shorthand_property_identifier" and _text(child) == "messageId":
            key, value = "messageId", child
        else:
            raise ValueError("unsupported object field")
        if key in result:
            raise ValueError("repeated object field")
        result[key] = value
    return result


def _literal(node, substitution=None):
    if node.type not in {"template_string", "string"} or b"\\" in node.text:
        raise ValueError("expected an unescaped string")
    pieces = []
    for part in _children(node):
        if part.type == "string_fragment":
            pieces.append(_text(part))
        elif part.type == "template_substitution" and _text(part) == "${condition}" and substitution is not None:
            pieces.append(substitution)
        else:
            raise ValueError("dynamic template")
    return "".join(pieces)


def _error(node, message=None):
    fields = _object(node)
    name = fields["messageId"]
    if name.type != "shorthand_property_identifier":
        message = _literal(name)
    if not message:
        raise ValueError("missing upstream message")
    row = {key: int(_text(fields[key])) for key in ("line", "column", "endLine", "endColumn") if key in fields}
    row.update(message=message, upstreamLine=node.start_point.row + 1,
               suggestions=len(_children(fields["suggestions"])) if "suggestions" in fields else 0)
    direction = {"alwaysTruthy": "always-true", "alwaysFalsy": "always-false"}.get(message)
    if message == "comparisonBetweenLiteralTypes":
        value = _literal(_object(fields["data"])["trueOrFalse"])
        direction = {"true": "always-true", "false": "always-false"}[value]
    return dict(row, direction=direction)


def _settings(fields):
    options = {}
    if "options" in fields:
        config, = _children(fields["options"])
        for key, value in _object(config).items():
            options[key] = value.type == "true" if value.type in {"true", "false"} else _literal(value)
    language = fields.get("languageOptions")
    parser = "default"
    if language is not None:
        entry = _object(language)["parserOptions"]
        if entry.type == "identifier":
            parser = _text(entry)
        else:
            config = _object(entry)
            # Describe static spellings, never follow or resolve project paths.
            parser = _literal(config["project"]) if "project" in config else "customRoot"
    return dict(options=options, parserOptions=parser,
                languageOptionsHash=_digest(language.text) if language is not None else None)


def _case(node, helpers):
    fields = _object(node) if node.type == "object" else {}
    item = fields.get("code", node)
    errors = [_error(e) for e in _children(fields["errors"])] if "errors" in fields else []
    method = "literal"
    if item.type != "call_expression":
        source = _literal(item)
    else:
        name = _text(item.child_by_field_name("function"))
        args = item.child_by_field_name("arguments")
        if name == "noFormat" and args.type == "template_string":
            # Only the payload is observable. Do not infer how a tag transforms it.
            source, method = _literal(args), "tag-payload"
        elif name in {"necessaryConditionTest", "unnecessaryConditionTest"}:
            values = [_literal(arg) for arg in _children(args)]
            if name == "unnecessaryConditionTest":
                condition, message = values
                spec, = _children(helpers[name])
                spec = _object(spec)
                if _text(spec["code"]) != "necessaryConditionTest(condition)":
                    raise ValueError("unexpected helper structure")
                errors = [_error(e, message) for e in _children(spec["errors"])]
            else:
                condition, = values
            source = _literal(helpers["necessaryConditionTest"], condition)
            method = "template-substitution"
        else:
            raise ValueError("unsupported fixture expression")
    return source, dict(method=method, errors=errors, **_settings(fields))


def _groups(root):
    if root.has_error:
        raise ValueError("unparseable fixture")
    helpers = {}
    runs = []
    for node in _walk(root):
        if node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            if value and value.type == "arrow_function":
                helpers[_text(node.child_by_field_name("name"))] = value.child_by_field_name("body")
        if node.type == "call_expression" and _text(node.child_by_field_name("function")) == "ruleTester.run":
            runs.append(_children(node.child_by_field_name("arguments")))
    (name, _, options), = runs
    groups = _object(options)
    if (_literal(name) != "no-unnecessary-condition" or set(groups) != {"valid", "invalid"}
            or any(array.type != "array" for array in groups.values())):
        raise ValueError("unexpected fixture layout")
    return helpers, groups


def _sites(root):
    """An over-inclusive syntax inventory independent of the error list."""
    sites = {}

    def add(node, role):
        if node is None or node.type in {"empty_statement", "statement_block", "spread_element"}:
            return
        while node.type == "parenthesized_expression":
            node, = _children(node)
        key = node.start_byte, node.end_byte
        record = sites.setdefault(key, dict(span=list(key), line=node.start_point.row + 1,
                                            kind=node.type, roles=[]))
        if role not in record["roles"]:
            record["roles"].append(role)

    for node in _walk(root):
        field = node.child_by_field_name
        kind = node.type
        if kind in {"if_statement", "while_statement", "do_statement", "for_statement", "ternary_expression"}:
            add(field("condition"), kind)
        elif kind in {"switch_statement", "switch_case"}:
            add(field("value"), kind)
        elif kind in {"binary_expression", "augmented_assignment_expression"}:
            op = _text(field("operator"))
            if op in {"&&", "||"}:
                add(field("left"), "logical-left")
                add(field("right"), "logical-right")
            elif op in {"&&=", "||="}:
                add(field("left"), "logical-assignment")
            elif op in {"??", "??="}:
                add(field("left"), "nullish")
            elif op in {"==", "!=", "===", "!==", "<", ">", "<=", ">="}:
                add(node, "comparison")
        elif kind == "unary_expression" and _text(field("operator")) == "!":
            add(node, "negation")
            add(field("argument"), "negated")
        elif kind == "arguments":
            for child in _children(node):
                add(child, "argument")
        elif kind == "return_statement" and _children(node):
            add(_children(node)[0], "return")
        elif kind == "arrow_function":
            add(field("body"), "arrow")
        elif kind in {"member_expression", "subscript_expression"} and field("optional_chain"):
            add(field("object"), "optional-base")
        elif kind == "call_expression" and any(child.type == "?." for child in node.children):
            add(field("function"), "optional-base")
    return [sites[key] for key in sorted(sites)]


def _offset(source, line, column):
    """One-based UTF-16 column to an absolute UTF-8 byte boundary."""
    lines = source.split("\n")
    if not 1 <= line <= len(lines) or column < 1:
        raise ValueError("invalid origin")
    row = lines[line - 1]
    prefix = row.encode("utf-16-le")[:2 * (column - 1)]
    if len(prefix) != 2 * (column - 1):
        raise ValueError("outside line")
    return sum(len(s.encode()) + 1 for s in lines[:line - 1]) + len(prefix.decode("utf-16-le").encode())


def _locate(source, error, sites):
    keys = {key for key in ("line", "column", "endLine", "endColumn") if key in error}
    if not keys or keys == {"line"}:
        return ("line" if keys else "none"), [], []
    if keys != {"line", "column"} and len(keys) != 4:
        return "invalid", [], []
    try:
        point = [_offset(source, error["line"], error["column"])]
        if "endLine" in error:
            point.append(_offset(source, error["endLine"], error["endColumn"]))
            if point[1] <= point[0]:
                return "invalid", [], []
    except ValueError:
        return "invalid", [], []
    ids = [s["id"] for s in sites if s["span"][:len(point)] == point]
    return ("range" if len(point) == 2 else "start"), point, ids


def _link(source, errors, sites):
    by_id = {s["id"]: s for s in sites}
    attached = defaultdict(list)
    for error in errors:
        anchor, point, ids = _locate(source, error, sites)
        error.update(anchor=anchor, point=point, candidates=ids)
        if not error["direction"]:
            use = "non-truth"
        elif not point:
            use = "unlocated"
        elif not ids:
            use = "unmatched"
        elif len(ids) > 1:
            use = "ambiguous"
        elif error["message"] == "comparisonBetweenLiteralTypes" and "comparison" not in by_id[ids[0]]["roles"]:
            use = "not-comparison"
        else:
            use = "paired"
            attached[ids[0]].append(error)
        error["use"] = use
    for labels in attached.values():
        if len(labels) > 1:
            for error in labels:
                error["use"] = "duplicate"


def inventory(raw):
    parser = _parser()
    helpers, groups = _groups(parser.parse(raw).root_node)
    inputs, labels = [], []
    for group in ("valid", "invalid"):
        for index, node in enumerate(_children(groups[group]), 1):
            number = len(inputs) + 1
            source, case = _case(node, helpers)
            if bool(case["errors"]) != (group == "invalid") or any(c in source for c in "\r\u2028\u2029"):
                raise ValueError("unexpected labels or line endings")
            tree = parser.parse(source.encode())
            sites = [] if tree.root_node.has_error else _sites(tree.root_node)
            for i, site in enumerate(sites, 1):
                site["id"] = f"{number}.{i}"
            _link(source, case["errors"], sites)
            case.update(id=number, group=group, ordinal=index, row=node.start_point.row + 1,
                        sourceHash=_digest(source.encode()), parseError=tree.root_node.has_error, sites=sites)
            labels.append(case)
            queries = [{k: s[k] for k in ("id", "line", "span")} for s in sites]
            inputs.append(dict(id=number, file=FILE, source=source, sites=queries))
    return inputs, labels


def summary(inputs, labels):
    errors = [e for case in labels for e in case["errors"]]
    sources = {case["sourceHash"] for case in labels}
    return dict(commit=COMMIT, inputs=_digest(encode(inputs)), labels=_digest(encode(labels)),
                cases=Counter(c["group"] for c in labels), uniqueSources=len(sources),
                methods=Counter(c["method"] for c in labels),
                parseErrors=sum(c["parseError"] for c in labels),
                noSite=Counter(c["group"] for c in labels if not c["sites"]),
                sites=Counter(c["group"] for c in labels for _ in c["sites"]),
                messages=Counter(e["message"] for e in errors),
                anchors=Counter(e["anchor"] for e in errors),
                pairing=Counter(f"{e['use']}/{e['anchor']}" for e in errors),
                directions=Counter(f"{e['use']}/{e['anchor']}/{e['direction']}" for e in errors if e["direction"]))


def _query(inputs, inspector):
    rows = []
    for case in inputs:
        file = case["file"]
        for site in case["sites"]:
            try:
                answer = inspector({file: case["source"]}).at(file, *site["span"], facts="truth")
                answer = json.loads(encode(answer))
            except Exception as exc:
                answer = {"exception": type(exc).__name__}
            rows.append(dict(id=site["id"], answer=answer))
    return dict(inputs=_digest(encode(inputs)), rows=rows)


def _located(answer, site):
    position = answer.get("byteOffset")
    if not isinstance(position, dict):
        return False
    span = [position.get("start"), position.get("end")]
    return all(type(v) is int for v in span) and span == site["span"]


def _project(site, answer):
    if not isinstance(answer, dict):
        return "invalid", None
    if "exception" in answer:
        return "exception", None
    if (answer.get("file") != FILE or answer.get("language") != "typescript"
            or type(answer.get("line")) is not int or answer["line"] != site["line"]
            or not _located(answer, site)):
        return "misplaced", None
    facts = answer.get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get("truth"), dict):
        return "invalid", None
    data = facts["truth"]
    if not _located(data, site):
        return "misplaced", None
    verdict, reasons, assumptions = (data.get(k) for k in ("verdict", "reasons", "assumptions"))
    for items in (reasons, assumptions):
        if not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items):
            return "invalid", None
    if data.get("complete") is False and verdict == "unknown" and reasons:
        return "unknown", None
    if data.get("complete") is not True or reasons or verdict not in ("always-true", "always-false"):
        return "invalid", None
    if not assumptions:
        return "plain", verdict
    if "normal evaluation" not in assumptions:
        return "other", verdict
    return ("normal" if len(set(assumptions)) == 1 else "normal-plus"), verdict


def score(inputs, labels, predictions):
    """Keep all cases, all diagnostics and all positions as distinct denominators."""
    if predictions.get("inputs") != _digest(encode(inputs)):
        raise ValueError("different input snapshot")
    for query, case in zip(inputs, labels, strict=True):
        expected = [{k: s[k] for k in ("id", "line", "span")} for s in case["sites"]]
        if (query["id"] != case["id"] or query["file"] != FILE or expected != query["sites"]
                or _digest(query["source"].encode()) != case["sourceHash"]):
            raise ValueError("different label snapshot")
    queries = [s["id"] for c in inputs for s in c["sites"]]
    if queries != [r["id"] for r in predictions["rows"]]:
        raise ValueError("missing or reordered positions")
    answers = iter(predictions["rows"])
    evidence, agreements, cases = Counter(), Counter(), []
    for case in labels:
        pairs = {e["candidates"][0]: e for e in case["errors"] if e["use"] == "paired"}
        rows = []
        for site in case["sites"]:
            level, verdict = _project(site, next(answers)["answer"])
            label = pairs.get(site["id"])
            group = "silent" if case["group"] == "valid" else "unpaired"
            relation = None
            if label:
                group = label["anchor"]
                if verdict:
                    relation = "agree" if verdict == label["direction"] else "opposite"
                agreements[f"{group}/{level}/{relation or '-'}"] += 1
            evidence[f"{group}/{level}/{verdict or '-'}"] += 1
            rows.append(dict(id=site["id"], group=group, level=level, verdict=verdict, relation=relation))
        cases.append(dict(id=case["id"], group=case["group"], errors=case["errors"], sites=rows))
    return dict(inventory=summary(inputs, labels), predictions=_digest(encode(predictions)),
                evidence=evidence, paired=agreements, cases=cases)


def _save(path, data):
    with path.open("xb") as target:
        target.write(encode(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for cmd, flags in (("freeze", "fixtures inputs labels"), ("predict", "inputs predictions"),
                       ("score", "inputs labels predictions out")):
        command = commands.add_parser(cmd)
        for flag in flags.split():
            command.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        _checked(args.fixtures / "LICENSE", LICENSE)
        inputs, labels = inventory(_checked(args.fixtures / FIXTURE, SOURCE))
        report = summary(inputs, labels)
        if (report["inputs"], report["labels"]) != (INPUTS, LABELS):
            raise ValueError("different inventory")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        print(encode(report).decode(), end="")
        return
    inputs = json.loads(_checked(args.inputs, INPUTS))
    if args.command == "predict":
        from jstring import Inspector
        _save(args.predictions, _query(inputs, Inspector))
    else:
        labels = json.loads(_checked(args.labels, LABELS))
        predictions = json.loads(args.predictions.read_bytes())
        _save(args.out, score(inputs, labels, predictions))


if __name__ == "__main__":
    main()
