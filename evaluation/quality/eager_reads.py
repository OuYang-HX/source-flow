"""Generated read contexts and predeclared labels. See eager_reads.md."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from time import perf_counter_ns

from jstring import Inspector

_FIXTURE_SHA256 = "c0bd7ab8b7c244f887a5e76a7a77bc4b0cb8b04d6157396aeef2286fb4bdca0d"

# One @pad marker denotes a byte range. No parsed tree is used to label it.
_ROLES = (
    ("argument", "Cell", "panel.draw(@pad)"),
    ("later-argument", "Cell", "panel.draw(measure(), @pad)"),
    ("receiver", "Cell", "@pad.measure()"),
    ("field", "Cell", "@pad.width"),
    ("index-base", "Cell[]", "@pad[0]"),
    ("index", "int", "cells[@pad]"),
    ("literal", "Cell", "panel.draw([@pad])"),
    ("nested", "int", "panel.draw(cells[@pad])"),
)
_INITIAL = {"py": "python-unbound", "java": "java-unassigned", "js": "js-undefined"}
_EXTRAS = (
    ("py", "callee", "@pad(2)"),
    ("py", "keyword", "panel.draw(width=@pad)"),
    ("py", "key", "{@pad: 2}"),
    ("py", "value", "{'width': @pad}"),
    ("py", "slice", "cells[1:@pad]"),
    ("py", "tuple", "(@pad, 2)"),
    ("js", "callee", "@pad(2)"),
    ("js", "value", "{width: @pad}"),
    ("js", "shorthand", "{@pad}"),
    ("js", "computed-key", "{[@pad]: 2}"),
    ("java", "constructor", "new Cell(@pad)"),
    ("java", "dimension", "new Cell[@pad]"),
)
_LINKS = (
    ("py", "result", "def size(panel,row):\n    pad=panel.draw(row)\n    return @pad"),
    ("java", "result", "class V {int size(View panel,int row){int pad=panel.draw(row);return @pad;}}"),
    ("js", "result", "function size(panel,row){let pad=panel.draw(row);return @pad;}"),
    ("py", "store", "def size(panel,pad):\n    panel.width=@pad"),
    ("java", "store", "class V {void size(View panel,int pad){panel.width=@pad;}}"),
    ("js", "store", "function size(panel,pad){panel.width=@pad;}"),
)
_GUARDS = {
    "py": ("panel.draw(*@pad)", "panel.draw(**@pad)", "[*@pad]", "{**@pad}",
           "@pad if wide else 0", "wide and @pad", "(draw(@pad) for x in cells)", "lambda: @pad"),
    "java": ("wide && @pad > 0", "wide ? @pad : 0", "() -> draw(@pad)", "panel.@pad()", "panel.@pad"),
    "js": ("panel.draw(...@pad)", "[...@pad]", "{...@pad}", "wide && @pad", "wide ? @pad : 0",
           "() => @pad", "panel?.draw(@pad)", "panel?.layout.draw(@pad)", "panel?.layout()[@pad]",
           "panel.draw?.(@pad)"),
}
_OTHER = (
    ("py", "decorator", "@register(@pad)\ndef size(pad):\n    return pad"),
    ("py", "default", "def size(pad, row=@pad):\n    return row"),
    ("java", "exception", "class V {int size(int pad){try{draw(pad);}catch(Exception e){}return @pad;}}"),
    ("js", "default", "function size(pad,row=@pad){return row;}"),
    ("js", "logical-write", "function size(pad){let row;row &&= @pad;return row;}"),
    ("c", "unevaluated", "int size(int pad){return sizeof(@pad);}"),
    ("cpp", "unevaluated", "int size(int pad){return sizeof(@pad);}"),
)


def _body(ext, expression, declaration="int"):
    if ext == "py":
        return "def size(wide,panel,cells,pad):\n    return " + expression
    if ext == "java":
        return ("class V {Object size(boolean wide,View panel,Cell[] cells," + declaration +
                " pad){return " + expression + ";}}")
    return "function size(wide,panel,cells,pad){return " + expression + ";}"


def _origins(ext, kind, expr):
    absent = _INITIAL[ext]
    yield "written", _body(ext, expr, kind), ("assigned",)
    if ext == "py":
        # A later assignment in the function makes the earlier reference local.
        head = "def size(wide,panel,cells,base):\n    "
        early = head + "if wide: return " + expr + "\n    pad=base\n    return pad"
        branch = head + "if wide: pad=base\n    return " + expr
    else:
        if ext == "java":
            head = f"class V {{Object size(boolean wide,View panel,Cell[] cells,{kind} base){{{kind} pad;"
            end = ";}}"
        else:
            head, end = "function size(wide,panel,cells,base){let pad;", ";}"
        early = head + "return " + expr + end
        branch = head + "if(wide)pad=base;return " + expr + end
    yield "initial", early, (absent,)
    yield "branch", branch, ("assigned", absent)


def fixtures():
    for ext in _INITIAL:
        for role, kind, expr in _ROLES:
            if ext == "java" and role == "literal":
                expr = "panel.draw(new Cell[]{@pad})"
            for origin, source, label in _origins(ext, kind, expr):
                yield ext, role + "-" + origin, source, label
    for ext, role, expr in _EXTRAS:
        yield ext, role, _body(ext, expr), ("assigned",)
    for ext, role, source in _LINKS:
        yield ext, role, source, ("assigned",)
    for ext, expressions in _GUARDS.items():
        for i, expr in enumerate(expressions):
            yield ext, "guard-" + str(i), _body(ext, expr), ()
    for ext, role, source in _OTHER:
        yield ext, role, source, ()


def _outcome(first, again, states, start):
    if first != again:
        return "unstable"
    if first.get("status") == "unknown" and not first["complete"] and first["reasons"]:
        return "unresolved" if states else "guarded"
    if not states:
        return "overclaim"
    written = states == ("assigned",)
    ready = set(states) <= {"assigned", "js-undefined"}
    expected = ("mixed" if len(states) > 1 else "assigned" if written else
                "implicit" if ready else "unassigned")
    rows = first.get("uses", [])
    if (not first.get("complete") or first.get("status") != expected or len(rows) != 1
            or rows[0]["byteOffset"] != {"start": start, "end": start + 3}
            or set(first.get("states", [])) != set(states)
            or first.get("definitelyAssigned") is not written or first.get("definitelyInitialized") is not ready):
        return "wrong"
    return "exact"


def run():
    digest, counts, languages = sha256(), Counter(), defaultdict(Counter)
    failures = []
    cold = warm = 0
    total_bytes = max_bytes = rows = links = 0
    for ext, role, marked, states in fixtures():
        if marked.count("@pad") != 1 or not marked.isascii():
            raise ValueError("expected one marked ASCII read")
        digest.update((json.dumps([ext, role, marked, states]) + "\n").encode())
        file, source, start = "view." + ext, marked.replace("@pad", "pad"), marked.index("@pad")
        view = Inspector({file: source})
        before = perf_counter_ns()
        first = view.at(file, start, start + 3, facts="initialization")["facts"]["initialization"]
        middle = perf_counter_ns()
        again = view.at(file, start, start + 3, facts="initialization")["facts"]["initialization"]
        after = perf_counter_ns()
        cold += middle - before
        warm += after - middle
        # Serialization and scoring are outside both timed queries.
        size = len(json.dumps(first, sort_keys=True, separators=(",", ":")).encode())
        total_bytes += size
        max_bytes = max(max_bytes, size)
        rows += len(first["uses"])
        links += sum(len(row["definitions"]) for row in first["uses"])
        outcome = _outcome(first, again, states, start)
        counts[outcome] += 1
        languages[ext][outcome] += 1
        if outcome not in {"exact", "guarded", "unresolved"}:
            failures.append(dict(language=ext, role=role, outcome=outcome))
    return dict(schema=1, fixtureSha256=digest.hexdigest(), cases=counts.total(),
                evidence=dict(factBytes=total_bytes, maxFactBytes=max_bytes, uses=rows, definitionLinks=links),
                counts=counts, byLanguage=dict(languages), failures=failures, coldMs=cold / 1e6, warmMs=warm / 1e6)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", action="store_true", help="allow unknowns on eager reads from the earlier engine")
    args = cli.parse_args()
    report = run()
    print(json.dumps(report, sort_keys=True, indent=2))
    if (report["fixtureSha256"] != _FIXTURE_SHA256 or report["cases"] != 120
            or report["counts"]["guarded"] != 30 or report["failures"]
            or not args.baseline and report["counts"]["exact"] != 90):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
