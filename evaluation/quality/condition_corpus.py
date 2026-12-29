"""Inventory ESLint's no-constant-condition examples and query unmodified JS first."""
import argparse
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import tree_sitter_javascript
from tree_sitter import Language, Parser

from .ecma_corpus import FUNCTIONS, children, properties, serialize


FIXTURE_HASH = "fe4124335dcfa596246260ad3c59674d541812b1cb857e3b735979fd508eddd8"
INVENTORY_HASH = "ef7071b9d82f5219d76d6619401694e338273fc19dd2b799690c45aee2a4e85b"
FACTS = ("guards", "state", "relations")
KINDS = {"if_statement": "if", "while_statement": "while", "do_statement": "do",
         "for_statement": "for", "ternary_expression": "ternary"}
PREFIX, SUFFIX = b"function preview(){\n", b"\n}\n"


def _walk(node):
    yield node
    for child in children(node):
        yield from _walk(child)


def _literal(node):
    if node.type == "object":
        return {key: _literal(value) for key, value in properties(node).items()}
    if node.type == "array":
        return [_literal(value) for value in children(node)]
    if node.type in {"string", "number", "true", "false"}:
        return json.loads(node.text)
    raise ValueError(f"unsupported fixture data {node.type}")


def _suite(root):
    calls = [node for node in _walk(root) if node.type == "call_expression"
             and node.child_by_field_name("function").text == b"ruleTester.run"]
    call, = calls
    name, rule, suite = children(call.child_by_field_name("arguments"))
    groups = properties(suite)
    if (root.has_error or _literal(name) != "no-constant-condition" or rule.text != b"rule"
            or set(groups) != {"valid", "invalid"}):
        raise ValueError("unexpected test suite")
    for group, array in groups.items():
        if array.type != "array":
            raise ValueError("expected static arrays")
        for index, node in enumerate(children(array), 1):
            fields = _literal(node)
            if isinstance(fields, str):
                fields = {"code": fields}
            code = fields.pop("code").encode()
            errors = fields.pop("errors", [])
            expected = [{"messageId": "unexpected"}] if group == "invalid" else []
            if errors != expected or fields.keys() - {"languageOptions", "options"}:
                raise ValueError("unexpected rule configuration or label")
            yield code, dict(group=group, index=index, line=node.start_point.row + 1,
                             sha256=sha256(code).hexdigest(), errors=errors, **fields)


def _primitive(node):
    """Closed Number/boolean syntax, independent of the upstream label."""
    if node.type == "number":
        return not node.text.endswith(b"n")
    if node.type in {"true", "false"}:
        return True
    if node.type == "parenthesized_expression":
        return len(children(node)) == 1 and _primitive(children(node)[0])
    if node.type in {"binary_expression", "unary_expression"}:
        op = node.child_by_field_name("operator").text
        return (op in b"+ - * / % ! && || < <= > >= == === != !==".split()
                and all(_primitive(child) for child in children(node)))
    return False


def _scope_and_names(site, condition, options):
    # Only the simple declarations, loop initializers and parameters in this
    # pinned file. Names in a branch body never bind its own condition.
    names = {n.text.decode() for n in _walk(condition) if n.type in {"identifier", "undefined"}}
    scope = "script"
    local = set()
    node = site
    while node:
        if node.type in FUNCTIONS:
            scope = "function"
            params = node.child_by_field_name("parameters")
            if params:
                local.update(p.text.decode() for p in children(params))
        if node.type in {"program", "statement_block", "for_statement"}:
            for decl in children(node):
                if decl.type in {"lexical_declaration", "variable_declaration"}:
                    local.update(d.child_by_field_name("name").text.decode()
                                 for d in children(decl) if d.type == "variable_declarator")
        node = node.parent
    globals_ = options.get("globals", {})
    builtin = {n for n in ("Boolean", "Number", "String", "undefined")
               if globals_.get(n) != "off"}
    return dict(scope=scope, local=sorted(names & local), builtin=sorted((names & builtin) - local),
                external=sorted(names - local - builtin))


