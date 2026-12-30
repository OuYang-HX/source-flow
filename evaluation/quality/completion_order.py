"""Frozen classroom statement orders. Parse inert text only, never import a sample."""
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

BASELINE = "764d957010f6a1243b1526d356f8be9daa216084fc02983801101b6513f96bce"
FROZEN = "4bf91af1b722bd2006144c43d0972a265531abe8a148a0d140ba2e1dd3b3896a"
FACT = "completion_order"
_LANGS = ("java", "python")
_EXITS = ("fallthrough", "return", "throw")
_TYPES = {
    "java": dict(X="IllegalArgumentException", Z="IllegalArgumentException", Y="ArithmeticException",
                 P="RuntimeException", T="Throwable"),
    "python": dict(X="ValueError", Z="ValueError", Y="ZeroDivisionError", P="Exception", T="BaseException"),
}


def _if(condition, yes, no=()):
    return "if", condition, yes, no


def _try(body, *handlers, final=(), other=()):
    return "try", body, handlers, final, other


class _Page:
    """Only render statement coordinates. No control flow or type matching here."""

    def __init__(self, lang, count):
        self.java = lang == "java"
        self.types = _TYPES[lang]
        self.file = "Notebook.java" if self.java else "notebook.py"
        params = ("left", "right", "wide", "dark", "line", "bold", "thin")[:count]
        if self.java:
            self.source = "// 画册\nclass Notebook {\n    static void mark() {}\n"
            header = "static void draw(" + ", ".join("boolean " + p for p in params) + ") {"
        else:
            self.source = "# 画册\ndef mark(): pass\n"
            header = "def draw(" + ", ".join(params) + "):"
        self.sites = {}
        self.line(int(self.java), header)
        self.begin = len(self.source.encode()) - len(header.encode()) - 1

    def line(self, level, expression, tag=""):
        self.source += "    " * level
        if tag:
            if tag in self.sites:
                raise ValueError("repeated label")
            start = len(self.source.encode())
            self.sites[tag] = dict(file=self.file, line=self.source.count("\n") + 1,
                                   byteOffset=dict(start=start, end=start + len(expression.encode())))
        self.source += expression + "\n"

    def condition(self, test):
        if self.java:
            return test.replace(" and ", " && ").replace(" or ", " || ").replace("not ", "!").replace("False", "false")
        return test

    def action(self, label):
        if label in "ABCDE":
            return ("int " if self.java else "") + "tile" + label + " = 1"
        if label in "XYZ":
            return ("throw new " if self.java else "raise ") + self.types[label] + "()"
        if label == "W":
            return ("boolean " if self.java else "") + self.condition("paint = left and not right")
        return {"N": "return", "U": "return", "M": "mark()", "R": "throw issue" if self.java else "raise",
                "S": "throw outer" if self.java else "raise outer", "L": self.condition("left = not left"),
                "F": self.condition("paint = not paint"), "Q": "paint = left",
                "H": "int ink = 1 / 0" if self.java else "ink = 1 / 0",
                "J": "raise", "K": "raise ValueError() from None", "V": "ValueError = TypeError",
                "G": "yield 1"}[label]

    def suite(self, body, depth):
        for stmt in body:
            if isinstance(stmt, str):
                for tag in stmt:
                    self.line(depth, self.action(tag) + (";" if self.java else ""), tag)
                continue
            if stmt[0] == "if":
                _, condition, yes, no = stmt
                guard = self.condition(condition)
                sections = [("if (" + guard + ")" if self.java else "if " + guard, yes), ("else", no)]
            elif stmt[0] == "loop":
                sections = [("while (left)" if self.java else "while left", stmt[1])]
            else:
                _, part, handlers, final, other = stmt
                sections = [("try", part)]
                for key, alias, block in handlers:
                    name = self.types.get(key, key)
                    header = "catch (" + name + " " + alias + ")" if self.java else "except " + name + " as " + alias
                    sections.append((header, block))
                sections.extend([("else", other), ("finally", final)])
            for header, part in sections:
                if part:
                    self.line(depth, header + (" {" if self.java else ":"))
                    self.suite(part, depth + 1)
                    if self.java:
                        self.line(depth, "}")

    def finish(self, body):
        from tree_sitter import Language, Parser
        self.suite(body, 1 + int(self.java))
        if self.java:
            import tree_sitter_java as grammar
            self.source += "    }\n}\n"
        else:
            import tree_sitter_python as grammar
        root = Parser(Language(grammar.language())).parse(self.source.encode()).root_node
        if root.has_error:
            raise ValueError("invalid example syntax")
        fn = root.named_descendant_for_byte_range(self.begin, self.begin + 1)
        while fn and fn.type not in {"method_declaration", "function_definition"}:
            fn = fn.parent
        if not fn or fn.start_byte != self.begin:
            raise ValueError("missing function")
        for site in self.sites.values():
            start, end = site["byteOffset"].values()
            if root.named_descendant_for_byte_range(start, end).byte_range != (start, end):
                raise ValueError("not an exact node")
        return dict(start=self.begin, end=fn.end_byte)


