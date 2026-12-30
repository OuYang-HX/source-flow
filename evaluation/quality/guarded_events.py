"""Hand-labelled guarded event sequences. Only inert source text is generated."""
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

BASELINE = "a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53"
FROZEN = "b529a170710f0cf0e9d05f6f82ed6898495c8fc73e0f5f5f6a436823baffdac2"
FACT = "guarded_events"
_TYPES = {"java": "boolean", "python": "bool", "go": "bool", "c": "_Bool", "cpp": "bool",
          "typescript": "boolean", "tsx": "boolean", "arkts": "boolean", "javascript": ""}
_EXT = dict(java="java", python="py", go="go", c="c", cpp="cpp", typescript="ts", tsx="tsx",
            arkts="ets", javascript="js")
_ECMA = {"typescript", "tsx", "arkts", "javascript"}
_NAMES = ("wide", "dark", "still", "soft", "flat", "round", "bright")
_SET = {"A": (1, 1), "B": (0, 0), "T": (0, 1)}


def _if(test, then, other=()):
    return "if", test, then, other


def _while(test, body, other=()):
    return "loop", test, body, other


class _Source:
    def __init__(self, lang, count, mode):
        self.lang = lang
        self.python, self.go = lang == "python", lang == "go"
        self.file = "Sketch." + _EXT[lang]
        self.sites, self.formals = {}, []
        self.code = ("# " if self.python else "// ") + "画页\n"
        self.indent = int(lang == "java")
        kind = _TYPES[lang]
        if mode == "ambiguous":
            kind = {"python": "", "go": "Shade", "java": "Boolean", "c": "int", "cpp": "int",
                    "javascript": ""}.get(lang, "unknown")
        if self.go:
            self.code += "package art\n"
            if mode == "ambiguous":
                self.code += "type Shade bool\n"
        elif self.lang == "java":
            self.code += "class Sketch {\n"
        for letter in "ABCDT":
            self.code += "    " * self.indent + self.signature("note" + letter) + (" pass\n" if self.python else "}\n")
        if mode == "escape":
            self.code += "    " * self.indent + self.signature("keep", self.param("value", kind))
            self.code += " pass\n" if self.python else "}\n"
        self.code += "    " * self.indent
        self.start = len(self.code.encode())
        args = ", ".join(self.param(k, kind) for k in _NAMES[:count])
        head = self.signature("draw", args)
        for name in _NAMES[:count]:
            a = self.start + head.index(name)
            self.formals.append(self.pos(a, a + len(name)))
        self.code += head + "\n"

    def param(self, name, kind):
        if not kind:
            return name
        if self.python or self.lang in _ECMA:
            return name + ": " + kind
        if self.go:
            return name + " " + kind
        return kind + " " + name

    def signature(self, name, args=""):
        if self.python:
            return f"def {name}({args}):"
        if self.go:
            return f"func {name}({args}) " + "{"
        if self.lang in _ECMA:
            result = "" if self.lang == "javascript" else ": void"
            return f"function {name}({args}){result} " + "{"
        if self.lang == "c" and not args:
            args = "void"
        return ("static " if self.lang == "java" else "") + f"void {name}({args}) " + "{"

    def pos(self, a, b):
        return dict(file=self.file, line=self.code.encode()[:a].count(b"\n") + 1, byteOffset=dict(start=a, end=b))

    def test(self, expr):
        if self.python:
            return expr
        result = expr.replace("not ", "!").replace(" and ", " && ").replace(" or ", " || ")
        result = result.replace("True", "1" if self.lang == "c" else "true")
        result = result.replace("False", "0" if self.lang == "c" else "false")
        if self.lang in _ECMA:
            result = result.replace("==", "===").replace("!=", "!==")
        return result

    def suite(self, plan, depth):
        for stmt in plan:
            if isinstance(stmt, str):
                for letter in stmt:
                    text = {"K": "break", "N": "continue", "R": "return", "X": "wide = " + self.test("False"),
                            "E": "keep(wide)"}.get(letter, "note" + letter + "()")
                    if not self.python and not self.go:
                        text += ";"
                    self.code += "    " * depth
                    start = len(self.code.encode())
                    if letter in self.sites:
                        raise ValueError("duplicate statement label")
                    self.sites[letter] = self.pos(start, start + len(text))
                    self.code += text + "\n"
                continue
            tag, test, body, alternate = stmt
            keyword = "if" if tag == "if" else "for" if self.go else "while"
            test = self.test(test)
            if not self.go and not self.python:
                test = "(" + test + ")"
            self.code += "    " * depth + keyword + " " + test + (":\n" if self.python else " {\n")
            self.suite(body, depth + 1)
            if alternate:
                self.code += "    " * depth + ("else:\n" if self.python else "} else {\n")
                self.suite(alternate, depth + 1)
            if not self.python:
                self.code += "    " * depth + "}\n"

    def render(self, plan):
        self.suite(plan, self.indent + 1)
        if not self.python:
            self.code += "    " * self.indent + "}\n"
        end = len(self.code.encode()) - 1
        self.sites["."] = self.pos(end, end)
        if self.indent:
            self.code += "}\n"
        return dict(start=self.start, end=end)