def _sites(root, options):
    result = []
    for node in _walk(root):
        kind = KINDS.get(node.type)
        if not kind:
            continue
        test = node.child_by_field_name("condition")
        site = dict(kind=kind, owner=list(node.byte_range), span=None)
        result.append(site)
        if test is None or test.type == "empty_statement":
            if kind != "for":
                raise ValueError("missing test")
            continue
        if kind in {"if", "while", "do"}:
            if test.type != "parenthesized_expression":
                raise ValueError("expected condition parentheses")
            test, = children(test)
        site.update(span=list(test.byte_range), primitive=_primitive(test),
                    **_scope_and_names(node, test, options))
    return result


def _wrapped(parser, root, code, sites):
    if len(sites) != 1 or sites[0]["kind"] != "if" or not sites[0]["primitive"]:
        return None
    if len(children(root)) != 1 or children(root)[0].type != "if_statement":
        return None
    node = children(root)[0]
    body = node.child_by_field_name("consequence")
    if (body.type not in {"empty_statement", "statement_block"} or children(body)
            or node.child_by_field_name("alternative")):
        return None
    wrapped = PREFIX + code + SUFFIX
    tree = parser.parse(wrapped).root_node
    derived, = _sites(tree, {})
    if (tree.has_error or derived["kind"] != "if" or derived["scope"] != "function"
            or derived["span"] != [v + len(PREFIX) for v in sites[0]["span"]]):
        raise ValueError("wrapper changed condition")
    return dict(sha256=sha256(wrapped).hexdigest(), span=derived["span"])


def inventory(source):
    """Build the manifest without importing the analysis engine or JS."""
    parser = Parser(Language(tree_sitter_javascript.language()))
    cases, sources = [], []
    counts, slots, labels = Counter(), Counter(), Counter()
    outcomes = defaultdict(set)
    for code, case in _suite(parser.parse(source).root_node):
        cases.append(case)
        sources.append(code)
        counts[case["group"]] += 1
        counts["diagnosticsWithoutCoordinates"] += len(case["errors"])
        outcomes[case["sha256"]].add(case["group"])
        root = parser.parse(code).root_node
        case["syntaxError"] = root.has_error
        counts["syntaxErrors"] += root.has_error
        sites = [] if root.has_error else _sites(root, case.get("languageOptions", {}))
        case["sites"] = sites
        tests = [s for s in sites if s["span"]]
        counts["noSlot"] += not sites and not root.has_error
        counts["noExplicitTest"] += not tests and not root.has_error
        counts["multipleExplicitTests"] += len(tests) > 1
        counts["casesWithoutIf"] += all(s["kind"] != "if" for s in sites)
        if case["errors"]:
            label = "single-warning" if len(tests) == 1 else "ambiguous-warning"
            counts[label] += 1
        else:
            label = "silent"
        case["label"] = label
        for site in sites:
            kind = site["kind"]
            slots[kind] += 1
            if not site["span"]:
                counts["omitted"] += 1
                continue
            counts["explicit"] += 1
            labels[f"{kind}/{label}"] += 1
            for name, condition in (("external", site["external"]), ("primitive", site["primitive"]),
                                    ("outsidePrimitive", not site["primitive"]),
                                    ("inFunction", site["scope"] == "function")):
                counts[name] += bool(condition)
                counts["if." + name] += bool(kind == "if" and condition)
        case["wrapped"] = _wrapped(parser, root, code, sites)
        counts["wrapped"] += bool(case["wrapped"])
    counts.update(cases=len(cases), distinctSources=len(outcomes),
                  oppositeGroups=sum(len(groups) > 1 for groups in outcomes.values()))
    return dict(sourceSha256=sha256(source).hexdigest(), counts=counts, slots=slots,
                labels=labels, cases=cases), sources