def _summary(rows, size):
    success = sum(row["matched"] == size for row in rows)
    status = ("unreachable" if not rows else "none" if success == 0 else "all" if success == len(rows) else "mixed")
    return dict(status=status, total=len(rows), ordered=success)


def _expected(page, count, chain, table):
    """A handwritten row lists visited statements then / and the final transfer.

    X/Y/Z name the creating throw site, including after rethrows. A period is
    normal fallthrough and N is a completed return. No source is interpreted.
    """
    if table is None:
        return None
    rows, examples = [], {}
    for inputs, token in zip(product((False, True), repeat=count), table.split(), strict=True):
        trace, final = token.split("/")
        if (len(set(trace)) != len(trace) or not set(trace) <= page.sites.keys()
                or final not in {".", "N", "X", "Y", "Z"} or (final in "XYZ" and final not in trace)
                or final == "N" and not set(trace) & set("NU")):
            raise ValueError("invalid manual transfer")
        if chain[0] not in trace:
            continue
        events = [chain.index(label) for label in trace if label in chain]
        # Each statement occurs at most once. Match a prefix by strictly
        # increasing ranks, ignoring any earlier, out-of-order occurrence.
        last = trace.index(chain[0])
        matched = 0
        for site in chain[1:]:
            if site not in trace or trace.index(site) <= last:
                break
            last = trace.index(site)
            matched += 1
        completion = {".": "fallthrough", "N": "return"}.get(final, "throw")
        ex = None
        if completion == "throw":
            ex = dict(type=("java.lang." if page.java else "builtins.") + page.types[final],
                      origin=page.sites[final])
        row = dict(inputs=list(inputs), events=events, matched=matched, completion=completion, outgoingException=ex)
        rows.append(row)
        examples.setdefault((completion, matched), dict(inputs=list(inputs), steps=[page.sites[k] for k in trace]))
    size = len(chain) - 1
    return dict(status=_summary(rows, size)["status"], inputCount=1 << count, entered=len(rows),
                skipped=(1 << count) - len(rows), executions=rows, witnesses=list(examples.values()),
                exits={kind: _summary([r for r in rows if r["completion"] == kind], size) for kind in _EXITS})


def _case(lang, key, count, body, chain, table=None):
    page = _Page(lang, count)
    function = page.finish(body)
    if len(set(chain)) != len(chain) or not 2 <= len(chain) <= 5:
        raise ValueError("invalid contract")
    return dict(key=lang + "/" + key, lang=lang, file=page.file, source=page.source, function=function,
                anchors=[page.sites[label] for label in chain],
                throws=[site for k, site in page.sites.items() if k in "XYZRSJK"],
                expected=_expected(page, count, chain, table))