def _visits(word, rows, target, initial):
    """Read one manually provided finite word or ultimately periodic word."""
    prefix, star, period = word.partition("*")
    if not (star and period and "." not in word or not star and prefix.endswith(".")):
        raise ValueError("expected a terminating or periodic trace")
    seen, visits, path = set(), [], []
    state, repeated = initial, False
    chunk = prefix
    while True:
        for event in chunk:
            path.append(event)
            after = rows[event][state] if event in rows else state
            if event == target:
                visits.append((state, after, repeated, "".join(path)))
                repeated = True
            state = after
        if not period or (state, repeated) in seen:
            return visits
        seen.add((state, repeated))
        chunk = period


def _case(lang, name, count, plan, words, *, target="T", rows=None, initial=0, allowed=(1,), phase="before",
          mode="typed"):
    source = _Source(lang, count, mode)
    fn = source.render(plan)
    rows = rows or {tag: row for tag, row in _SET.items() if tag in source.sites}
    if target == ".":
        phase = "exit"
    selected = fn if phase == "exit" else source.sites[target]["byteOffset"]
    events = [dict(**source.sites[tag]["byteOffset"], next=list(table)) for tag, table in rows.items()]
    contract = dict(events=events, initial=initial, allowed=list(allowed), phase=phase)
    query = dict(key=lang + "/" + name, language=lang, file=source.file, source=source.code,
                 selected=selected, contract=contract)
    label = dict(key=query["key"], target=target, events=list(rows), sites=source.sites,
                 parameters=source.formals, visits=None)
    if words is None:
        return query, label
    visits = []
    for inputs, word in zip(product((False, True), repeat=count), words.split(), strict=True):
        if not set(word.replace("*", "")) <= source.sites.keys():
            raise ValueError("unmarked event")
        visits.append(dict(inputs=list(inputs), hits=[list(row) for row in _visits(word, rows, target, initial)]))
    label.update(visits=visits)
    return query, label


