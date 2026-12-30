"""Frozen, source-only exception routing exercises. Never import or run an example."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "fa453ddea15db7eacdaf96df4e79ebc1a48188e529017a5105bca51a29480e6f"
FROZEN = "cbd5702b20549860a97667f8151cbee0c25ae6fc5d9a446fe49a37592074c272"
FACT = "exception_routes"
_TYPES = {
    "java": dict(A="IllegalArgumentException", B="ArithmeticException", P="RuntimeException", E="Error",
                 C="ArrayIndexOutOfBoundsException", Y="IndexOutOfBoundsException", N="NullPointerException"),
    "python": dict(A="ValueError", B="ZeroDivisionError", P="Exception", E="BaseException",
                   C="IndexError", Y="LookupError"),
}
_CLAUSES = {"handler": {"except_clause", "catch_clause"}, "finally": {"finally_clause"},
            "else": {"else_clause"}, "throw": {"throw_statement", "raise_statement"},
            "rethrow": {"throw_statement", "raise_statement"}, "return": {"return_statement"},
            "write": {"local_variable_declaration", "expression_statement"}}


def _try(body, handlers=(), cleanup=None, other=None):
    return "try", body, handlers, cleanup, other


def _leaf(kind, label, value=""):
    return kind, label, value


def _raise(label, name="A"):
    return _leaf("throw", label, name)


def _write(label):
    return _leaf("write", label)


class _Text:
    """Expand marked neutral statements and recover only their syntax coordinates."""

    def __init__(self, lang, params, prefix):
        self.lang = lang
        self.java = lang == "java"
        self.file = "Drawing.java" if self.java else "drawing.py"
        self.text = ("// 图块\n" if self.java else "# 图块\n") + prefix
        self.text += ("class Drawing { static void layout(" + params + ") {\n" if self.java
                      else "def layout(" + params + "):\n")
        self.marks, self.types = {}, {}

    def line(self, level, text, label="", role=""):
        self.text += "    " * level
        if label:
            if label in self.marks:
                raise ValueError("duplicate anchor")
            self.marks[label] = len(self.text.encode()), role
        self.text += text + "\n"

    def suite(self, statements, level=1):
        types = _TYPES[self.lang]
        for stmt in statements:
            role = stmt[0]
            if role in {"try", "resource"}:
                _, body, handlers, cleanup, other = stmt
                header = "try" if role == "try" else "try (Shade shade = new Shade())"
                blocks = [("try", "", header, body)]
                for label, keys, variable, part in handlers:
                    names = [types.get(k, k) for k in keys.split()]
                    if self.java:
                        header = "catch (" + " | ".join(names) + " " + variable + ")"
                    elif keys == "*":
                        header = "except* ValueError"
                    elif not names:
                        header = "except"
                    else:
                        header = "except " + (names[0] if len(names) == 1 else "(" + ", ".join(names) + ")")
                        if variable:
                            header += " as " + variable
                    blocks.append(("handler", label, header, part))
                if other:
                    blocks.append(("else", other[0], "else", other[1]))
                if cleanup:
                    blocks.append(("finally", cleanup[0], "finally", cleanup[1]))
                for tag, label, header, content in blocks:
                    self.line(level, header + (" {" if self.java else ":"), label, tag)
                    self.suite(content, level + 1)
                    if self.java:
                        self.line(level, "}")
                continue
            _, label, value = stmt
            if role == "throw" and value.startswith("raw:"):
                text = value[4:]
            elif role == "throw":
                name = types[value]
                self.types[label] = ("java.lang." if self.java else "builtins.") + name
                text = ("throw null" if value == "N" else "throw new " + name + "()") if self.java else (
                    "raise " + name + "()")
            elif role == "rethrow":
                text = ("throw " if self.java else "raise ") + value if value else "raise"
            elif role == "write":
                text = ("int " if self.java else "") + "shade" + label + " = 2"
            elif role == "return":
                text = "return"
            else:
                text = value
            self.line(level, text + (";" if self.java else ""), label, role)

    def positions(self):
        from tree_sitter import Language, Parser
        if self.java:
            import tree_sitter_java as grammar
            self.text += "}}\n"
        else:
            import tree_sitter_python as grammar
        encoded = self.text.encode()
        root = Parser(Language(grammar.language())).parse(encoded).root_node
        if root.has_error:
            raise ValueError("generated syntax error")
        points = {}
        for label, (a, tag) in self.marks.items():
            node = root.descendant_for_byte_range(a, a + 1)
            while node and node.type not in _CLAUSES[tag]:
                node = node.parent
            if not node or node.start_byte != a:
                raise ValueError("invalid statement anchor")
            points[label] = dict(file=self.file, line=encoded[:a].count(b"\n") + 1,
                                 byteOffset=dict(start=a, end=node.end_byte))
        return points


def _end(token):
    return {"-": "normal", "R": "return"}.get(token, "throw")


def _event(kind, site, **details):
    return dict(kind=kind, site=site, **details)


def _when(site, incoming, outcome):
    effect = "handle" if outcome in {"-", "R"} else "rethrow" if outcome == incoming else "replace"
    return _event("handler", site, exception=incoming, completion=_end(outcome), effect=effect)


def _finally(site, pending, result="-"):
    if result == "-":
        effect = "resume"
    elif pending == "-":
        effect = "transfer"
    elif result == pending and result != "R":
        effect = "rethrow"
    elif result == "R" and pending != "R":
        effect = "suppress"
    else:
        effect = "override"
    return _event("finally", site, pending=_end(pending), completion=_end(result), effect=effect,
                  pendingException=pending if _end(pending) == "throw" else None)


def _new(site):
    return _event("throw", site, exception=site)


def _again(site, origin):
    return _event("rethrow", site, exception=origin)


def _case(lang, key, body, steps=None, result="-", *, select="x", group="boundary", params="", prefix=""):
    text = _Text(lang, params, prefix)
    text.suite(body)
    points = text.positions()

    def exception(token):
        return dict(type=text.types[token], origin=points[token]) if token else None

    expected = None
    if steps:
        events = []
        for item in steps:
            step = dict(item, site=points[item["site"]])
            for attr in ("exception", "pendingException"):
                if attr in item:
                    step[attr] = exception(item[attr])
            events.append(step)
        selected = next(i for i, event in enumerate(steps) if event["site"] == select)
        token = steps[selected]["exception"]
        expected = dict(selectedStep=selected, selectedException=exception(token),
                        selectedEscapes=token == result, exitsExceptionally=_end(result) == "throw",
                        completion="fallthrough" if result == "-" else _end(result),
                        outgoingException=exception(result) if _end(result) == "throw" else None, steps=events)
    return dict(key=f"{lang}-{key}", group=group if expected else "protect", lang=lang,
                file=text.file, source=text.text, selection=points[select], expected=expected)


def _matrix(lang):
    # Labels are a table over three independently varied dimensions. A
    # lower-case token denotes a specific allocation, even at equal types.
    handlers = (
        ("miss", "B", [_write("unused")], [], "x"),
        ("handled", "P", [_write("done")], [_event("write", "done")], "-"),
        ("return", "A", [_leaf("return", "ret")], [_event("return", "ret")], "R"),
        ("again", "A", [_leaf("rethrow", "r", "tone")], [_again("r", "x")], "x"),
        ("same", "A", [_raise("y")], [_new("y")], "y"),
        ("other", "A", [_raise("y", "B")], [_new("y")], "y"),
    )
    cleanups = (
        ("none", None, [], "-"),
        ("resume", ("f", [_write("mark")]), [_event("write", "mark")], "-"),
        ("return", ("f", [_leaf("return", "end")]), [_event("return", "end")], "R"),
        ("replace", ("f", [_raise("z")]), [_new("z")], "z"),
    )
    for handler, cleanup, outer in product(handlers, cleanups, ("narrow", "broad")):
        name, accepted, contents, actions, first = handler
        policy, final, tail, override = cleanup
        inner = _try([_raise("x")], [("h", accepted, "tone", contents)], final)
        if outer == "narrow":
            catches = [("k", "B", "other", [_write("keep")])]
        else:
            catches = [("k", "P", "other", [_leaf("rethrow", "out", "other")])]
        tree = _try([inner], catches, ("g", [_write("last")]))
        steps = [_new("x")]
        if name != "miss":
            steps.extend([_when("h", "x", first), *actions])
        if final:
            steps.extend([_finally("f", first, override), *tail])
        result = first if override == "-" else override
        if outer == "narrow" and result == "y" and name == "other":
            steps.extend([_when("k", "y", "-"), _event("write", "keep")])
            result = "-"
        elif outer == "broad" and result in {"x", "y", "z"}:
            steps.extend([_when("k", result, result), _again("out", result)])
        steps.extend([_finally("g", result), _event("write", "last")])
        yield _case(lang, f"{name}-{policy}-{outer}", [tree], steps, result, group="matrix")


def _controls(lang):
    java = lang == "java"
    x, seen, write = _raise("x"), _new("x"), _event("write", "w")
    done = ("h", "P", "issue", [_write("w")])
    yield _case(lang, "plain", [x], [seen], "x")
    yield _case(lang, "ordered", [_try([x], [("first", "B", "other", [_write("u")]),
                                           ("h", "A", "issue", [_write("w")]),
                                           ("last", "P", "next", [_write("v")])])],
                [seen, _when("h", "x", "-"), write])
    yield _case(lang, "multi", [_try([_raise("x", "C")], [("h", "B Y", "selected", [_write("w")])])],
                [seen, _when("h", "x", "-"), write])
    yield _case(lang, "outside", [_try([_raise("x", "E")], [done])], [seen], "x")
    yield _case(lang, "later", [_try([x], [done]), _raise("y")],
                [seen, _when("h", "x", "-"), write, _new("y")], "y")
    yield _case(lang, "handler-site", [_try([x], [("h", "A", "issue", [_raise("y", "B")]),
                                                 ("sibling", "B", "other", [_write("unused")])],
                                            ("f", [_write("w")]))],
                [seen, _when("h", "x", "y"), _new("y"), _finally("f", "y"), write], "y", select="y")
    yield _case(lang, "rethrow-site", [_try([x], [("h", "A", "issue", [_leaf("rethrow", "r", "issue")])])],
                [seen, _when("h", "x", "x"), _again("r", "x")], "x", select="r")
    yield _case(lang, "cleanup-site", [_try([x], cleanup=("f", [_raise("y")]))],
                [seen, _finally("f", "x", "y"), _new("y")], "y", select="y")
    yield _case(lang, "return-covered", [_try([_leaf("return", "ret")], cleanup=("f", [x]))],
                [_event("return", "ret"), _finally("f", "R", "x"), seen], "x")
    nested = _try([_raise("y", "B")], [("j", "B", "inner", [_write("w")])])
    yield _case(lang, "cleanup-nested", [_try([x], cleanup=("f", [nested]))],
                [seen, _finally("f", "x"), _new("y"), _when("j", "y", "-"), write], "x")
    repeat = _leaf("rethrow", "r", "issue" if java else "")
    yield _case(lang, "nested-restore", [_try([x], [("h", "A", "issue", [nested, repeat])])],
                [seen, _when("h", "x", "x"), _new("y"), _when("j", "y", "-"), write, _again("r", "x")], "x")
    yield _case(lang, "normal-final", [_try([x], [done], ("f", [_leaf("return", "ret")]))],
                [seen, _when("h", "x", "-"), write, _finally("f", "-", "R"), _event("return", "ret")], "R")
    yield _case(lang, "replaced-again", [_try([_try([x], cleanup=("f", [_raise("y")]))],
                                              cleanup=("g", [_raise("z")]))],
                [seen, _finally("f", "x", "y"), _new("y"), _finally("g", "y", "z"), _new("z")], "z")
    yield _case(lang, "unknown-type", [_try([x], [("u", "Tint", "problem", [_write("v")]), done])])
    yield _case(lang, "conditional", [_try([x], cleanup=("f", [_leaf("raw", "",
                "if (compact) return" if java else "if compact: return")]))],
                params="boolean compact" if java else "compact")
    yield _case(lang, "never", [_leaf("raw", "", "if (true) return" if java else "if True: return"), x])
    yield _case(lang, "external", [_try([x], cleanup=("f", [_leaf("raw", "", "repaint()")]))])
    yield _case(lang, "dynamic-throw", [_raise("x", "raw:" + ("throw error" if java else "raise error"))],
                params="RuntimeException error" if java else "error")
    yield _case(lang, "shadow", [x], prefix=("class IllegalArgumentException extends RuntimeException {}\n"
                                            if java else "ValueError = RuntimeError\n"))
    changed = "issue = new IllegalArgumentException()" if java else "issue = ValueError()"
    yield _case(lang, "reassigned", [_try([x], [("h", "A", "issue", [
                _leaf("raw", "", changed), _leaf("rethrow", "r", "issue")])])])
    if java:
        yield _case(lang, "null", [_try([_raise("x", "N")], [("h", "N", "issue", [_write("w")])])],
                    [seen, _when("h", "x", "-"), write])
        yield _case(lang, "resource", [("resource", [x], [], None, None)],
                    prefix="class Shade implements AutoCloseable { public void close() {} }\n")
        yield _case(lang, "import", [x], prefix="import paint.IllegalArgumentException;\n")
        yield _case(lang, "anonymous", [_raise("x", "raw:throw new IllegalArgumentException() {}")])
    else:
        yield _case(lang, "bare", [_try([x], [("h", "", "", [_leaf("rethrow", "r")])])],
                    [seen, _when("h", "x", "x"), _again("r", "x")], "x")
        yield _case(lang, "bare-final", [_try([x], cleanup=("f", [_leaf("rethrow", "r")]))],
                    [seen, _finally("f", "x", "x"), _again("r", "x")], "x")
        yield _case(lang, "else", [_try([_write("a")], [done], ("f", [_write("b")]), ("e", [x]))],
                    [_event("write", "a"), _event("else", "e"), seen, _finally("f", "x"),
                     _event("write", "b")], "x")
        yield _case(lang, "skip-else", [_try([x], [done], other=("e", [_raise("y")]))],
                    [seen, _when("h", "x", "-"), write])
        yield _case(lang, "group", [_try([x], [("h", "*", "", [_write("w")])])])
        yield _case(lang, "cause", [_raise("x", "raw:raise ValueError() from None")])
        yield _case(lang, "bare-outside", [_leaf("rethrow", "x")])
        yield _case(lang, "shadow-local", [x, _leaf("raw", "", "ValueError = RuntimeError")])
        yield _case(lang, "shadow-catch", [_try([x], [done])], params="Exception")


def _history(lang):
    for label, accepted, outcome in (("initial", "P", "-"), ("different", "B", "x"),
                                     ("unresolved", "Paint", None), ("restore", "P", "-")):
        body = [_try([_raise("x")], [("h", accepted, "issue", [_write("w")])])]
        steps = [_new("x")] if outcome == "x" else (
            [_new("x"), _when("h", "x", "-"), _event("write", "w")] if outcome else None)
        yield _case(lang, label, body, steps, outcome, group="edit")


def _rows():
    return [row for lang in _TYPES for row in (*_matrix(lang), *_controls(lang))]


def inventory():
    rows = _rows()
    history = {lang: list(_history(lang)) for lang in _TYPES}
    if (_digest([rows, history]) != FROZEN or len({r["key"] for r in rows}) != len(rows)
            or len({r["source"] for r in rows}) != len(rows)):
        raise ValueError("changed or duplicate exercise")
    return dict(sha256=FROZEN, rows=rows, history=history)


def classify(row, answer):
    if (answer.get("kind") != "exception-route" or answer.get("scope") != "current-function"
            or any(answer.get(k) != row["selection"][k] for k in ("line", "byteOffset"))):
        return "misaligned"
    expected = row["expected"]
    if answer.get("complete") is False:
        if (not answer.get("reasons") or answer.get("completion") != "unknown" or answer.get("steps") != []
                or any(answer.get(k) is not None for k in ("selectedStep", "selectedException",
                       "outgoingException", "selectedEscapes", "exitsExceptionally"))):
            return "invalid-unknown"
        return "protected" if expected is None else "missed"
    if expected is None:
        return "overclaim"
    if (answer.get("complete") is not True or answer.get("reasons") != [] or not answer.get("assumptions")
            or (row["lang"] == "python" and "standard Python builtins" not in answer["assumptions"])):
        return "invalid"
    for key in ("selectedException", "selectedEscapes", "exitsExceptionally", "completion",
                "outgoingException", "selectedStep", "steps"):
        if key not in answer or _digest(answer[key]) != _digest(expected[key]):
            return "wrong-" + key
    return "exact"


def _query(view, row, baseline):
    file = row["file"]
    span = row["selection"]["byteOffset"]
    start, end = span["start"], span["end"]
    if baseline:
        ans = view.at(file, start, end, facts="control,ir")
        if any(ans.get(k) != v for k, v in row["selection"].items()):
            raise ValueError("misaligned baseline")
        return {key: {k: value.get(k) for k in ("complete", "reasons", "selectedBlock", "selectedBlocks")}
                for key, value in ans["facts"].items()}
    from jstring.inspection import FACTS
    if FACT in FACTS:
        return view.at(file, start, end, facts=FACT)["facts"][FACT]
    from jstring.exception_routes import describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(file, start, end)
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), row["lang"]))


def measure(*, baseline=False, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    digest = engine_digest(root)
    if baseline and digest != BASELINE:
        raise ValueError("baseline changed")
    data = inventory()
    times = Counter()

    def run(row, before=None, *, edit=False):
        lane = "cold" if not edit else "updated" if before else "edit-cold"
        record = dict(key=row["key"], lang=row["lang"])
        view = None
        try:
            source = {row["file"]: row["source"]}
            start = perf_counter_ns()
            view = before.updated(source) if before else jstring.Inspector(source)
            answer = _query(view, row, baseline)
            times[lane] += perf_counter_ns() - start
            record["answer"] = deepcopy(answer)
            start = perf_counter_ns()
            again = _query(view, row, baseline)
            times[lane + "-repeat"] += perf_counter_ns() - start
            if again != record["answer"]:
                record["grade"] = "unstable"
            else:
                record["grade"] = "observed" if baseline else classify(row, answer)
        except Exception as exc:
            record.update(grade="error", reason=type(exc).__name__)
        return view, record

    source = data["rows"][::-1] if reverse else data["rows"]
    rows = sorted((run(r)[1] for r in source), key=lambda r: r["key"])
    history = []
    for versions in data["history"].values():
        saved, prev = [], None
        for row in versions:
            prev, current = run(row, prev, edit=True)
            current["coldEqual"] = current == run(row, edit=True)[1] if saved else None
            saved.append((row, prev, current))
            history.append(current)
        for row, view, current in saved:
            try:
                current["unchanged"] = current["answer"] == _query(view, row, baseline)
            except Exception:
                current["unchanged"] = False
    if engine_digest(root) != digest:
        raise ValueError("engine changed")
    counts = {}
    for lang in _TYPES:
        results = [r for r in rows if r["lang"] == lang]
        counts[lang] = dict(grades=Counter(r["grade"] for r in results))
        if baseline:
            for key in ("control", "ir"):
                counts[lang][key] = Counter("complete" if r.get("answer", {}).get(key, {}).get("complete")
                                            else "open" for r in results)
        else:
            counts[lang]["outcomes"] = Counter(
                "original" if r["answer"]["selectedEscapes"] else r["answer"]["completion"]
                for r in results if r["grade"] == "exact")
    return dict(engineSha256=digest, inputSha256=FROZEN, baseline=baseline, reverse=reverse,
                counts=counts, historyGrades=Counter(r["grade"] for r in history),
                unchanged=sum(row["unchanged"] for row in history),
                equivalent=sum(row["coldEqual"] is True for row in history),
                responseSha256=_digest([rows, history]), rows=rows, history=history,
                timesMs={k: round(v / 1e6, 3) for k, v in times.items()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    result = inventory() if args.mode == "freeze" else measure(baseline=args.mode == "baseline", reverse=args.reverse)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "history"}}, sort_keys=True))


if __name__ == "__main__":
    main()