def _exact(offset, span):
    return (isinstance(offset, dict) and type(offset.get("start")) is int
            and type(offset.get("end")) is int and [offset["start"], offset["end"]] == list(span))


def classify(answer, fact, span):
    """Only project evidence for the requested expression. Never use labels."""
    row = answer["facts"][fact]
    if not _exact(answer.get("byteOffset"), span) or (
            fact == "guards" and not _exact(row.get("byteOffset"), span)):
        return "misaligned"
    if row["complete"] is not True or row["reasons"] != []:
        return "unknown"
    if row.get("assumptions"):
        return "conditional"
    if fact == "guards":
        if row.get("assumptions") != []:
            return "unknown"
        verdict = row["verdict"]
        if verdict not in {"always-true", "always-false", "mixed", "unreachable"}:
            return "unknown"
        return verdict
    if fact == "relations":
        if row.get("mayReach") is False and "value" not in row:
            return "unreachable"
        if row.get("mayReach") is not True or type(row.get("value")) is not bool:
            return "unknown"
        return "always-true" if row["value"] else "always-false"
    value = row.get("value")
    kind = row.get("kind")
    scalar = ((kind == "integer" and type(value) is int)
              or (kind == "float" and type(value) is float and math.isfinite(value))
              or (kind == "boolean" and type(value) is bool)
              or (kind == "string" and type(value) is str)
              or (kind == "null" and "value" in row and value is None))
    if not scalar:
        return "unknown"
    return "always-true" if bool(value) else "always-false"


def _queries(manifest, sources):
    for case, code in zip(manifest["cases"], sources, strict=True):
        for site in case["sites"]:
            if site["span"]:
                yield case, code, "raw", site["kind"], site["span"]
    for case, code in zip(manifest["cases"], sources, strict=True):
        if case["wrapped"]:
            yield case, PREFIX + code + SUFFIX, "wrapped", "if", case["wrapped"]["span"]


def evaluate(manifest, sources, inspector):
    results = {}
    for fact in FACTS:
        counts = defaultdict(Counter)
        reasons = defaultdict(Counter)
        rows = []
        for case, code, mode, kind, span in _queries(manifest, sources):
            row = dict(group=case["group"], index=case["index"], label=case["label"],
                       mode=mode, kind=kind, span=span)
            try:
                answer = inspector({"Page.js": code.decode()}).at("Page.js", *span, facts=fact)
                status = classify(answer, fact, span)
                data = answer["facts"][fact]
                row.update(reasons=data["reasons"], assumptions=data.get("assumptions", []),
                           scalarKind=data.get("kind"))
                if status == "misaligned":
                    row.update(outer=answer.get("byteOffset"), inner=data.get("byteOffset"))
            except Exception as exc:
                status = "error"
                row["error"] = f"{type(exc).__name__}: {exc}"
            row["status"] = status
            rows.append(row)
            bucket = mode + ("/if" if kind == "if" else "/non-if")
            counts[bucket][status] += 1
            counts[bucket + "/" + case["label"]][status] += 1
            reasons[bucket].update(row.get("reasons", []))
        results[fact] = dict(counts=counts, reasons=reasons, rows=rows)
    return dict(inventorySha256=INVENTORY_HASH, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--inventory", action="store_true")
    args = parser.parse_args()
    source = args.fixture.read_bytes()
    if sha256(source).hexdigest() != FIXTURE_HASH:
        parser.error("fixture SHA-256 mismatch")
    manifest, sources = inventory(source)
    document = serialize(manifest)
    if sha256(document.encode()).hexdigest() != INVENTORY_HASH:
        parser.error("inventory SHA-256 mismatch")
    if args.inventory:
        print(document, end="")
        return 0
    from jstring import Inspector

    report = evaluate(manifest, sources, Inspector)
    print(serialize(report), end="")
    return int(any(row["status"] in {"misaligned", "error"} for result in report["results"].values()
                   for row in result["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