def _cases(lang):
    def case(*args, **kwargs):
        return _case(lang, *args, **kwargs)

    x, y = "wide", "dark"
    yield case("constant", 0, [_if("True", "A", "B"), "T"], "AT.")
    yield case("absent", 0, [_if("False", "AT")], ".")
    yield case("ambiguous", 1, [_if(x, "A"), "T"], None, mode="ambiguous")
    if lang == "javascript":
        return
    yield case("same", 1, [_if(x, "A"), _if(x, "T")], ". AT.")
    yield case("opposite", 1, [_if(x, "A"), _if("not wide", "T")], "T. A.")
    yield case("mixed", 2, [_if(x, "A"), _if("wide or dark", "T")], ". T. AT. AT.")
    yield case("impossible", 1, [_if(x, ["A", _if("not wide", "T")])], ". A.")
    yield case("exclude", 2, [_if("wide != dark", "A"), _if("wide == dark", "T")], "T. A. A. T.")
    yield case("equivalent", 2, [_if("wide and dark", "A"), _if("not (not wide or not dark)", "T")],
               ". . . AT.")
    yield case("deferred", 2, [_if(x, "A"), _if(y, "B"), _if("wide == dark", "T")], "T. B. A. ABT.",
               rows={"A": (1, 1, 1), "B": (2, 2, 2), "T": (1, 0, 1)}, phase="after")
    yield case("early", 1, [_if(x, "R"), _if("not wide", "A"), "T"], "AT. R.")
    yield case("return", 1, [_if(x, "A"), _if(x, "R"), "B"], "B. AR.", target="R",
               rows={"A": (1, 1, 1), "B": (0, 0, 0), "R": (2, 0, 2)}, phase="after", allowed=(0,))
    yield case("exit", 1, [_if(x, "A", "B"), _if(x, "C", "D")], "BD. AC.", target=".",
               rows={"A": (1, 1, 1), "B": (2, 2, 2), "C": (0, 1, 0), "D": (0, 0, 1)})
    yield case("exit-early", 1, [_if(x, "AR"), _if(x, "B")], ". AR.", target=".", initial=1)
    yield case("cycle", 1, [_while(x, "AT")], ". *AT", rows={"A": (1, 2, 3, 0)}, allowed=(0, 2))
    yield case("no-exit", 1, [_while(x, ["A", _if("not wide", "K")]), "T"], "T. *A")
    yield case("break", 1, [_while(x, ["A", _if(x, "K"), "B"]), "T"], "T. AKT.")
    yield case("continue", 2, [_while(x, [_if(y, "N"), "ATK"]), "C"], "C. C. ATKC. *N")
    yield case("revisit", 2, [_while(x, [_if(y, "A"), "T", _if("not dark", "K")])],
               ". . TK. *AT", rows={"A": (1, 1), "T": (1, 0)}, phase="after")
    yield case("finite-exits", 2, [_while(x, [_if(y, "AK"), "B"])], ". . *B AK.", target=".")
    yield case("loop-return", 1, [_while(x, "AR"), _if(x, "B")], ". AR.", target=".")
    yield case("write", 1, [_if(x, "A"), "X", _if(x, "T")], None)
    yield case("escape", 1, ["E", _if(x, "AT")], None, mode="escape")
    yield case("budget", 7, [_if(x, "A"), _if("bright", "T")], None)
    if lang == "python":
        yield case("loop-else", 2, [_while(x, [_if(y, "AK"), "N"], "B"), "T"], "BT. BT. *N AKT.")


def _edits(lang):
    for index, (expr, words, mode) in enumerate((("wide", ". AT.", "typed"), ("not wide", "T. A.", "typed"),
                                                 ("wide", None, "ambiguous"), ("wide", ". AT.", "typed"))):
        yield _case(lang, "edit-" + str(index), 1, [_if("wide", "A"), _if(expr, "T")], words, mode=mode)


def _data():
    cases = [row for lang in _TYPES for row in _cases(lang)]
    edits = {lang: list(_edits(lang)) for lang in _TYPES if lang != "javascript"}
    if len({(q["file"], q["source"]) for q, _ in cases}) != len(cases):
        raise ValueError("duplicate source per grammar")
    return cases, edits


def inventory():
    pairs, edits = _data()
    if _digest([pairs, edits]) != FROZEN:
        raise ValueError("changed plans, labels or ordered inputs")
    return dict(sha256=FROZEN, pairs=pairs, edits=edits)


def _position(item):
    return {key: item[key] for key in ("file", "line", "byteOffset")}


