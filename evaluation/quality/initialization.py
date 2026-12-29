"""Source-only initialization fixtures. See initialization.md for the contract."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from time import perf_counter_ns

from jstring import Inspector

# The @ marker selects one direct read. Hand labels precede any parsing.
_HEADS = {
    "js": ("function size(wide){let pad;", "js-undefined"),
    "go": ("package ui\nfunc size(wide bool) int {var pad int;", "go-zero"),
    "c": ("int size(int wide){int pad;", "c-indeterminate"),
    "cpp": ("int size(bool wide){int pad;", "cpp-uninitialized"),
    "java": ("class View {int size(boolean wide){int pad;", "java-unassigned"),
    "rs": ("fn size(wide:bool)->i32{let mut pad:i32;", "rust-unassigned"),
    "py": ("def size(wide):\n    ", "python-unbound"),
}
_PATHS = (
    ("before", "", "return @pad\n    pad=2", "absent"),
    ("write", "pad=2;", "pad=2", "written"),
    ("branch", "if(wide){pad=2;}", "if wide: pad=2", "either"),
    ("both", "if(wide){pad=2;}else{pad=3;}", "if wide: pad=2\n    else: pad=3", "written"),
    ("loop", "while(wide){pad=2;break;}", "while wide: pad=2; break", "either"),
    ("early", "if(wide){return 0;}pad=2;", "if wide: return 0\n    pad=2", "written"),
    ("overwrite", "if(wide){pad=2;}pad=4;", "if wide: pad=2\n    pad=4", "written"),
    ("prior", "pad=@pad+1;", "pad=@pad+1", "absent"),
)
_BOUNDARIES = (
    ("js", "hoisted", "function size(){return @pad;var pad=3;}", ("js-undefined",)),
    ("js", "temporal", "function size(){return @pad;let pad=3;}", ("js-tdz",)),
    ("js", "var-no-reset", "function size(){pad=3;var pad;return @pad;}", ("assigned",)),
    ("js", "and-write", "function size(){let pad;pad&&=2;return @pad;}", ("js-undefined",)),
    ("js", "or-write", "function size(){let pad;pad||=2;return @pad;}", ("assigned",)),
    ("js", "nullish-write", "function size(){let pad;pad??=2;return @pad;}", ("assigned",)),
    ("js", "update-read", "function size(){let pad;@pad??=2;return pad;}", ("js-undefined",)),
    ("py", "iterator", "def size(items):\n    for pad in items: pass\n    return @pad", ("assigned", "python-unbound")),
    ("go", "result", "package ui\nfunc size() (pad int) {return @pad}", ("go-zero",)),
    # Unknown is required on these boundaries. They have no binary label.
    ("js", "conditional-read", "function size(wide){let pad;return wide && @pad;}", ()),
    ("py", "capture", "def size():\n    pad=2\n    label=lambda:pad\n    return @pad", ()),
    ("java", "exception", "class V{int size(){int pad;try {pad=2;} catch(Exception e){}return @pad;}}", ()),
    ("c", "address", "int size(){int pad;int *row=&pad;return @pad;}", ()),
    ("cpp", "object", "int size(){Cell pad;return @pad.width;}", ()),
    ("cpp", "unevaluated", "int size(){int pad;return sizeof(@pad);}", ()),
    ("rs", "move", "fn size(pad:Cell)->Cell{let row=pad;@pad}", ()),
)


def fixtures():
    for ext, (head, absent) in _HEADS.items():
        labels = {"absent": (absent,), "written": ("assigned",), "either": ("assigned", absent)}
        for name, body, py, label in _PATHS:
            if ext == "py":
                code = head + py + ("" if name == "before" else "\n    return " + ("pad" if "@" in py else "@pad"))
            else:
                if ext == "go":
                    body = body.replace("while(wide)", "for wide ").replace("}pad", "};pad")
                    if body.endswith("}"):
                        body += ";"
                tail = "return " + ("pad" if "@" in body else "@pad") + ";}"
                code = head + body + tail + ("}" if ext == "java" else "")
            yield ext, name, code, labels[label]
    yield from _BOUNDARIES


def expected(states):
    if not states:
        return "unknown", None, None
    written = states == ("assigned",)
    ready = set(states) <= {"assigned", "js-undefined", "go-zero"}
    if len(states) > 1:
        return "mixed", written, ready
    return ("assigned" if written else "implicit" if ready else "unassigned"), written, ready


def query(file, source, start, fact):
    view = Inspector({file: source})
    before = perf_counter_ns()
    first = view.at(file, start, start + 3, facts=fact)["facts"][fact]
    middle = perf_counter_ns()
    repeat = view.at(file, start, start + 3, facts=fact)["facts"][fact]
    after = perf_counter_ns()
    return first, first == repeat, middle - before, after - middle


def run(*, baseline=False):
    digest = sha256()
    labels, flags, observed = Counter(), Counter(), Counter()
    differences = []
    cold = warm = 0
    for ext, name, marked, states in fixtures():
        digest.update((json.dumps([ext, name, marked, states]) + "\n").encode())
        if marked.count("@") != 1 or "@pad" not in marked:
            raise ValueError("expected one marked padding read")
        file, source, start = "view." + ext, marked.replace("@", ""), marked.index("@")
        status, written, ready = expected(states)
        labels[status] += 1
        old, stable, t1, t2 = query(file, source, start, "reaching")
        selected = old.get("selectedUses", [])
        issues = []
        if not stable:
            issues.append("reaching repeat")
        if not states:
            flags["outsideBinaryScope"] += 1
        elif not old["complete"] or len(selected) != 1:
            flags["unknown"] += 1
            issues.append("missing baseline read")
        else:
            flag = old["uses"][selected[0]]["mayBeUnassigned"]
            key = "flagged" if flag else "clear"
            flags[key + ("Initialized" if ready else "NotInitialized")] += 1
        if not baseline:
            row, stable, t1, t2 = query(file, source, start, "initialization")
            actual = row.get("status", "unknown")
            observed[actual] += 1
            if not stable:
                issues.append("initialization repeat")
            if (row["complete"] != bool(states) or set(row.get("states", [])) != set(states)
                    or (actual, row.get("definitelyAssigned"), row.get("definitelyInitialized"))
                    != (status, written, ready)):
                issues.append("initialization label")
            if states and row.get("selectedUses") != selected:
                issues.append("read identity")
            if not states and not row["reasons"]:
                issues.append("unexplained unknown")
        cold += t1
        warm += t2
        if issues:
            differences.append(dict(language=ext, case=name, reasons=issues))
    return dict(schema=1, fixtureSha256=digest.hexdigest(), cases=labels.total(), oracle=labels,
                reaching=flags, timedFact="reaching" if baseline else "initialization",
                observed=observed, differences=differences, coldMs=cold / 1e6, warmMs=warm / 1e6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help="only run the original reaching query")
    report = run(baseline=parser.parse_args().baseline)
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["cases"] != 72 or report["differences"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
