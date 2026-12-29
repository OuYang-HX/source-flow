"""Hand-labelled top-level if conditions. Parse supplied syntax only."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


_TRUTH = {
    "true": ("always-true", (1, 0, 0)),
    "false": ("always-false", (0, 1, 0)),
    "excluded": ("unreachable", (0, 0, 1)),
}
_KEYS = ("true", "false", "excluded")
_WEB = ("js", "ts", "tsx", "ets")


def _case(ext, group, condition, label, *, before="", after="", outer=None, otherwise=False, panel="closed"):
    """Select the entire grammar field, including required JS parentheses."""
    if ext == "py":
        prefix = before
        if outer is not None:
            prefix += f"if {outer}:\n" + ("    pass\nelse:\n" if otherwise else "") + "    "
        selected = condition
        suffix = (":\n        pass\n" if outer is not None else ":\n    pass\n") + after
    else:
        prefix = before
        if outer is not None:
            prefix += f"if ({outer}) " + ("{} else " if otherwise else "") + "{\n    "
        selected = f"({condition})"
        suffix = " {}\n" + ("}\n" if outer is not None else "") + after
    prefix += "if "
    start = len(prefix.encode())
    query = ["panel." + ext, prefix + selected + suffix, start, start + len(selected.encode())]
    return query, dict(language=ext, group=group, panel=panel, label=label)


def _web_cases(ext):
    def local(name, kind, rhs):
        hint = "" if ext == "js" else ": " + kind
        return f"const {name}{hint} = {rhs};\n"

    for expr, label in (
        ("true", "true"), ("false", "false"), ("!true", "false"), ("!false", "true"),
        ("6 > 4", "true"), ("8 < 3", "false"), ("2 + 5 * 2 === 12", "true"),
        ("(2 + 5) * 2 === 12", "false"), ("9 - 3 <= 6", "true"), ("6 % 4 > 2", "false"),
    ):
        yield _case(ext, "literal", expr, label)
    for a, b, conjunction, disjunction in (
        ("false", "false", "false", "false"), ("false", "true", "false", "true"),
        ("true", "false", "false", "true"), ("true", "true", "true", "true"),
    ):
        yield _case(ext, "logical", f"{a} && {b}", conjunction)
        yield _case(ext, "logical", f"{a} || {b}", disjunction)
    for expr, label in (
        ("!(4 > 1 && 6 < 2)", "true"), ("false || true && false", "false"),
        ("true ? false : true", "false"), ("(1 < 2 ? 7 : 2) > 3", "true"),
    ):
        yield _case(ext, "logical", expr, label)
    for kind, value, expr, label in (
        ("boolean", "true", "visible", "true"), ("boolean", "false", "visible", "false"),
        ("number", "6", "visible + 1 === 7", "true"), ("number", "7", "visible < 3", "false"),
    ):
        yield _case(ext, "local", expr, label, before=local("visible", kind, value))
    prefix = local("gap", "number", "2") + local("spanWidth", "number", "gap * 3")
    yield _case(ext, "local", "spanWidth >= 6", "true", before=prefix)
    yield _case(ext, "local", "spanWidth < gap", "false", before=prefix)
    for outer, test, otherwise, label in (
        ("true", "4 < 6", False, "true"), ("true", "4 > 6", False, "false"),
        ("false", "3 < 7", False, "excluded"), ("false", "3 > 7", False, "excluded"),
        ("false", "2 < 3", True, "true"), ("false", "2 > 3", True, "false"),
        ("true", "2 < 3", True, "excluded"), ("3 * 2 === 6", "4 > 2", True, "excluded"),
    ):
        yield _case(ext, "nested", test, label, outer=outer, otherwise=otherwise)
    if ext != "ets":
        for kind, value, label in (
            ("number", "0", "false"), ("number", "1", "true"), ("number", "-3", "true"),
            ("string", "''", "false"), ("string", "'0'", "true"), ("string", "' '", "true"),
        ):
            yield _case(ext, "conversion", "caption", label, before=local("caption", kind, value))
        for expr, label in (("0", "false"), ("1", "true"), ("2 - 2", "false"),
                            ("2 + 3", "true"), ("!0", "true"), ("!1", "false")):
            yield _case(ext, "conversion", expr, label)
    if ext == "js":
        for expr, label in (
            ("null", "false"), ("-0", "false"), ("''", "false"), ("'0'", "true"),
            ("1 === true", "false"), ("0 === false", "false"), ("1 === '1'", "false"),
            ("1 == true", "true"), ("1 == '1'", "true"), ("'' == 0", "true"),
            ("(0 || 7) === 7", "true"), ("('row' && 0) === 0", "true"),
            ("('row' || 'gap') === true", "false"), ("(0 && 8) === false", "false"),
        ):
            yield _case(ext, "type-pairs", expr, label)
        for expr, label in (
            ("[]", "true"), ("{}", "true"), ("0 / 0", "false"), ("1 / 0", "true"),
            ("0n", "false"), ("0.125", "true"), ("false && unseen", "false"),
            ("true || unseen", "true"),
        ):
            yield _case(ext, "extension", expr, label, panel="outside")
        yield _case(ext, "extension", "mark", "false", before="let mark;\n", panel="outside")
        for expr, label in (
            ("undefined", "false"), ("!undefined", "true"), ("NaN", "false"),
            ("Infinity", "true"), ("-Infinity", "true"), ("NaN === NaN", "false"),
            ("Infinity > 12", "true"), ("0 === NaN", "false"),
        ):
            yield _case(ext, "standard", expr, label, panel="environment")
    for expr in ("externalFlag", "layout.columns > 2", "sizes[index] > 1",
                 "externalFlag && false", "externalFlag || true"):
        yield _case(ext, "open-name", expr, "unknown", panel="open")
    yield _case(ext, "open-init", "flag", "unknown", after=local("flag", "boolean", "true"), panel="open")
    yield _case(ext, "open-init", "flag", "unknown", before=local("flag", "boolean", "sourceFlag"), panel="open")
    yield _case(ext, "open-init", "true", "unknown", before=local("width", "number", "sourceWidth"), panel="open")
    yield _case(ext, "open-path", "true", "unknown", outer="externalFlag", panel="open")
    yield _case(ext, "open-path", "false", "unknown", outer="externalFlag", otherwise=True, panel="open")


def _python_cases():
    for expr, label in (
        ("True", "true"), ("False", "false"), ("not True", "false"), ("not False", "true"),
        ("7 > 3", "true"), ("7 < 3", "false"), ("3 + 2 * 4 == 11", "true"),
        ("(3 + 2) * 4 == 11", "false"), ("10 - 4 <= 6", "true"), ("7 % 4 > 3", "false"),
    ):
        yield _case("py", "literal", expr, label)
    for a, b, conjunction, disjunction in (
        ("False", "False", "false", "false"), ("False", "True", "false", "true"),
        ("True", "False", "false", "true"), ("True", "True", "true", "true"),
    ):
        yield _case("py", "logical", f"{a} and {b}", conjunction)
        yield _case("py", "logical", f"{a} or {b}", disjunction)
    for expr, label in (
        ("not (4 > 1 and 6 < 2)", "true"), ("False or True and False", "false"),
        ("False if True else True", "false"), ("(7 if 1 < 2 else 2) > 3", "true"),
    ):
        yield _case("py", "logical", expr, label)
    for value, expr, label in (
        ("True", "visible", "true"), ("False", "visible", "false"),
        ("6", "visible + 1 == 7", "true"), ("7", "visible < 3", "false"),
    ):
        yield _case("py", "local", expr, label, before=f"visible = {value}\n")
    before = "gap = 2\nlength = gap * 3\n"
    yield _case("py", "local", "length >= 6", "true", before=before)
    yield _case("py", "local", "length < gap", "false", before=before)
    for outer, test, otherwise, label in (
        ("True", "4 < 6", False, "true"), ("True", "4 > 6", False, "false"),
        ("False", "3 < 7", False, "excluded"), ("False", "3 > 7", False, "excluded"),
        ("False", "2 < 3", True, "true"), ("False", "2 > 3", True, "false"),
        ("True", "2 < 3", True, "excluded"), ("3 * 2 == 6", "4 > 2", True, "excluded"),
    ):
        yield _case("py", "nested", test, label, outer=outer, otherwise=otherwise)
    for expr, label in (
        ("0", "false"), ("1", "true"), ("-3", "true"), ("None", "false"),
        ("''", "false"), ("'0'", "true"), ("' '", "true"), ("2 - 2", "false"),
        ("not 0", "true"), ("not 1", "false"),
    ):
        yield _case("py", "conversion", expr, label)
    for expr, label in (
        ("1 == True", "true"), ("0 == False", "true"), ("'1' == 1", "false"),
        ("'' == 0", "false"), ("None == False", "false"), ("(0 or 7) == 7", "true"),
        ("('row' and 0) == 0", "true"), ("('row' or 'gap') == True", "false"),
    ):
        yield _case("py", "type-pairs", expr, label)
    for expr, label in (
        ("[]", "false"), ("[0]", "true"), ("{}", "false"), ("0.125", "true"),
        ("False and unseen", "false"), ("True or unseen", "true"),
        ("False and (1 / 0)", "false"), ("True or (1 / 0)", "true"),
    ):
        yield _case("py", "extension", expr, label, panel="outside")
    for expr in ("external_flag", "layout.columns > 2", "sizes[index] > 1",
                 "external_flag and False", "external_flag or True"):
        yield _case("py", "open-name", expr, "unknown", panel="open")
    for expr, before, after in (
        ("flag", "", "flag = True\n"), ("flag", "flag = source_flag\n", ""),
        ("True", "width = source_width\n", ""), ("flag", "if False:\n    flag = True\n", ""),
    ):
        yield _case("py", "open-init", expr, "unknown", before=before, after=after, panel="open")
    for expr in ("1 / 0", "1 < '1'"):
        yield _case("py", "exception", expr, "unknown", panel="open")
    yield _case("py", "open-path", "True", "unknown", outer="external_flag", panel="open")
    yield _case("py", "open-path", "False", "unknown", outer="external_flag", otherwise=True, panel="open")


def fixtures():
    pairs = [pair for ext in _WEB for pair in _web_cases(ext)] + list(_python_cases())
    queries, labels = map(list, zip(*pairs, strict=True))
    if len(set(map(tuple, queries))) != len(queries):
        raise ValueError("duplicate source selection")
    return queries, labels


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def predict(queries):
    """Public API only. Labels are not passed to the predictor."""
    from jstring import Inspector

    answers, cold, warm = [], 0, 0
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if (ev.source_error(file) or not node or not node.parent or node.parent.type != "if_statement"
                or node.parent.child_by_field_name("condition") != node):
            raise ValueError("expected a complete if condition selection")
        answer = view.at(file, start, end, facts="guards")["facts"]["guards"]
        t1 = perf_counter_ns()
        repeat = view.at(file, start, end, facts="guards")["facts"]["guards"]
        t2 = perf_counter_ns()
        if answer != repeat:
            raise ValueError("unstable guard report")
        cold += t1 - t0
        warm += t2 - t1
        answers.append(answer)
    return dict(inputSha256=_digest(queries), predictionSha256=_digest(answers), answers=answers,
                coldNs=cold, warmNs=warm)


def classify(answer, item):
    """A verdict without the complete one-row partition proves nothing."""
    if answer.get("complete") is False:
        if answer.get("verdict") != "unknown" or not answer.get("reasons") or "counts" in answer:
            return "malformed"
        return "miss" if item["panel"] == "closed" else "unknown"
    counts = answer.get("counts")
    if (answer.get("complete") is not True or answer.get("reasons") != []
            or type(answer.get("inputs")) is not int or answer["inputs"] != 1
            or type(counts) is not dict or set(counts) != set(_KEYS)
            or any(type(x) is not int or x < 0 for x in counts.values()) or sum(counts.values()) != 1):
        return "malformed"
    assumptions = answer.get("assumptions", [])
    if type(assumptions) is not list or any(type(s) is not str or not s.strip() for s in assumptions):
        return "malformed"
    if item["panel"] == "open":
        return "overclaim"
    verdict, partition = _TRUTH[item["label"]]
    matches = answer.get("verdict") == verdict and tuple(counts[k] for k in _KEYS) == partition
    if assumptions:
        return "conditionalCorrect" if matches else "conditionalWrong"
    if matches and item["panel"] == "environment":
        return "unscoped"
    return "correct" if matches else "wrong"


def score(queries, labels, predicted):
    frozen_queries, frozen_labels = fixtures()
    if _digest(queries) != _digest(frozen_queries) or _digest(labels) != _digest(frozen_labels):
        raise ValueError("changed oracle")
    answers = predicted["answers"]
    if predicted["inputSha256"] != _digest(queries) or predicted["predictionSha256"] != _digest(answers):
        raise ValueError("changed predictions or query order")
    scores, outcomes = {}, []
    for item, result in zip(labels, answers, strict=True):
        panel = item["panel"]
        outcome = classify(result, item)
        outcomes.append(outcome)
        table = scores.setdefault(panel, {})
        for key in ("total", item["group"], item["language"], item["label"]):
            row = table.setdefault(key, Counter())
            row["queries"] += 1
            row[outcome] += 1
    return dict(schema=1, inputSha256=_digest(queries), labelSha256=_digest(labels),
                predictionSha256=_digest(answers), scores=scores, outcomes=outcomes)


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for command in ("freeze", "predict", "score"):
        parser = commands.add_parser(command)
        parser.add_argument("--inputs", type=Path, required=True)
        if command != "predict":
            parser.add_argument("--labels", type=Path, required=True)
        if command != "freeze":
            parser.add_argument("--predictions", type=Path, required=True)
        if command == "score":
            parser.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.command == "freeze":
        queries, labels = fixtures()
        _write(args.inputs, queries)
        _write(args.labels, labels)
        print(_digest(queries), _digest(labels))
    elif args.command == "predict":
        result = predict(_read(args.inputs))
        _write(args.predictions, result)
        print(result["predictionSha256"])
    else:
        result = score(_read(args.inputs), _read(args.labels), _read(args.predictions))
        _write(args.out, result)
        print(json.dumps(result["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