def _anchor_trace(label, graph, report):
    sites = label["sites"]
    blocks = graph["blocks"]
    tags, by_block = {}, {}
    for tag, site in sites.items():
        owners = [r["id"] for r in blocks if r["byteOffset"] == site["byteOffset"]]
        if len(owners) != 1:
            raise ValueError("cannot audit statement coordinate")
        tags[tag] = owners[0]
        by_block[owners[0]] = tag
    if report["target"] != dict(sites[label["target"]], block=tags[label["target"]]):
        raise ValueError("wrong target")
    if report["events"] != [dict(sites[t], block=tags[t]) for t in label["events"]]:
        raise ValueError("wrong events")
    return by_block


def _audit(query, label, report, graph, expected):
    try:
        if not graph["complete"]:
            return "open-graph"
        tags = _anchor_trace(label, graph, report)
        edges = {(e["from"], e["to"]) for e in graph["edges"]}
        for w in report["witnesses"]:
            key = w["before"], w["after"], w["repeated"]
            data = w["inputs"]
            if (type(data) is not list or any(type(x) is not bool for x in data)
                    or type(w["supportCount"]) is not int or w["supportCount"] != len(expected[key])):
                return "wrong-support"
            blocks = w["blocks"]
            if (not blocks or blocks[0] != 0 or blocks[-1] != report["target"]["block"]
                    or any(type(i) is not int for i in blocks)
                    or any((a, b) not in edges for a, b in zip(blocks, blocks[1:]))):
                return "wrong-edges"
            # A witness must agree with the independently written atomic
            # trace for this vector, including every prior visit and jump.
            path = "".join(tags[b] for b in blocks if b in tags)
            if path not in expected[key].get(tuple(data), set()):
                return "wrong-path"
    except (ValueError, TypeError, KeyError, IndexError):
        return "invalid-evidence"
    return "exact"


def classify(query, label, report, graph, *, baseline=False):
    if report.get("complete") is False:
        if baseline:
            return "unknown"
        if (report.get("status") != "unknown" or report.get("phase") != "unknown" or not report.get("reasons")
                or any(report.get(k) is not None for k in ("target", "inputCount", "reachedInputs"))
                or any(report.get(k) != [] for k in ("events", "states", "before", "after",
                                                     "witnesses", "parameters", "assumptions"))):
            return "invalid-unknown"
        return "protected" if label["visits"] is None else "missed"
    if report.get("complete") is not True or report.get("reasons") != []:
        return "invalid"
    if label["visits"] is None:
        return "outside-model" if baseline else "overclaim"
    expected = {}
    for row in label["visits"]:
        for before, after, repeated, path in row["hits"]:
            bucket = expected.setdefault((before, after, repeated), {})
            bucket.setdefault(tuple(row["inputs"]), set()).add(path)
    actual = {(w["before"], w["after"], w["repeated"]) for w in report["witnesses"]}
    if baseline:
        return ("same-visits" if actual == expected.keys() else "extra-visits"
                if expected.keys() < actual else "missing-visits")
    if actual != expected.keys() or len(report["witnesses"]) != len(actual):
        return "wrong-visits"
    if any(type(s) is not int or type(t) is not int or type(r) is not bool for s, t, r in actual):
        return "invalid-visit"
    before = sorted({s for s, _, _ in expected})
    after = sorted({t for _, t, _ in expected})
    phase, allowed = query["contract"]["phase"], set(query["contract"]["allowed"])
    states = after if phase == "after" else before
    status = ("unreachable" if not states else "all" if set(states) <= allowed else "none"
              if allowed.isdisjoint(states) else "mixed")
    values = dict(kind="guarded-events", phase=phase, status=status, before=before, after=after, states=states,
                  parameters=label["parameters"], inputCount=len(label["visits"]),
                  reachedInputs=sum(bool(item["hits"]) for item in label["visits"]))
    for key, value in values.items():
        if _digest(report.get(key)) != _digest(value):
            return "wrong-" + key
    if not report.get("assumptions") or "independent condition outcomes" in report["assumptions"]:
        return "missing-assumptions"
    return _audit(query, label, report, graph, expected)