def _sheets(lang):
    def case(*args):
        return _case(lang, *args)

    a, b = "left", "right"
    match, other = ("X", "issue", "B"), ("Y", "issue", "C")
    yield case("ordered", 0, "AB", "AB", "AB/.")
    yield case("backwards", 0, "BA", "AB", "BA/.")
    yield case("call", 0, "AMB", "AM", "AMB/.")
    yield case("skipped", 1, [_if(a, "N"), "AB"], "AB", "AB/. N/N")
    yield case("early", 1, ["A", _if(a, "N"), "B"], "AB", "AB/. AN/N")
    yield case("first-missing", 1, [_if("left and not left", "A"), "B"], "AB", "B/. B/.")
    yield case("same", 1, [_if(a, "A"), _if(a, "B")], "AB", "/. AB/.")
    yield case("opposite", 1, [_if(a, "A"), _if("not left", "B")], "AB", "B/. A/.")
    yield case("update", 1, [_if(a, "A"), "L", _if(a, "B")], "AB", "LB/. AL/.")
    yield case("local", 2, ["W", _if("paint", "A"), "F", _if("not paint", "B")],
               "AFB", "WF/. WF/. WAFB/. WF/.")
    yield case("logical", 2, [_if("left or right", "A"), _if("left != right", "B")],
               "AB", "/. AB/. AB/. A/.")
    yield case("either", 2, [_if(a, "A", "M"), _if(b, "B", "N"), "C"],
               "ABC", "MN/N MBC/. AN/N ABC/.")
    yield case("normal-finally", 0, [_try("A", final="B"), "C"], "ABC", "ABC/.")
    yield case("return-finally", 0, [_try("AN", final="B")], "NB", "ANB/N")
    yield case("conditional-return", 1, [_try(["A", _if(a, "N")], final="B"), "C"],
               "ABC", "ABC/. ANB/N")
    yield case("conditional-cleanup", 1, [_try("AN", final=[_if(a, "B")])], "AB", "AN/N ANB/N")
    yield case("reverse-cleanup", 1, [_try(["A", _if(a, "N")], final="CB"), "D"],
               "ABCD", "ACBD/. ANCB/N")
    yield case("throw-after-call", 0, [_try("MX", final="B")], "MB", "MXB/X")
    yield case("uncaught", 0, [_try("AX", other, final="D")], "AC", "AXD/X")
    yield case("throw-is-first", 0, [_try("AX", other, match, final="D")], "XBD", "AXBD/.")
    yield case("typed", 1, [_try(["A", _if(a, "X", "Y")], match, other, final="D")],
               "ABD", "AYCD/. AXBD/.")
    yield case("unconditional-rethrow", 0, [_try("AX", ("P", "issue", "BR"), final="C")],
               "BRC", "AXBRC/X")
    yield case("catch-return", 1, [_try("AX", ("P", "issue", [_if(a, "N"), "B"]), final="C")],
               "AB", "AXBC/. AXNC/N")
    yield case("same-type-replace", 0, [_try("AX", ("P", "issue", "BZ"), final="C")],
               "AXZC", "AXBZC/Z")
    yield case("replace-return", 1, [_try("AN", final=[_if(a, "Y"), "B"])],
               "AB", "ANB/N ANY/Y")
    yield case("suppress", 1, [_try("AX", final=[_if(a, "N"), "B"])],
               "AB", "AXB/X AXN/N")
    yield case("override", 2, [_try(["A", _if(a, "X", "N")], final=[_if(b, "Y"), "B"])],
               "AB", "ANB/N ANY/Y AXB/X AXY/Y")
    yield case("exit-kinds", 2, [_try(["A", _if(a, "X"), _if(b, "N"), "B"], final="C")],
               "AC", "ABC/. ANC/N AXC/X AXC/X")
    yield case("trigger-in-cleanup", 1, [_try([_if(a, "X")], final="A"), "B"],
               "AB", "AB/. XA/X")
    yield case("handler-only", 1, [_try([_if(a, "X")], ("P", "issue", "A"), final="B")],
               "AB", "B/. XAB/.")
    yield case("handler-missed", 0, [_try("X", ("Y", "issue", "A"), final="B")],
               "AB", "XB/X")
    inner = _try("AX", ("P", "issue", "BR"), final="C")
    yield case("nested-rethrow", 0, [_try([inner], ("P", "outer", "D"), final="E")],
               "ABCDE", "AXBRCDE/.")
    yield case("outer-match", 1, [_try([_try("AX", final=[_if(a, "Y"), "B"])],
                                       ("Y", "outer", "C"), final="D")], "ACD", "AXBD/X AXYCD/.")
    yield case("outer-active", 0, [_try("X", ("X", "outer", [
        "A", _try("Y", ("Y", "issue", "B")), "S"]), final="C")], "ABSC", "XAYBSC/X")
    yield case("nested-finally", 1, [_try([_try("AN", final=[_if(a, "X"), "B"])], final="C")],
               "AC", "ANBC/N ANXC/X")
    yield case("finally-branch", 2, [_try([_if(a, "A"), _if(b, "X")], final=[_if(a, "B")])],
               "AB", "/. X/X AB/. AXB/X")
    yield case("correlation", 2, ["W", _try([_if(a, "A"), _if(b, "N")], final=[_if("paint", "B")])],
               "AB", "W/. WN/N WAB/. WAN/N")
    yield case("handler-update", 2, ["W", _try([_if("paint", "X"), "A"], ("X", "issue", "Q"),
                                              final=[_if("paint", "B")])],
               "AB", "WA/. WA/. WXQB/. WA/.")

    # Unknown is compulsory. A valid prefix or a single analyzable input
    # must not earn credit for any of these open programs.
    yield case("unsupported-loop", 1, ["A", ("loop", "L"), "B"], "AB")
    yield case("uncertain-expression", 1, [_try("A", final=[_if(a, "H"), "B"])], "AB")
    yield case("too-many-parameters", 7, [_if("thin", "A"), "B"], "AB")
    yield case("unsupported-guard", 0, ["A", _if("1 < 2", "B")], "AB")
    if lang == "java":
        yield case("unconfirmed-handler", 0, [_try("AX", ("IllegalThreadStateException", "issue", "B"))], "AB")
    else:
        yield case("else", 1, [_try(["A", _if(a, "X")], ("P", "issue", "C"), other="B", final="D")],
                   "ABD", "ABD/. AXCD/.")
        yield case("else-throw", 0, [_try("A", ("P", "issue", "C"), other="X", final="B")],
                   "AB", "AXB/X")
        yield case("bare-in-finally", 0, [_try("AX", final="BR")], "ABR", "AXBR/X")
        yield case("bare-outside", 0, "ABJ", "AB")
        yield case("cause", 0, [_try("AK", final="B")], "AB")
        yield case("local-shadow", 0, ["V", _try("AX", match)], "AB")
        yield case("generator", 0, "AGB", "AB")


