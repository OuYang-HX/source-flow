"""Independent hand rows for bounded Java guard effects. Never run fixture text."""

from __future__ import annotations
from itertools import product
import hashlib
import json
import re
from pathlib import Path

FILE = "Board.java"
BT = "boolean"
IT = "int"
YES, NO = True, False


def _marked(source):
    """Erase editorial delimiters and retain exact UTF-8 spans independently of the parser."""
    data = bytearray()
    spans = {}
    stack = []
    for piece in re.split(r"(@[A-Za-z]|#)", source):
        if piece.startswith("@"):
            stack.append((piece[1], len(data)))
        elif piece == "#":
            code, start = stack.pop()
            assert code not in spans and start < len(data)
            spans[code] = dict(
                byteOffset=dict(start=start, end=len(data)), line=data[:start].count(b"\n") + 1
            )
        else:
            data.extend(piece.encode())
    assert not stack
    return data.decode(), spans


def _token(value):
    if value in ("F", "T"):
        return value == "T"
    if value == "!":
        return None
    return int(value)


def _row(args, value, trace, roles, spans):
    events = []
    tokens = re.findall(r"([a-z])(-?[0-9]+|F|T|!)", trace)
    assert "".join(a + b for a, b in tokens) == trace
    for code, token in tokens:
        role = roles[code]
        observed = _token(token)
        assert role in ("write", "init", "branch", "choice", "logic", "error")
        assert (role == "error") == (observed is None)
        assert role not in ("branch", "choice", "logic") or type(observed) is bool
        events.append(dict(kind=role, value=observed, **spans[code]))
    status = {"~": "unreached", "!": "abrupt"}.get(value, "normal")
    return dict(
        inputs=list(args),
        status=status,
        value=value if status == "normal" else None,
        termination="zero-divisor" if trace.endswith("!") else "returned",
        events=events,
    )


