"""Independent paper-tile expectations and replay. Never execute Java source."""

from __future__ import annotations
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from time import process_time_ns

FILE = "Page.java"


def canon(x):
    return (json.dumps(x, separators=(",", ":"), ensure_ascii=False, sort_keys=True) + "\n").encode()


def mark(source):
    data = bytearray()
    anchors = {}
    stack = []
    for token in re.split(r"(@[A-Z]|#)", source):
        if token.startswith("@"):
            stack.append((token[1], len(data)))
        elif token == "#":
            label, start = stack.pop()
            assert label not in anchors
            anchors[label] = [start, len(data)]
        else:
            data.extend(token.encode())
    assert not stack
    return data.decode(), anchors


def cases():
    tasks = []
    base = "Tile x = @Anew Tile()#; Tile y = @Bnew Tile()#; "
    top = base + "Tile z = x; "
    alphabet = "abcdefghijklmnop"

    def add(
        key,
        body,
        flags="",
        active="",
        expected=(),
        *,
        end="z",
        members="",
        tile="",
        ref="",
        group="core",
        contexts=None,
        field=False,
        calls=False,
        merge=False,
        options=None,
    ):
        if "@S" not in body:
            body += " @Sreturn " + end + ";#"
        params = ", ".join(["boolean " + name for name in flags] + ([ref] if ref else []))
        source = (
            "class Tile { Tile edge; boolean visible; "
            + tile
            + " }\n// 紙の図\nclass Page {\nstatic Tile sketch("
            + params
            + ") {\n  "
            + body
            + "\n}\n"
            + members
            + "\n}\n"
        )
        source, sites = mark(source)
        data = source.encode()
        select = sites.pop("S")
        start = data.index(b"sketch(")
        stop = data.index(b"\n}", start)
        params = [
            [m.start(1), m.end(1)] for m in re.compile(rb"\bboolean ([a-z])\b").finditer(data, start, stop)
        ]
        assert len(params) == len(flags)
        variables = [
            [m.start(1), m.end(1)] for m in re.compile(rb"\bTile (\w+)\b").finditer(data, start, select[1])
        ]
        calls_at = contexts or {}
        refs = {
            code: [sites[site], *[sites[c] for c in context]] for code, (site, context) in calls_at.items()
        }
        for code, pos in sites.items():
            if code not in refs:
                refs[code] = [pos]
        if expected:
            assert len(expected) == 1 << len(active)
            assert all(
                line is None or len(line) == len(variables) and set(line) <= set(refs) | {"?"}
                for line in expected
            )
            assert any(line is not None for line in expected)
        else:
            assert group in ("guard", "budget")
        assert all(x in flags for x in active)
        tasks.append(
            dict(
                key=key,
                file=FILE,
                text=source,
                selection=select,
                flags=params,
                active=[flags.index(x) for x in active],
                variables=variables,
                refs=refs,
                rows=expected,
                group=group,
                field=field,
                calls=calls,
                merge=merge,
                options=options or {},
            )
        )

    add("copy", top, expected=["ABA"])
    add("reset", base + "Tile hold = x; x = y; Tile z = hold;", expected=["BBAA"])
    add("choice", base + "Tile z = a ? x : y;", "a", "a", ["ABB", "ABA"])
    add("fresh_same_class", base + "Tile z = @Cnew Tile()#;", expected=["ABC"])
    add("swap", top + "if (a) { x = y; y = z; }", "a", "a", ["ABA", "BAA"])
    add("repeat", top + "if (a) z = y; if (a) z = x;", "a", "a", ["ABA", "ABA"])
    add(
        "short_circuit",
        top + "if (a && (!b || c)) z = y;",
        "abc",
        "abc",
        ["ABA", "ABB", "ABA", "ABA", "ABA", "ABB", "ABA", "ABB"],
    )
    add("complement", top + "if (a) z = y; if (!a) z = y;", "a", "a", ["ABB", "ABB"])
    add("after_true_only", base + "if (!a) return x; Tile z = y;", "ab", "a", [None, "ABB"])
    add("before_fork", base + "@STile z = a ? y : x;# if (b) z = y; return z;", "ab", "a", ["ABA", "ABB"])
    add("null_mixed", base + "Tile z = a ? y : null;", "a", "a", ["AB?", "ABB"])
    add(
        "open_reference", base + "Tile z = a ? y : initial;", "a", "a", ["?AB?", "?ABB"], ref="Tile initial"
    )
    add("direct_equality", top + "if (a) z = y; if (z == x) y = x;", "a", "a", ["AAA", "ABB"])

    add(
        "field_split",
        base + "if (a) x.edge = y; else x.edge = x; Tile z = x.edge;",
        "a",
        "a",
        ["ABA", "ABB"],
        group="heap",
        field=True,
    )
    add(
        "snapshot",
        base + "Tile hold = x; x.edge = y; Tile old = hold.edge; hold.edge = x; Tile z = x.edge;",
        expected=["ABABA"],
        group="heap",
        field=True,
    )
    add(
        "visible",
        top + "x.visible = a; if (!x.visible) z = y;",
        "a",
        "a",
        ["ABB", "ABA"],
        group="heap",
        field=True,
    )
    add(
        "field_and_copy",
        base
        + "Tile h = @Cnew Tile()#; h.edge = a ? x : y; Tile z = h.edge; y.edge = z; Tile out = y.edge;",
        "a",
        "a",
        ["ABCBB", "ABCAA"],
        end="out",
        group="heap",
        field=True,
    )
    add(
        "field_alias",
        base + "Tile h = a ? x : y; h.edge = x; Tile z = h.edge; if (b) h.edge = y; Tile out = h.edge;",
        "ab",
        "ab",
        ["ABBAA", "ABAAA", "ABBAB", "ABAAB"],
        end="out",
        group="heap",
        field=True,
    )
    add(
        "field_reconverges",
        base + "if (a) x.edge = y; else x.edge = y; Tile z = x.edge;",
        "a",
        "a",
        ["ABB", "ABB"],
        group="heap",
        field=True,
        merge=True,
    )
    add(
        "chained",
        base + "x.edge = y; y.edge = x; Tile z = x.edge.edge;",
        expected=["ABA"],
        group="heap",
        field=True,
    )
    add(
        "constructor",
        base + "Tile h = @Cnew Tile(y)#; Tile z = h.edge;",
        expected=["ABCB"],
        tile="Tile() {} Tile(Tile seed) { edge = seed; }",
        group="calls",
        field=True,
        calls=True,
    )
    add(
        "helper_store",
        base + "Tile h = link(x, y); Tile z = h.edge;",
        expected=["ABAB"],
        members="static Tile link(Tile left, Tile right) { left.edge = right; return left; }",
        group="calls",
        field=True,
        calls=True,
    )
    add(
        "call_context",
        "Tile x = @Acreate()#; Tile y = @Bcreate()#; Tile z = x;",
        expected=["ABA"],
        members="static Tile create() { return @Xnew Tile()#; }",
        contexts={"A": ("X", "A"), "B": ("X", "B")},
        group="calls",
        calls=True,
    )
    add(
        "call_boolean",
        base + "Tile z = choose(a, x, y);",
        "a",
        "a",
        ["ABB", "ABA"],
        group="calls",
        calls=True,
        members="static Tile choose(boolean first, Tile firstTile, Tile secondTile) { if (first) return firstTile; return secondTile; }",
    )

    add("all_irrelevant", top, "abcde", "", ["ABA"], group="projection")
    add("all_ignored", top, alphabet, "", ["ABA"], group="projection")
    add(
        "sparse",
        top + "if (b) z = y; if (h) z = x; if (n) z = y;",
        alphabet,
        "bhn",
        ["ABA", "ABB", "ABA", "ABA", "ABB", "ABB", "ABB", "ABB"],
        group="projection",
    )
    add("kill", top + "a = true; if (a && b) z = y;", "abcdef", "b", ["ABA", "ABB"], group="projection")
    add(
        "kill_both",
        top + "if (b) a = true; else a = false; if (a) z = y;",
        "abcdef",
        "b",
        ["ABA", "ABB"],
        group="projection",
    )
    add(
        "kill_one",
        top + "if (b) a = false; if (a) z = y;",
        "abcdef",
        "ab",
        ["ABA", "ABB", "ABA", "ABA"],
        group="projection",
    )
    add("read_then_kill", top + "a = !a; if (a) z = y;", "abcdef", "a", ["ABB", "ABA"], group="projection")
    add(
        "selected_prefix",
        top + "@Sz = a ? y : x;# if (b || c || d || e || f) z = x; return z;",
        "abcdef",
        "a",
        ["ABA", "ABB"],
        group="projection",
    )
    add(
        "helper_projection",
        base + "Tile z = choose(d, x, y);",
        alphabet,
        "d",
        ["ABB", "ABA"],
        group="projection",
        calls=True,
        members="static Tile choose(boolean first, Tile left, Tile right) { if (first) return left; return right; }",
    )

    sync = "".join("if (" + c + ") z = x; else z = x; " for c in "abcde")
    add("converge_five", top + sync, "abcde", "abcde", ["ABA"] * 32, group="sharing", merge=True)
    many = top + sync + "x.edge = y; " * 105 + "".join("Tile hold" + str(i) + " = x; " for i in range(19))
    add("repeated_stores", many, "abcde", "abcde", ["ABA" + "A" * 19] * 32, group="sharing", merge=True)
    add(
        "irrelevant_in_long_frame",
        top + "x.edge = y; " * 105 + "".join("Tile hold" + str(i) + " = x; " for i in range(19)),
        "abcde",
        "",
        ["ABA" + "A" * 19],
        group="sharing",
    )
    independent = base + "".join("Tile v" + c + " = " + c + " ? y : x; " for c in "abcde")
    independent_rows = [
        "AB" + "".join("B" if mask & (1 << k) else "A" for k in range(5)) for mask in range(32)
    ]
    add("five_distinct", independent, "abcde", "abcde", independent_rows, end="va", group="sharing")
    add(
        "six_with_five_needed",
        independent,
        "abcdef",
        "abcde",
        independent_rows,
        end="va",
        group="projection",
    )
    add(
        "same_heap_then_retest",
        base + "if (a) x.edge = y; else x.edge = y; Tile z = x.edge; if (a) z = x;",
        "abcdefgh",
        "a",
        ["ABB", "ABA"],
        group="sharing",
        merge=True,
        field=True,
    )
    add(
        "distinct_before_join",
        top + "if (a) x.edge = x; else x.edge = y; if (b) z = x.edge;",
        "abcdef",
        "ab",
        ["ABA", "ABA", "ABB", "ABA"],
        group="sharing",
        field=True,
    )

    for label, body, flags, opts in (
        ("all_exit", top + "if (a || !a) return x;", "a", {}),
        ("null_receiver", top + "Tile h = null; Tile lost = h.edge;", "", {}),
        ("open_receiver", top + "Tile lost = initial.edge;", "", dict(ref="Tile initial")),
        ("cast", top + "z = (Tile)y;", "", {}),
        ("unproved_call", top + "z = helper(x);", "", {}),
        ("loop", top + "while (a) { a = false; }", "a", {}),
        ("compound", top + "a &= b;", "ab", {}),
        ("multiway", top + "switch (a ? 0 : 1) { case 0: z = y; break; default: z = x; }", "a", {}),
        (
            "cycle",
            top + "z = mirror(x);",
            "",
            dict(members="static Tile mirror(Tile seed) { return mirror(seed); }"),
        ),
        ("static", top, "", dict(tile="static Tile shared;")),
    ):
        add(label, body, flags, group="guard", **opts)
    add("wrong_selection", base + "Tile z = @Sa ? x : y#; return z;", "a", group="guard")
    add("six_active", top + "if (a || b || c || d || e || f) z = y;", "abcdef", group="budget")
    add(
        "active_in_partial_kill",
        top + "if (a) f = false; if (b || c || d || e || f) z = y;",
        "abcdef",
        group="budget",
    )
    add("too_many_params", top, alphabet + "q", group="budget")
    add("too_many_pairs", top + "".join("Tile h" + str(i) + " = x; " for i in range(21)), group="budget")
    add("too_many_objects", top + "z = new Tile(); " * 32, group="budget")
    add(
        "too_many_calls",
        top + "z = mirror(x); " * 65,
        group="budget",
        members="static Tile mirror(Tile seed) { return seed; }",
    )
    chain = " ".join(
        "static Tile hop" + str(i) + "(Tile t) { return hop" + str(i + 1) + "(t); }" for i in range(5)
    )
    add(
        "call_depth",
        top + "z = hop0(x);",
        group="budget",
        members=chain + " static Tile hop5(Tile t) { return t; }",
    )
    add("one_step", top, group="budget", options=dict(max_work=1))
    add("too_high", top, group="budget", options=dict(max_work=16385))
    assert len({q["key"] for q in tasks}) == len(tasks)
    return tasks