def _history(lang):
    for i, test in enumerate(("left", "not left", "1 < 2", "left")):
        table = ("B/. AB/.", "B/. A/.", None, "B/. AB/.")[i]
        yield _case(lang, "edit-" + str(i), 1, [_try([_if("left", "A")], final=[_if(test, "B")])], "AB", table)


def _data():
    rows = [row for lang in _LANGS for row in _sheets(lang)]
    history = {lang: list(_history(lang)) for lang in _LANGS}
    if len({r["key"] for r in rows}) != len(rows) or len({r["source"] for r in rows}) != len(rows):
        raise ValueError("duplicate exercise")
    return rows, history


def inventory():
    rows, history = _data()
    if _digest([rows, history]) != FROZEN:
        raise ValueError("changed example, anchor or answer")
    return dict(sha256=FROZEN, rows=rows, history=history)


def classify(row, answer):
    if (answer.get("kind") != "completion-order" or answer.get("scope") != "current-function"
            or any(answer.get(k) != row["anchors"][0][k] for k in ("line", "byteOffset"))):
        return "misaligned"
    expected = row["expected"]
    if answer.get("complete") is False:
        if (not answer.get("reasons") or answer.get("status") != "unknown" or answer.get("exits") != {}
                or any(answer.get(k) != [] for k in ("anchors", "executions", "witnesses"))
                or any(answer.get(k) is not None for k in ("inputCount", "entered", "skipped"))):
            return "invalid-unknown"
        return "protected" if expected is None else "missed"
    if expected is None:
        return "overclaim"
    assumptions = answer.get("assumptions", [])
    if (answer.get("complete") is not True or answer.get("reasons") != [] or not assumptions
            or row["lang"] == "python" and "standard Python builtins" not in assumptions):
        return "invalid"
    for key, value in dict(expected, anchors=row["anchors"]).items():
        if key != "witnesses" and (key not in answer or _digest(answer[key]) != _digest(value)):
            return "wrong-" + key
    listed = answer.get("witnesses")
    if type(listed) is not list or len(listed) != len(expected["witnesses"]):
        return "wrong-witnesses"
    for item, gold in zip(listed, expected["witnesses"], strict=True):
        sites = [e["site"] for e in item["steps"] if e["kind"] in {"write", "call", "return", "throw", "rethrow"}]
        if _digest(dict(inputs=item["inputs"], steps=sites)) != _digest(gold):
            return "wrong-witnesses"
    return "exact"