def cases():
    items = []

    def add(
        name,
        body,
        rows=(),
        *,
        ret=IT,
        params="a",
        target=None,
        kinds="",
        options=None,
        category=None,
        prefix="",
        tail="",
        required_reason="",
    ):
        formals = ", ".join("boolean " + c for c in params) if type(params) is str else params[0]
        method = "static " + ret + " score(" + formals + ") {\n  " + body + "\n}"
        wrap = method if "@Q" in body else "@Q" + method + "#"
        text, spans = _marked("// 紙と色\nclass Board {\n" + prefix + wrap + "\n" + tail + "}\n")
        loc = spans.pop("Q")
        roles = {}
        for token in kinds.split():
            role, codes = token.split("=")
            for c in codes:
                assert c in spans and c not in roles
                roles[c] = role
        if rows:
            assert set(roles) == set(spans)
            assert len(rows) == 2 ** len(params)
            expected = [
                _row(args, value, events, roles, spans)
                for args, (value, events) in zip(product((False, True), repeat=len(params)), rows)
            ]
            normal = [x["value"] for x in expected if x["status"] == "normal"]
            goal = target or ret
            assert all(type(x) is (int if goal == IT else bool) for x in normal)
            category = "exact" if normal else "empty"
        else:
            assert category in ("guard", "pure", "budget")
            expected, goal = [], None
        items.append(
            dict(
                id=name,
                file=FILE,
                source=text,
                selection=loc,
                options=options or {},
                category=category,
                requiredReason=required_reason,
                storageType=goal,
                rows=expected,
            )
        )

    # Each string records active writes and branch/evaluation outcomes in source order.
    # Row order is lexical on the original boolean inputs, false first.
    add(
        "assign_parameter",
        "if @g(@wa = !a#)# return 8; return 3;",
        [(8, "wTgT"), (3, "wFgF")],
        kinds="write=w branch=g",
    )
    add(
        "and_negation",
        "int @ix = 6#; if @g(!(a @l&&# @w--x# == 4))# @yx += 2#; return x;",
        [(8, "i6lFgTy8"), (7, "i6lTw5gTy7")],
        kinds="init=i logic=l write=wy branch=g",
    )
    add(
        "or_true_writes",
        "int @ix = 2#; if @g(a @l||# (@wx = 9#) > 4)# return x; return 0;",
        [(9, "i2lFw9gT"), (2, "i2lTgT")],
        kinds="init=i logic=l write=w branch=g",
    )
    add(
        "condition_value",
        "boolean @id = a#; if @g(@Q(@wd = !d#) @l&&# b#)# return 4; return 5;",
        [(NO, "iFwTlTgF"), (YES, "iFwTlTgT"), (NO, "iTwFlFgF"), (NO, "iTwFlFgF")],
        params="ab",
        target=BT,
        kinds="init=i write=w logic=l branch=g",
    )
    add(
        "rhs_reached",
        "int @in = 4#; if @g(a @l&&# @Q@wn++## != 4)# return 0; return n;",
        [("~", "i4lFgF"), (4, "i4lTw5gF")],
        kinds="init=i logic=l write=w branch=g",
    )
    add(
        "rhs_skipped",
        "int @in = 3#; if @g(!a @l||# a @m||# @Q@w--n## > 0)# return n; return 0;",
        [("~", "i3lTgT"), ("~", "i3lFmTgT")],
        kinds="init=i logic=lm write=w branch=g",
    )
    add(
        "both_directions",
        "int @ix = 4#; if @g(a @l&&# (@wx -= 3#) > 2 @m||# b @n&&# @y++x# < 4)# @zx = 7#; return x;",
        [(4, "i4lFmFnFgF"), (5, "i4lFmFnTy5gF"), (1, "i4lTw1mFnFgF"), (7, "i4lTw1mFnTy2gTz7")],
        params="ab",
        kinds="init=i logic=lmn write=wyz branch=g",
    )
    add(
        "two_boolean_stores",
        "if @g((@wa = b#) == (@yb = !a#))# return false; return b;",
        [(YES, "wFyTgF"), (NO, "wTyFgF"), (YES, "wFyTgF"), (NO, "wTyFgF")],
        params="ab",
        ret=BT,
        kinds="write=wy branch=g",
    )
    add(
        "later_guard",
        "int @ix = 8#; if @g((@wa = !a#) @l||# (@yb = !b#))# @cx--#; if @h(a @m&&# b)# @zx += 5#; return x;",
        [(7, "i8wTlTgTc7mThF"), (12, "i8wTlTgTc7mThTz12"), (7, "i8wFlFyTgTc7mFhF"), (8, "i8wFlFyFgFmFhF")],
        params="ab",
        kinds="init=i logic=lm write=wycz branch=gh",
    )
    add(
        "nested_else",
        "int @ix = 5#; if @g(a @l||# @w--x# > 6)# { if @h(b @m&&# @cx--# == 5)# return x; } else @zx *= 3#; return x;",
        [(12, "i5lFw4gFz12"), (12, "i5lFw4gFz12"), (5, "i5lTgTmFhF"), (4, "i5lTgTmTc4hT")],
        params="ab",
        kinds="init=i logic=lm write=wcz branch=gh",
    )
    add(
        "prefix_postfix_order",
        "int @ix = -2#; if @g(@wx++# < @y++x#)# return x; return 1;",
        [(0, "i-2w-1y0gT")],
        params="",
        kinds="init=i write=wy branch=g",
    )
    add(
        "compound_saved_left",
        "int @ix = 4#; if @g((@wx += (@yx = 7#)#) == 11)# return x; return 0;",
        [(11, "i4y7w11gT")],
        params="",
        kinds="init=i write=wy branch=g",
    )
    add(
        "opposite_arms",
        "int @ix = 5#; if @g((a @t?# @wx++# : @y--x#) >= 5)# @zx *= 2#; return x;",
        [(4, "i5tFy4gF"), (12, "i5tTw6gTz12")],
        kinds="init=i choice=t write=wyz branch=g",
    )
    add(
        "wrap32",
        "int @ix = 2147483647#; if @g(a @l&&# @w++x# < 0)# return x; return x - 1;",
        [(2147483646, "i2147483647lFgF"), (-2147483648, "i2147483647lTw-2147483648gT")],
        kinds="init=i logic=l write=w branch=g",
    )
    add(
        "negative_remainder",
        "int @ix = -8#; if @g((@wx %= 3#) != -2)# return 0; return x / 2;",
        [(-1, "i-8w-2gF")],
        params="",
        kinds="init=i write=w branch=g",
    )
    add(
        "early_exit",
        "if @g(@wa = !a#)# return 0; return @Q13#;",
        [("~", "wTgT"), (13, "wFgF")],
        kinds="write=w branch=g",
    )
    add(
        "different_inputs_same_value",
        "boolean @id = false#; if @g(a @l&&# (@wd = true#))# return d; return !d;",
        [(YES, "iFlFgF"), (YES, "iFlTwTgT")],
        ret=BT,
        kinds="init=i logic=l write=w branch=g",
    )
    add(
        "branch_local",
        "if @g(@wa = !a#)# { int @ix = 3#; return @Q@yx++##; } return 2;",
        [(3, "wTgTi3y4"), ("~", "wFgF")],
        kinds="write=wy branch=g init=i",
    )
    add(
        "mutate_in_return",
        "int @ix = 3#; if @g(a @l||# @w--x# == 0)# return @yx--# + x; return x;",
        [(2, "i3lFw2gF"), (5, "i3lTgTy2")],
        kinds="init=i logic=l write=wy branch=g",
    )

    add(
        "post_join_read",
        "int @ix = 2#; if @g(a @l||# (@wx += 3#) == 2)# @yx = 9#; return @Qx# + 1;",
        [(5, "i2lFw5gF"), (9, "i2lTgTy9")],
        kinds="init=i logic=l write=wy branch=g",
    )
    add(
        "skipped_divisor",
        "int @ix = 0#; if @g((@wa = true#) @l||# @e3 / x# < 4)# return 9; return 1;",
        [(9, "i0wTlTgT"), (9, "i0wTlTgT")],
        kinds="init=i logic=l write=w error=e branch=g",
    )
    add(
        "guard_assignment_result",
        "int @ix = 3#; if @g((@Q@wx = a @t?# 6 : 4##) < 5)# @yx -= 3#; return x;",
        [(4, "i3tFw4gTy1"), (6, "i3tTw6gF")],
        kinds="init=i choice=t write=wy branch=g",
    )
    add(
        "branch_guard_entry",
        "if @g(@Q(@wa = !a#) @l||# b#)# return 4; return 0;",
        [(YES, "wTlTgT"), (YES, "wTlTgT"), (NO, "wFlFgF"), (YES, "wFlFgT")],
        params="ab",
        target=BT,
        kinds="write=w logic=l branch=g",
    )
    bad = "int @ix = 1#; if @g(a @l||# @e7 / (@w--x#)# > 1)# return 6; return 1;"
    add(
        "short_circuit_division",
        bad,
        [("!", "i1lFw0e!"), (6, "i1lTgT")],
        kinds="init=i logic=l write=w error=e branch=g",
    )
    add(
        "division_site",
        bad.replace("@e7 / (@w--x#)#", "@Q@e7 / (@w--x#)##"),
        [("!", "i1lFw0e!"), ("~", "i1lTgT")],
        kinds="init=i logic=l write=w error=e branch=g",
    )
    add(
        "exception_before",
        bad.replace("return 6", "return @Q6#"),
        [("~", "i1lFw0e!"), (6, "i1lTgT")],
        kinds="init=i logic=l write=w error=e branch=g",
    )
    add(
        "exception_after",
        bad.replace("@w--x#", "@Q@w--x##"),
        [(0, "i1lFw0e!"), ("~", "i1lTgT")],
        kinds="init=i logic=l write=w error=e branch=g",
    )
    add(
        "all_abrupt",
        "int @ix = 0#; if @g((@ex /= x#) != 0)# return 1; return 0;",
        [("!", "i0e!")],
        params="",
        kinds="init=i error=e branch=g",
    )
    add(
        "abrupt_right_assignment",
        "int @ix = 0#; if @g((@wx = @e8 / (a @t?# 2 : x)##) > 1)# return x; return -1;",
        [("!", "i0tFe!"), (4, "i0tTw4gT")],
        kinds="init=i write=w choice=t error=e branch=g",
    )
    add(
        "abrupt_inner_guard",
        "int @ix = 0#; if @g(@Q!a @l&&# @e8 % (@wx = 0#)# == 0#)# return x; return 0;",
        [("!", "i0lTw0e!"), (NO, "i0lFgF")],
        target=BT,
        kinds="init=i logic=l error=e write=w branch=g",
    )
    add(
        "failure_before_second_operand",
        "int @ix = 0#; if @g(@e4 / x# > @Q@w++x##)# return 1; return 2;",
        [("~", "i0e!")],
        params="",
        kinds="init=i write=w error=e branch=g",
    )
    full = []
    # Hand minimization of (!a && b) || (c && d), with a first overwritten by !a.
    for a, b, c, d in product((False, True), repeat=4):
        if not a and b:
            full.append((4, "wTlTmTgT"))
        else:
            head = "wFlFmF" if a else "wTlTmF"
            tail = "nFgF" if not c else ("nTgT" if d else "nTgF")
            full.append((4 if c and d else 0, head + tail))
    add(
        "four_boolean_boundary",
        "if @g((@wa = !a#) @l&&# b @m||# c @n&&# d)# return 4; return 0;",
        full,
        params="abcd",
        kinds="write=w logic=lmn branch=g",
    )

    ok = "if (a = !a) return 7; return 0;"
    for label, body in (
        ("no_mutation", "if (a) return 2; return 3;"),
        ("pure_compare", "int x = 1; if (!a || x == 1) return x; return 0;"),
        ("no_branch", "return a ? 1 : 0;"),
        ("store_elsewhere", "int x = 0; if (a) x++; return x;"),
        ("no_guard", "boolean d = !a; return d ? 2 : 5;"),
    ):
        add(label, body, category="pure")
    for label, body, opts in (
        ("too_many", ok, dict(params="abcde")),
        ("open_int", "if ((p += 2) > 3) return p; return 0;", dict(params=("int p",))),
        ("unclosed", "if (ready = a) return 1; return 0;", {}),
        ("external_field", "if (ready = a) return 1; return 0;", dict(prefix="static boolean ready;\n")),
        ("nonboolean_guard", "int x = 1; if (x = 1) return x; return 0;", {}),
        ("bad_equality", "int x = 0; if ((a = true) == x) return 1; return 0;", {}),
        ("bad_return", "if (a = true) return 7; return false;", {}),
        ("ill_typed_rhs", "if (true || (a = 3)) return 1; return 0;", {}),
        ("blank_local", "boolean d; if (a && (d = false)) return 2; return 5;", {}),
        ("duplicate_local", "boolean a = true; " + ok, {}),
        ("use_before_decl", "if (d = a) return 7; boolean d = false; return 0;", {}),
        ("same_spelling", "int x = 2; if (a = true) { int x = 3; return x; } return x;", {}),
        ("final_write", "final boolean d = false; if (d = a) return 1; return 0;", {}),
        ("uninitialized", "boolean d = d; if (a = d) return 1; return 0;", {}),
        ("final_parameter", ok, dict(params=("final boolean a",))),
        ("array", "int[] x = {2}; if (a && ++x[0] > 0) return 1; return 0;", {}),
        (
            "call",
            "if (a = label()) return 1; return 0;",
            dict(tail="static boolean label() { return false; }\n"),
        ),
        (
            "skipped_call",
            "if (true || (a = label())) return 1; return 0;",
            dict(tail="static boolean label() { return false; }\n"),
        ),
        ("non_short_circuit", "if (a | (a = false)) return 1; return 0;", {}),
        ("unsupported_long", "long x = 2; if (++x > 0) return 1; return 0;", {}),
        ("loop", "while (a) a = false; " + ok, {}),
        ("handler", "try { " + ok + " } finally { a = false; }", {}),
        ("missing_return", "if (a = !a) return 1;", {}),
        ("broken", "if (a = ) return 1; return 0;", {}),
        ("target_lvalue", "if (@Qa# = !a) return 7; return 0;", {}),
        ("not_expression", "if (a = !a) @Qreturn 7;# return 0;", {}),
    ):
        add(label, body, category="guard", **opts)
    for name, opts, part in (
        ("work_one", dict(max_work=1), "work"),
        ("work_invalid", dict(max_work=True), "limit"),
        ("input_one", dict(max_inputs=1), "input"),
        ("input_invalid", dict(max_inputs=17), "limit"),
        ("evidence_one", dict(max_evidence=1), "evidence"),
        ("evidence_invalid", dict(max_evidence=97), "limit"),
    ):
        add(name, ok, category="budget", options=opts, required_reason=part)
    add(
        "deep_tree",
        "if (a = " + "!" * 80 + "a) return 2; return 0;",
        category="budget",
        required_reason="depth",
    )
    add("large_method", "int x = 0; " + "x += 2; " * 240 + ok, category="budget", required_reason="limit")
    add("large_source", ok, category="budget", required_reason="limit", tail="/*" + "." * 32768 + "*/\n")
    assert len({q["id"] for q in items}) == len(items)
    return items