def _span(p):
    return [p["byteOffset"]["start"], p["byteOffset"]["end"]]


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _active(mask, indices):
    return sum(((mask >> bit) & 1) << i for i, bit in enumerate(indices))


def _full(mask, indices):
    return sum(((mask >> i) & 1) << bit for i, bit in enumerate(indices))


def _expected_pairs(rows):
    for i, j in combinations(range(len(rows[0])), 2):
        if any(r[i] == "?" or r[j] == "?" for r in rows):
            relation = "unknown"
        else:
            same = {r[i] == r[j] for r in rows}
            relation = "may" if len(same) == 2 else "must" if True in same else "distinct"
        yield i, j, relation


def score(q, r, legacy=False):
    try:
        if not q["rows"]:
            if legacy:
                return "legacy-returned" if r.get("complete") else "legacy-declined"
            _check(
                r["complete"] is False
                and r["reasons"]
                and all(
                    r[k] == []
                    for k in (
                        "variables",
                        "pairs",
                        "groups",
                        "inputFlags",
                        "ignoredFlags",
                        "fields",
                        "calls",
                        "allocations",
                    )
                ),
                "unsafe-or-partial",
            )
            return "refused"
        if r.get("complete") is not True:
            return "unknown"
        _check(
            r["kind"] == ("object-paths" if legacy else "object-relations")
            and _span(r) == q["selection"]
            and r["point"] == "after-statement"
            and r["assumptions"]
            and not r["reasons"],
            "selection",
        )
        _check(
            len(r["pairs"]) <= 256
            and len(r["fields"]) <= 128
            and len(r["calls"]) <= 96
            and len(r["allocations"]) <= 96,
            "evidence-limit",
        )
        flags = q["flags"]
        idx = q["active"]
        n = 1 << len(idx)
        full = 1 << len(flags)
        weight = full // n
        expected = q["rows"]
        reaching = {m for m, row in enumerate(expected) if row is not None}
        _check([_span(v["declaration"]) for v in r["variables"]] == q["variables"], "visible-declarations")
        actual = {}
        if legacy:
            _check([_span(v) for v in r["inputFlags"]] == flags and len(flags) <= 5, "legacy-flags")
            _check(len(r["paths"]) <= 32, "legacy-rows")
            reached = set()
            for path in r["paths"]:
                mask = path["mask"]
                _check(type(mask) is int and 0 <= mask < full and mask not in reached, "legacy-mask")
                reached.add(mask)
                a = _active(mask, idx)
                _check(actual.setdefault(a, path["objects"]) == path["objects"], "collapsed-legacy-path")
            _check(len(reached) == weight * len(reaching), "legacy-cardinality")
        else:
            _check(
                [_span(v) for v in r["inputFlags"]] == [flags[i] for i in idx]
                and [_span(v) for v in r["ignoredFlags"]]
                == [v for i, v in enumerate(flags) if i not in idx]
                and all(v.get("reason") for v in r["ignoredFlags"]),
                "projection",
            )
            _check(
                (
                    r["projectedCombinations"],
                    r["fullCombinations"],
                    r["reachingProjected"],
                    r["reachingFull"],
                )
                == (n, full, len(reaching), weight * len(reaching)),
                "cardinality",
            )
            _check(
                len(r["groups"]) <= 32 and len(r["inputFlags"]) <= 5 and 0 < r["work"] <= 16384, "budget"
            )
            if q["merge"]:
                _check(r["joins"] > 0, "unshared")
            for group in r["groups"]:
                bits = group["valuationSet"]
                _check(type(bits) is int and 0 < bits < 1 << n, "membership")
                witness = (bits & -bits).bit_length() - 1
                _check(
                    group["projectedCount"] == bits.bit_count()
                    and group["fullCount"] == weight * bits.bit_count()
                    and group["projectedWitness"] == witness
                    and group["fullWitness"] == _full(witness, idx),
                    "witness",
                )
                for m in range(n):
                    if bits & (1 << m):
                        _check(m not in actual, "overlap")
                        actual[m] = group["objects"]
        _check(set(actual) == reaching, "reach")
        sites = {x["id"]: [_span(x), *[_span(c) for c in x["context"]]] for x in r["allocations"]}
        _check(
            len(sites) == len(r["allocations"]) == len({canon(v) for v in sites.values()}),
            "identity-collision",
        )
        for m, ids in actual.items():
            wanted = [None if s == "?" else q["refs"][s] for s in expected[m]]
            _check([None if i is None else sites[i] for i in ids] == wanted, "allocation-context")
        rows = [v for v in expected if v is not None]
        vars = r["variables"]
        for i, v in enumerate(vars):
            addresses = {row[i] for row in actual.values()}
            _check(
                v["objects"] == sorted(addresses - {None}) and v["unknown"] is (None in addresses),
                "variable",
            )
        observed = {(pair["left"], pair["right"]): pair["relation"] for pair in r["pairs"]}
        wanted = {(vars[i]["id"], vars[j]["id"]): kind for i, j, kind in _expected_pairs(rows)}
        _check(observed == wanted and len(observed) == len(r["pairs"]), "pair-class")
        if q["field"]:
            _check({f["kind"] for f in r["fields"]} >= {"read", "write"}, "field-proof")
        if q["calls"]:
            _check(r["calls"], "call-proof")
        return "exact"
    except ValueError as e:
        return str(e)
    except (KeyError, TypeError, IndexError, AttributeError):
        return "malformed"