def _baseline(view, row):
    file = row["file"]
    sites = row["anchors"]
    size = len(sites)
    events = [{**site["byteOffset"], "next": [s + int(s == j) for s in range(size + 1)]}
              for j, site in enumerate(sites)]
    request = dict(events=events, initial=0, allowed=[size], phase="exit")
    result = view.assess(file, **row["function"], fact="event_protocol", contract=request)
    protocol = result["facts"]["event_protocol"]
    statuses = []
    for site in row["throws"]:
        result = view.at(file, **site["byteOffset"], facts="exception_routes")
        trace = result["facts"]["exception_routes"]
        if trace.get("complete"):
            steps = [e["site"] for e in trace["steps"]]
            ranks = [steps.index(s) if s in steps else None for s in sites]
            statuses.append("unreachable" if ranks[0] is None else "all" if None not in ranks and
                            ranks == sorted(ranks) else "none")
    projection = "unknown"
    if protocol.get("complete"):
        # A completed normal-exit graph with independent branch choices is
        # a different question. Keep its projection separate from the oracle.
        states = set(protocol["states"]) - {0}
        projection = ("unreachable" if not states else "none" if size not in states
                      else "all" if len(states) == 1 else "mixed")
    return dict(normalGraph=projection, graphReasons=protocol.get("reasons"),
                route=statuses[0] if statuses and len(set(statuses)) == 1 else "unknown",
                throwPositions=len(row["throws"]), traces=len(statuses))


def _query(view, row, baseline):
    if baseline:
        return _baseline(view, row)
    from jstring.inspection import FACTS
    file = row["file"]
    spans = [s["byteOffset"] for s in row["anchors"]]
    if FACT in FACTS:
        return view.assess(file, **spans[0], fact=FACT, contract=dict(following=spans[1:]))["facts"][FACT]
    from jstring.completion_order import CompletionContract, describe
    from jstring.structure import enclosing
    node, *others = [view.evaluator.exact_node(file, **s) for s in spans]
    contract = CompletionContract(file, node, tuple(others))
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), row["lang"]), contract=contract)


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
            record["grade"] = ("unstable" if again != record["answer"] else "observed" if baseline
                               else classify(row, answer))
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
    for lang in _LANGS:
        results = [r for r in rows if r["lang"] == lang]
        counts[lang] = dict(grades=Counter(r["grade"] for r in results))
        for key in (("normalGraph", "route") if baseline else ("status",)):
            counts[lang][key] = Counter(r.get("answer", {}).get(key, "missing") for r in results)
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