def _query(view, query, baseline):
    file, location, obj = query["file"], query["selected"], query["contract"]
    fact = "event_protocol" if baseline else FACT
    from jstring.inspection import FACTS
    if fact in FACTS:
        return view.assess(file, **location, fact=fact, contract=obj)["facts"][fact]
    from jstring.event_protocol import ProtocolContract
    from jstring.guarded_events import describe
    from jstring.structure import enclosing
    ev = view.evaluator
    node = ev.exact_node(file, **location)
    events = tuple(ev.exact_node(file, r["start"], r["end"]) for r in obj["events"])
    transitions = tuple(tuple(r["next"]) for r in obj["events"])
    contract = ProtocolContract(file, node, events, transitions, obj["initial"], tuple(obj["allowed"]), obj["phase"])
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), query["language"]), contract=contract)


def measure(*, baseline=False, reverse=False):
    import jstring
    directory = Path(jstring.__file__).parent
    digest = engine_digest(directory)
    if baseline and digest != BASELINE:
        raise ValueError("unexpected baseline package")
    data, times = inventory(), Counter()

    def run(pair, previous=None, *, edit=False):
        query, label = pair
        file = query["file"]
        lane = "new" if not edit else "edit" if previous else "fresh-edit"
        result = dict(key=query["key"], language=query["language"])
        view = None
        try:
            source = {file: query["source"]}
            start = perf_counter_ns()
            view = previous.updated(source) if previous else jstring.Inspector(source)
            answer = _query(view, query, baseline)
            times[lane] += perf_counter_ns() - start
            result["answer"] = deepcopy(answer)
            start = perf_counter_ns()
            again = _query(view, query, baseline)
            times[lane + "-repeat"] += perf_counter_ns() - start
            graph = view.at(file, **query["selected"], facts="control")["facts"]["control"]
            result["grade"] = ("unstable" if again != result["answer"]
                               else classify(query, label, answer, graph, baseline=baseline))
        except Exception as exc:
            result.update(grade="error", reason=type(exc).__name__)
        return view, result

    pairs = data["pairs"]
    rows = sorted((run(pair)[1] for pair in (pairs[::-1] if reverse else pairs)), key=lambda r: r["key"])
    history = []
    for versions in data["edits"].values():
        saved, prev = [], None
        for pair in versions:
            prev, result = run(pair, prev, edit=True)
            result["coldEqual"] = result == run(pair, edit=True)[1] if saved else None
            saved.append((pair[0], prev, result))
            history.append(result)
        for query, view, result in saved:
            try:
                result["unchanged"] = _query(view, query, baseline) == result["answer"]
            except Exception:
                result["unchanged"] = False
    if engine_digest(directory) != digest:
        raise ValueError("analysis package changed")
    return dict(engineSha256=digest, inputSha256=FROZEN, responseSha256=_digest([rows, history]),
                baseline=baseline, reverse=reverse, rows=rows, history=history,
                grades=Counter(r["grade"] for r in rows),
                languages={lang: Counter(r["grade"] for r in rows if r["language"] == lang) for lang in _TYPES},
                status=Counter(r.get("answer", {}).get("status", "missing") for r in rows),
                historyGrades=Counter(r["grade"] for r in history),
                equivalent=sum(item["coldEqual"] is True for item in history),
                unchanged=sum(item["unchanged"] for item in history),
                timesMs={key: round(value / 1e6, 3) for key, value in times.items()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--out", type=Path, required=True)
    options = cli.parse_args()
    result = inventory() if options.mode == "freeze" else measure(
        baseline=options.mode == "baseline", reverse=options.reverse)
    _save(options.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "history", "pairs", "edits", "languages"}},
                     sort_keys=True))


if __name__ == "__main__":
    main()