def legacy(view, q):
    return view.at(q["file"], *q["selection"], facts="object_paths")["facts"]["object_paths"]


def candidate(view, q):
    from jstring import object_relations
    from jstring.structure import enclosing

    file = q["file"]
    node = view.evaluator.exact_node(file, *q["selection"])
    unit = view._unit(enclosing(node), "java")
    return object_relations.describe(view._ensure_flow(), file, node, unit, **q["options"])


def capture(ledger, new, reverse):
    from jstring import Inspector

    data = {}
    counts = defaultdict(Counter)
    views = {}
    for q in (reversed(ledger) if reverse else ledger):
        if q["text"] not in views:
            views[q["text"]] = Inspector({q["file"]: q["text"]})
        v = views[q["text"]]
        entry = {}
        for fn in ([legacy, candidate] if new else [legacy]):
            key = fn.__name__
            t = process_time_ns()
            try:
                result = fn(v, q)
            except Exception as e:
                result = {"queryError": type(e).__name__}
            duration = process_time_ns() - t
            status = score(q, result, fn is legacy) if "queryError" not in result else "error"
            entry[key] = dict(answer=result, score=status, cpuNs=duration)
            counts[key + "/" + q["group"]][status] += 1
        data[q["key"]] = entry
    return dict(records=data, summary=dict(counts))


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    opts = parser.parse_args()
    tasks = cases()
    if opts.mode == "freeze":
        content = canon(tasks)
        print(
            sha256(content).hexdigest(),
            len(tasks),
            len({q["text"] for q in tasks}),
            Counter(q["group"] for q in tasks),
            sum(len(q["rows"]) for q in tasks),
        )
    else:
        ledger = Path("protocols/ledger.json").read_bytes()
        _check(ledger == canon(tasks), "locked ledger drift")
        reports = capture(json.loads(ledger), opts.mode == "candidate", opts.reverse)
        print(json.dumps(reports["summary"], sort_keys=True))
        content = canon(reports)
    with opts.out.open("xb") as out:
        out.write(content)


if __name__ == "__main__":
    main()