def canonical(v):
    return (json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def _project(report):
    fields = ("inputs", "status", "value", "termination")
    return [
        {
            **{k: row[k] for k in fields},
            "events": [{k: r[k] for k in ("kind", "value", "line", "byteOffset")} for r in row["events"]],
        }
        for row in report["rows"]
    ]


def score(q, r):
    """Compare all reached values and all ordered locations strictly, including bool vs int."""
    category = q["category"]
    normal = [x["value"] for x in q["rows"] if x["status"] == "normal"]
    want = sorted(set(normal))
    errors = []

    def check(ok, field):
        if not ok:
            errors.append(field)

    try:
        check(r["kind"] == "guard-effects", "kind")
        check(all(r[k] == v for k, v in q["selection"].items()), "position")
        check(type(r["complete"]) is bool and r["complete"] is bool(normal), "completion")
        check(r["basis"] == ("finite" if normal else "unknown"), "basis")
        check(isinstance(r["reasons"], list) and bool(r["reasons"]) != bool(normal), "reasons")
        check(canonical(r["values"]) == canonical(want), "support")
        bounds = {"lower": min(want), "upper": max(want)} if want and q["storageType"] == IT else None
        check(canonical(r["interval"]) == canonical(bounds), "interval")
        check(type(r["work"]) is int and 0 <= r["work"] <= 32768, "work")
        if q["rows"]:
            check(r["storageType"] == q["storageType"] and r["assumptions"], "type-or-assumptions")
            check(canonical(_project(r)) == canonical(q["rows"]), "row-or-evidence")
            check(r["normal"] == len(normal) and r["inputs"] == len(q["rows"]), "counts")
            check(
                all(r[s] == sum(x["status"] == s for x in q["rows"]) for s in ("unreached", "abrupt")),
                "partition",
            )
        else:
            check(r["rows"] == [] and r["inputs"] == 0 and r["storageType"] is None, "partial-leak")
            check(q["requiredReason"] in " ".join(r["reasons"]).lower(), "guard-cause")
    except (KeyError, TypeError, ValueError, AttributeError):
        errors.append("shape")
    return errors


def old_score(q, r):
    values = {v["value"] for v in q["rows"] if v["status"] == "normal"}
    if q["category"] != "exact" or q["storageType"] != IT:
        return "unrated"
    if r.get("complete") is not True:
        return "unknown"
    lo, hi = (r.get("interval") or {}).get("lower"), (r.get("interval") or {}).get("upper")
    if (lo is not None and lo > min(values)) or (hi is not None and hi < max(values)):
        return "excluded-witness"
    if r.get("basis") == "finite":
        seen = set(r.get("values", []))
        if not values <= seen:
            return "excluded-witness"
        return "same-support" if seen == values else "superset"
    return "enclosure"


def old(view, q):
    p = q["selection"]["byteOffset"]
    return view.at(q["file"], p["start"], p["end"], facts="inferred_constraints")["facts"][
        "inferred_constraints"
    ]


def typed(view, q):
    from jstring.structure import enclosing
    from jstring.guard_effects import describe

    f = q["file"]
    n = view.evaluator.exact_node(f, **q["selection"]["byteOffset"])
    if n is None:
        return dict(error="no exact node")
    u = view._unit(enclosing(n), view.evaluator.language_of(f))
    return describe(view._ensure_flow(), f, n, u, **q["options"])


def capture(ledger, path, variant, reverse=False):
    from collections import Counter, defaultdict
    from time import process_time_ns
    from jstring import Inspector

    records = {}
    totals = defaultdict(Counter)
    views = {}
    for q in (reversed(ledger) if reverse else ledger):
        k = q["id"]
        f, text = q["file"], q["source"]
        if text not in views:
            views[text] = Inspector({f: text})
        view = views[text]
        rec = {}
        try:
            start = process_time_ns()
            rec["prior"] = old(view, q)
            rec["oldNs"] = process_time_ns() - start
            rec["oldScore"] = old_score(q, rec["prior"])
        except Exception as err:
            rec.update(oldError=type(err).__name__, oldScore="error")
        totals["prior"][rec["oldScore"]] += 1
        if variant:
            try:
                start = process_time_ns()
                rec["new"] = typed(view, q)
                rec["newNs"] = process_time_ns() - start
                rec["errors"] = score(q, rec["new"])
            except Exception as err:
                rec.update(newError=type(err).__name__, errors=["exception"])
            totals[q["category"]]["fail" if rec["errors"] else "pass"] += 1
        records[k] = rec
    summary = {k: dict(v) for k, v in totals.items()}
    with path.open("xb") as stream:
        stream.write(canonical(dict(records=records, summary=summary)))
    print(json.dumps(summary, sort_keys=True))
    return records


def main():
    import argparse
    from collections import Counter

    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    p.add_argument("path", type=Path)
    p.add_argument("--reverse", action="store_true")
    opts = p.parse_args()
    data = cases()
    if opts.mode == "freeze":
        with opts.path.open("xb") as stream:
            stream.write(canonical(data))
        print(
            hashlib.sha256(canonical(data)).hexdigest(),
            len(data),
            len(set(q["source"] for q in data)),
            Counter(q["category"] for q in data),
            Counter(row["status"] for q in data for row in q["rows"]),
        )
        return
    frozen = Path("protocols/ledger.json").read_bytes()
    if frozen != canonical(data):
        raise ValueError("frozen ledger changed")
    capture(json.loads(frozen), opts.path, opts.mode == "candidate", opts.reverse)


if __name__ == "__main__":
    main()
