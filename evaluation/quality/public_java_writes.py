"""PMD Java UnusedAssignment teaching subset. No compiler, PMD or target execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from textwrap import dedent
from time import perf_counter_ns
from xml.etree import ElementTree as ET


COMMIT = "2373452e01460c91bc575220e1b22941bbb75a49"
FIXTURE = "15933f0ca3865c966598b3a6425b2e1181ed54b0bf5ee2c160d13dda34041b36"
LICENSE = "296dae48eae5658f449a89cf512b8e05386c9c5adfb23d74cfb24efa145625db"
ENGINE = "cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0"
INPUTS = "3b24fa315e542955f8df58f33872e5a77fbd041adbd67e60ac75c6e4ee877999"
LABELS = "0dfe3f0e66bee7224101861ad4b3ccbcd63811e85d2f52dabf2c86135f66989c"
FACTS = ("obligations", "uses", "use_paths")
FILE = "Exercise.java"
_NS = "{http://pmd.sourceforge.net/rule-tests}"


def encode(value):
    return (json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n").encode("ascii")


def digest(value):
    return sha256(encode(value)).hexdigest()


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _walk(root):
    stack = [root]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.named_children))


def _code(text):
    lines = text.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return dedent("\n".join(lines)).encode()


def _before_parse(case, comments, code):
    # Gate on metadata independently of diagnostics. Issue-linked and imported
    # examples are outside this source-only classroom exercise.
    if case.get("disabled") == "true":
        return "disabled"
    note = "\n".join([case.findtext(_NS + "description", ""), *comments,
                      *(node.text or "" for node in case.iter(ET.Comment)), code.decode()])
    if re.search(r"#\s*\d|://|\[java\]|\b(?:CVE|CWE|security|credentials?|password|database|auth|crypto|"
                 r"network|socket|server|client|SQL|HTTP|token|repository|project|regression|issue|PR)\b", note, re.I):
        return "provenance-or-context"
    if case.find(_NS + "source-type") is not None or case.find(_NS + "expected-suppressions") is not None:
        return "version-or-suppression"
    if not code or len(code) > 2048 or code.count(b"\n") >= 48:
        return "size"
    if (not code.isascii() or any(c in code for c in (b"\\", b"@", b".", b'"', b"->", b"::"))
            or re.search(rb"\b(?:package|import|extends|implements|new|try|catch|throw|throws|this|super|"
                         rb"finally|native|abstract|synchronized|record|interface|enum)\b", code)):
        return "nonlocal-or-complex-source"
    return None


_JAVA = frozenset("""
program class_declaration modifiers class_body method_declaration identifier void_type
integral_type boolean_type formal_parameters formal_parameter block return_statement
local_variable_declaration variable_declarator assignment_expression update_expression
expression_statement binary_expression unary_expression ternary_expression parenthesized_expression
decimal_integer_literal true false if_statement for_statement while_statement do_statement
break_statement continue_statement empty_statement switch_expression switch_block
switch_block_statement_group switch_rule switch_label yield_statement
""".split())


def _masked(parser, code, root):
    clean = bytearray(code)
    for n in _walk(root):
        if n.is_extra:
            _require(n.type in {"line_comment", "block_comment"}, "unrecognized Java extra")
            clean[n.start_byte:n.end_byte] = re.sub(rb"[^\n]", b" ", n.text)
    result = bytes(clean)
    if result != code:
        def signature(tree):
            return [(n.type, n.byte_range) for n in _walk(tree) if not n.is_extra and n != tree]

        other = parser.parse(result).root_node
        _require(not other.has_error and signature(other) == signature(root), "comment removal changed syntax")
    return result


def _sites(nodes, method):
    """Collect all initialized declarations, assignments and updates before looking at any labels."""
    definitions, names, targets = {}, set(), []
    for n in nodes:
        if n.type in {"formal_parameter", "variable_declarator"}:
            name = n.child_by_field_name("name")
            scope = method if n.type == "formal_parameter" else n.parent.parent
            if not name or name.text in definitions or scope.type not in {
                    "method_declaration", "block", "for_statement", "switch_block_statement_group"}:
                return "complex-binding"
            definitions[name.text] = (name, scope)
            names.add(name)
            if n.type == "variable_declarator" and n.child_by_field_name("value"):
                targets.append((name, "initializer"))
        if n.type in {"class_declaration", "method_declaration"}:
            names.add(n.child_by_field_name("name"))
        if n.type == "assignment_expression":
            target = n.child_by_field_name("left")
            if not target or target.type != "identifier":
                return "complex-write"
            targets.append((target, "assignment"))
        if n.type == "update_expression":
            operands = [c for c in n.named_children if not c.is_extra]
            if len(operands) != 1 or operands[0].type != "identifier":
                return "complex-write"
            targets.append((operands[0], "update"))
    for n in nodes:
        if n.type != "identifier" or n in names:
            continue
        declaration = definitions.get(n.text)
        if not declaration or not declaration[0].start_byte < n.start_byte < declaration[1].end_byte:
            return "external-or-unresolved-name"
    targets.sort(key=lambda pair: pair[0].start_byte)
    return [dict(line=n.start_point.row + 1, span=[n.start_byte, n.end_byte], form=form) for n, form in targets]


def _screen(parser, case, comments):
    code = _code(case.findtext(_NS + "code", ""))
    reason = _before_parse(case, comments, code)
    if reason:
        return reason
    root = parser.parse(code).root_node
    if root.has_error or root.descendant_count > 1024:
        return "syntax-or-tree-budget"
    nodes = [n for n in _walk(root) if not n.is_extra]
    if any(n.type not in _JAVA for n in nodes):
        return "outside-local-grammar"
    methods = [n for n in nodes if n.type == "method_declaration"]
    if (sum(n.type == "class_declaration" for n in nodes) != 1 or len(methods) != 1
            or not methods[0].child_by_field_name("body") or methods[0].parent.type != "class_body"):
        return "not-one-ordinary-method"
    sites = _sites(nodes, methods[0])
    if isinstance(sites, str):
        return sites
    return dict(source=_masked(parser, code, root).decode(), sites=sites)


def _label(index, case):
    count = int(case.findtext(_NS + "expected-problems"))
    lines = case.findtext(_NS + "expected-linenumbers")
    numbers = [int(line) for line in lines.split(",")] if lines else []
    _require(not numbers or len(numbers) == count and min(numbers) > 0, "invalid expected lines")
    messages = case.find(_NS + "expected-messages")
    _require(messages is None or len(messages.findall(_NS + "message")) == count, "invalid message count")
    props = {entry.get("name"): entry.text for entry in case.findall(_NS + "rule-property")}
    _require(set(props) <= {"reportUnusedVariables", "checkUnusedPrefixIncrement"}
             and set(props.values()) <= {"true", "false"}, "unsupported test options")
    return dict(case=index, expected=count, lines=numbers, messages=messages is not None, options=props)


def inventory(xml):
    """Keep every PMD test ordinal. Only admitted exercises produce engine inputs."""
    from tree_sitter import Language, Parser
    import tree_sitter_java

    _require(len(xml) <= 256 * 1024 and b"<!DOCTYPE" not in xml and b"<!ENTITY" not in xml, "unexpected XML")
    parser = Parser(Language(tree_sitter_java.language()))
    root = ET.fromstring(xml, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    _require(root.tag == _NS + "test-data", "wrong test schema")
    labels, inputs, comments = [], {}, []
    for case in root:
        if case.tag is ET.Comment:
            comments.append(case.text or "")
            continue
        _require(case.tag == _NS + "test-code" and len(case.findall(_NS + "code")) == 1, "unsupported test form")
        item = _screen(parser, case, comments)
        comments = []
        label = _label(len(labels) + 1, case)
        if isinstance(item, str):
            label["excluded"] = item
        else:
            key = digest(item)
            inputs[key] = dict(key=key, **item)
            label.update(key=key, sites=item["sites"])
        labels.append(label)
    return [inputs[key] for key in sorted(inputs)], labels


def freeze(path):
    xml = (path / "UnusedAssignment.xml").read_bytes()
    license_text = (path / "LICENSE").read_bytes()
    _require(sha256(xml).hexdigest() == FIXTURE and sha256(license_text).hexdigest() == LICENSE,
             "changed PMD fixture or license")
    return inventory(xml)


def _counts(labels):
    return dict(cases=len(labels), positive=sum(bool(x["expected"]) for x in labels),
                zero=sum(not x["expected"] for x in labels), diagnostics=sum(x["expected"] for x in labels),
                located=sum(len(x["lines"]) for x in labels), withLines=sum(bool(x["lines"]) for x in labels))


def summary(inputs, labels):
    admitted = [x for x in labels if "key" in x]
    active = [x for x in labels if x.get("excluded") != "disabled"]
    return dict(inputs=digest(inputs), labels=digest(labels), upstream=_counts(labels), active=_counts(active),
                exclusions=Counter(x["excluded"] for x in labels if "excluded" in x), admitted=_counts(admitted),
                uniqueInputs=len(inputs), uniqueWrites=sum(len(x["sites"]) for x in inputs),
                caseWrites=sum(len(x["sites"]) for x in admitted),
                noWrite=sum(not x["sites"] for x in admitted))


def _engine(root):
    """Same checkout-independent module digest as evaluation.cwe.replay."""
    h = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        h.update(encode([path.relative_to(root).as_posix(), sha256(path.read_text("utf-8").encode()).hexdigest()]))
    return h.hexdigest()


def _at(view, site, fact):
    try:
        answer = view.at(FILE, *site["span"], facts=fact)["facts"][fact]
        return dict(answer=answer)
    except Exception as exc:
        return dict(exception=type(exc).__name__)


def predict(inputs, engine=ENGINE, *, reverse=False):
    """Query each distinct source once per fact. This stage takes no PMD labels."""
    _require(digest(inputs) == INPUTS, "changed inputs")
    import jstring
    from jstring import Inspector

    root = Path(jstring.__file__).parent
    _require(_engine(root) == engine, "different engine")
    results, timings = {}, {}
    for fact in reversed(FACTS) if reverse else FACTS:
        rows = []
        elapsed = Counter()
        for item in inputs:
            start = perf_counter_ns()
            try:
                view = Inspector({FILE: item["source"]})
            except Exception as exc:
                reason = type(exc).__name__
                view = None
            elapsed["buildNs"] += perf_counter_ns() - start
            passes = []
            for trial in ("firstNs", "repeatNs"):
                start = perf_counter_ns()
                values = [dict(span=site["span"], **(_at(view, site, fact) if view is not None else dict(exception=reason)))
                          for site in item["sites"]]
                elapsed[trial] += perf_counter_ns() - start
                passes.append(values)
            first, again = passes
            elapsed["answerBytes"] += sum(len(encode(v)) for v in first)
            rows.append(dict(key=item["key"], first=first, repeat=again))
        results[fact], timings[fact] = rows, elapsed
    _require(_engine(root) == engine, "engine changed during prediction")
    return dict(engine=engine, inputs=INPUTS, facts=results), timings


def project(fact, site, prediction):
    """Translate neutral read facts, with no upstream labels or PMD-specific exceptions."""
    if "exception" in prediction:
        return "exception"
    answer = prediction.get("answer")
    if not isinstance(answer, dict):
        return "invalid"
    status = answer.get("status")
    if answer.get("complete") is False:
        if status != "unknown" or not answer.get("reasons"):
            return "invalid"
        if fact != "obligations" and answer.get("firstUses") and answer.get("stops"):
            return "mixed"
        return "unknown"
    if (answer.get("complete") is not True or answer.get("reasons")
            or status not in ("must", "never", "may") or status == "may" and fact != "obligations"):
        return "invalid"
    if fact == "obligations":
        definitions = answer.get("definitions")
        if not isinstance(definitions, list) or len(definitions) != 1:
            return "invalid"
        origin = definitions[0]
        if not isinstance(origin, dict) or origin.get("status") != status:
            return "invalid"
    else:
        origin = answer.get("definition")
        if not isinstance(origin, dict) or origin.get("file") != FILE or "byteOffset" not in origin:
            return "invalid"
    offset = dict(zip(("start", "end"), site["span"]))
    if origin.get("line", site["line"]) != site["line"] or encode(origin.get("byteOffset", offset)) != encode(offset):
        return "wrong-anchor"
    return status


def _projections(fact, inputs, rows):
    results = {}
    for (key, sites), row in zip(sorted(inputs.items()), rows, strict=True):
        _require(row["key"] == key, "missing or reordered source")
        values = []
        for site, first, again in zip(sites, row["first"], row["repeat"], strict=True):
            _require(encode(site["span"]) == encode(first["span"]) == encode(again["span"]),
                     "missing or reordered write")
            values.append(project(fact, site, first) if encode(first) == encode(again) else "unstable")
        results[key] = values
    return results


def _scene(statuses):
    if not statuses:
        return "no-write"
    if any(s in {"invalid", "wrong-anchor", "unstable", "exception"} for s in statuses):
        return "error"
    if "never" in statuses:
        return "report"
    if all(s == "must" for s in statuses):
        return "all-must"
    return "unresolved"


def _observe(label, statuses):
    """A scene match can coexist with an unmatched expected diagnostic."""
    sites = label["sites"]
    by_line = {}
    for site, status in zip(sites, statuses, strict=True):
        by_line.setdefault(site["line"], []).append(status)
    lines = Counter(label["lines"])
    located = []
    for line in label["lines"]:
        values = by_line.get(line, [])
        if not values:
            outcome = "no-write"
        elif lines[line] != 1 or len(values) != 1:
            outcome = "ambiguous"
        else:
            outcome = values[0]
        located.append(dict(line=line, outcome=outcome))
    unlocated = label["expected"] - len(located)
    extra = [] if unlocated else [line for line, values in by_line.items() if line not in lines and "never" in values]
    return dict(case=label["case"], positive=bool(label["expected"]), options=label["options"],
                scene=_scene(statuses), statuses=statuses, diagnostics=located, unlocated=unlocated,
                additionalLines=extra)


def _totals(rows):
    return dict(scenes=Counter(("positive/" if r["positive"] else "zero/") + r["scene"] for r in rows),
                located=Counter(d["outcome"] for r in rows for d in r["diagnostics"]),
                unlocated=sum(r["unlocated"] for r in rows),
                additionalCaseLines=sum(len(r["additionalLines"]) for r in rows))


def score(labels, predictions, engine=ENGINE):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS and predictions["engine"] == engine
             and set(predictions["facts"]) == set(FACTS), "different experiment")
    active = [item for item in labels if "key" in item]
    inputs = {item["key"]: item["sites"] for item in active}
    details, totals = {}, {}
    for fact in FACTS:
        values = _projections(fact, inputs, predictions["facts"][fact])
        rows = [_observe(item, values[item["key"]]) for item in active]
        totals[fact] = dict(_totals(rows), uniqueWrites=Counter(s for source in values.values() for s in source))
        details[fact] = rows
    return dict(engine=engine, labels=LABELS, predictions=digest(predictions), totals=totals, details=details,
                excluded=[dict(case=x["case"], reason=x["excluded"]) for x in labels if "excluded" in x])


def _save(path, value):
    with path.open("xb") as target:
        target.write(encode(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, paths in (("freeze", "fixtures inputs labels"), ("predict", "inputs predictions"),
                        ("score", "labels predictions out")):
        sub = commands.add_parser(name)
        for path in paths.split():
            sub.add_argument("--" + path, type=Path, required=True)
        if name != "freeze":
            sub.add_argument("--engine", default=ENGINE)
        if name == "predict":
            sub.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze(args.fixtures)
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "changed registration")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.command == "predict":
        predictions, timing = predict(json.loads(args.inputs.read_bytes()), args.engine, reverse=args.reverse)
        _save(args.predictions, predictions)
        report = dict(predictions=digest(predictions), timing=timing)
    else:
        report = score(json.loads(args.labels.read_bytes()), json.loads(args.predictions.read_bytes()), args.engine)
        _save(args.out, report)
        report = {k: v for k, v in report.items() if k not in {"details", "excluded"}}
    print(encode(report).decode(), end="")


if __name__ == "__main__":
    main()
