"""Frozen role assignments for ordinary Java drawing helpers. Never run the Java text."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


_FILE = "Grid.java"


class _Text:
    """Count UTF-8 positions while constructing the input, independently of any parser."""

    def __init__(self):
        self.source = ""
        self.points = {}

    def location(self):
        offset = len(self.source.encode())
        return dict(file=_FILE, line=self.source.count("\n") + 1, byteOffset=dict(start=offset, end=offset))

    def write(self, text):
        for i, part in enumerate(text.split("~")):
            if i % 2 == 0:
                self.source += part
            else:
                key, literal = part.split(":", 1)
                self.mark(key, literal)

    def mark(self, key, text):
        if key in self.points:
            raise ValueError("duplicate source anchor")
        start = self.location()
        self.write(text)
        start["byteOffset"]["end"] = len(self.source.encode())
        self.points[key] = start


def cases():
    rows = []

    def add(key, expected, observed, verdict, args=None, *, prefix="", suffix="", fields="", extra="",
            names=("a", "b"), kind="int", guard=False, static="static ", qualification="", returns=False):
        # a, b, ... refer to caller declarations in order. ~k:literal~ marks a
        # particular fixed source. The hand labels never inspect engine output.
        written = args or tuple(observed)
        if len(written) != len(expected) or observed is not None and len(observed) != len(expected):
            raise ValueError("role count")
        t = _Text()
        result = "int" if returns else "void"
        t.write("// 窗格位置\nclass Grid {\n" + fields + "    " + static + result + " ")
        t.mark("target", "dot")
        t.write("(")
        for i, _ in enumerate(expected):
            t.write((", " if i else "") + kind + " ")
            t.mark(f"parameter{i}", ("x", "y", "z", "w")[i])
        t.write(") {" + ("return 0;" if returns else "") + "}\n" + extra)
        t.write("    " + static + result + " ")
        t.mark("caller", "layer")
        t.write("(")
        for i, name in enumerate(names):
            t.write((", " if i else "") + kind + " ")
            t.mark(chr(97 + i), name)
        if guard:
            t.write(", boolean flag")
        t.write(") { " + prefix + ("return " if returns else ""))
        call = t.location()
        t.write(qualification + "dot(")
        for i, expr in enumerate(written):
            if i:
                t.write(", ")
            t.mark(f"argument{i}", expr)
        t.write(")")
        call["byteOffset"]["end"] = len(t.source.encode())
        t.write("; " + suffix + "}\n}\n")
        origins = set(expected) | set(observed or "")
        points = {key: t.points[key] for key in sorted(origins - {"?"})}
        rows.append(dict(key=key, group=group, source=t.source, file=_FILE, call=call,
                         caller=t.points["caller"], target=t.points["target"], origins=points,
                         parameters=[t.points[f"parameter{i}"] for i in range(len(expected))],
                         arguments=[t.points[f"argument{i}"] for i in range(len(expected))],
                         expected=expected, observed=observed, verdict=verdict))

    group = "order"
    three = ("a", "b", "c")
    add("in-position", "ab", "ab", "matched")
    add("reverse", "ab", "ba", "permuted")
    add("reverse-by-contract", "ba", "ba", "matched", names=("x", "y"), args=("y", "x"))
    add("roles-precede-names", "ba", "ab", "permuted", names=("x", "y"), args=("x", "y"))
    add("cycle", "abc", "cab", "permuted", names=three)
    add("one-stays", "abc", "cba", "permuted", names=three)
    add("two-pairs", "abcd", "badc", "permuted", names=(*three, "d"))
    add("local-pair", "ab", "ba", "permuted", ("left", "right"), prefix="int left=b, right=a; ")
    add("saved", "ab", "ab", "matched", ("saved", "b"), prefix="int saved=a; a=b; ")
    add("parameter-swap", "ab", "ba", "permuted", ("a", "b"), prefix="int t=a; a=b; b=t; ")
    add("deferred", "ab", "ba", "permuted", ("row", "(a)"), prefix="int row; row=b; ")
    add("nested-copies", "ab", "ab", "matched", ("v", "b"), prefix="int u=a; int v=(u); u=b; ")
    add("later-change", "ab", "ba", "permuted", ("t", "a"), prefix="int t=b; ", suffix="t=a; ")
    add("unicode", "ab", "ab", "matched", ("高", "宽"), names=("高", "宽"))
    add("boolean", "ab", "ba", "permuted", kind="boolean")
    add("long", "ab", "ab", "matched", ("u", "b"), kind="long", prefix="long u=a; ")
    add("return-value", "ab", "ba", "permuted", ("(b)", "((a))"), returns=True)
    add("same-join", "ab", "ba", "permuted", ("v", "a"),
        prefix="int v; if(flag){v=b;}else{v=b;} ", guard=True)
    add("repeated-role-order", "aab", "aba", "permuted")
    add("multi-stage", "abc", "abc", "matched", ("u", "v", "w"),
        prefix="int u=b; int v=c; int w=c; u=a; v=b; ", names=three)

    # CWE 5.1 lists C and Perl for 688. Report Java role substitutions
    # separately as transfer exercises, without claiming coverage of C or Perl.
    group = "variable-java"
    add("left-twice", "ab", "aa", "duplicate")
    add("right-twice", "ab", "bb", "duplicate")
    add("expected-twice", "aa", "aa", "matched", ("a", "u"), prefix="int u=a; ")
    add("break-required-pair", "aa", "ab", "different", kind="boolean")
    add("replace-one", "ab", "ac", "different", names=three)
    add("new-pair", "ab", "cd", "different", names=(*three, "d"))
    add("third-twice", "ab", "cc", "duplicate", names=three)
    add("excess-repeat", "aab", "aaa", "duplicate")
    add("explicit-third", "ac", "ac", "matched", ("a", "u"), prefix="int u=c; ", names=three)
    add("copy-duplicate", "ab", "bb", "duplicate", ("u", "v"), prefix="int u=b; int v=u; ")
    add("copy-replacement", "ab", "cb", "different", ("u", "b"), names=three,
        prefix="int t=c; int u=t; t=a; ")
    add("rebound-input", "ab", "aa", "duplicate", ("a", "b"), prefix="b=a; ")
    add("restore", "ab", "ab", "matched", ("a", "b"), prefix="int keep=b; b=a; b=keep; ")
    add("branch-agrees", "ab", "bb", "duplicate", ("u", "b"),
        prefix="int u=b; if(flag) u=b; ", guard=True)
    add("third-bool", "ab", "cb", "different", names=three, kind="boolean")
    add("held", "aa", "aa", "matched", ("hold", "hold"), prefix="int hold=a; a=b; ")

    group = "fixed"
    pair = "    static final int LEFT=~k:4~, RIGHT=~l:4~;\n"
    add("field-fixed", "ak", "ak", "matched", ("a", "LEFT"), fields=pair)
    add("equal-values", "ak", "al", "different", ("a", "RIGHT"), fields=pair)
    add("field-swapped", "kl", "lk", "permuted", ("RIGHT", "LEFT"), fields=pair)
    add("field-copy", "ak", "kk", "duplicate", ("v", "LEFT"), fields=pair, prefix="int v=LEFT; ")
    add("hidden-field", "ak", "ab", "different", ("a", "LEFT"), names=("a", "LEFT"), fields=pair)
    add("hidden-local", "ak", "ab", "different", ("a", "LEFT"), prefix="int LEFT=b; ", fields=pair)
    add("local-initializer", "ka", "ka", "matched", ("v", "a"), prefix="final int v=~k:0~; ")
    add("saved-initializer", "ka", "ka", "matched", ("u", "a"),
        prefix="int v=~k:3~; int u=v; v=b; ")
    add("equal-literals", "ka", "la", "different", ("v", "a"), prefix="int v=~k:3~; v=~l:3~; ")
    add("inline", "bk", "bk", "matched", ("b", "~k:8~"))
    add("inline-boolean", "ka", "ak", "permuted", ("a", "~k:false~"), kind="boolean")
    add("same-constant", "kk", "kk", "matched", ("u", "u"), prefix="int u=~k:5~; ")

    group = "open"
    add("mixed-join", "ab", "?b", "unknown", ("v", "b"), prefix="int v=a; if(flag) v=b; ", guard=True)
    add("two-arms", "ba", "?a", "unknown", ("v", "a"),
        prefix="int v; if(flag) v=a; else v=b; ", guard=True)
    add("partially-wrong", "ab", "b?", "unknown", ("b", "a+1"))
    add("expression", "ab", "?b", "unknown", ("a+0", "b"))
    add("conditional", "ab", "a?", "unknown", ("a", "flag ? b : a"), guard=True)
    add("through-expression", "ab", "a?", "unknown", ("a", "u"), prefix="int u=a+b; ")
    add("mutable", "ab", "a?", "unknown", ("a", "step"), fields="    static int step=3;\n")
    add("cast", "ab", "?a", "unknown", ("(int)b", "a"))
    add("other-operation", "ab", "?b", "unknown", ("twice(a)", "b"),
        extra="    static int twice(int v){return v+v;}\n")
    add("uncertain-both", "ab", "??", "unknown", ("a+b", "b-a"))
    add("overload", "ab", None, "unknown", ("b", "a"), extra="    static void dot(long i,long j){}\n")
    add("instance", "ab", None, "unknown", ("a", "b"), static="")
    add("qualified", "ab", None, "unknown", ("a", "b"), qualification="Grid.")
    return rows


def inventory(rows):
    if len({(r["source"], r["call"]["byteOffset"]["start"]) for r in rows}) != len(rows):
        raise ValueError("duplicate source and call")
    if len({r["key"] for r in rows}) != len(rows):
        raise ValueError("duplicate case identifier")
    by_group = {}
    for row in rows:
        by_group.setdefault(row["group"], Counter())[row["verdict"]] += 1
    raw = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return dict(sha256=sha256(raw).hexdigest(), calls=len(rows), slots=sum(len(r["expected"]) for r in rows),
                knownSlots=sum(c != "?" for r in rows for c in r["observed"] or ""), labels=by_group)


def _point(view, item):
    span = item["byteOffset"]
    result = view.evaluator.exact_node(item["file"], span["start"], span["end"])
    if not result:
        raise ValueError("expected an exact selection")
    return result


def _query(row, baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file = row["file"]
    view = Inspector({file: row["source"]})
    call = _point(view, row["call"])
    unit = view._unit(enclosing(call), "java")
    resolver = TypedCalls(view.evaluator, unit_for=view._unit)
    flow = DataFlow(view.evaluator, resolver, view._unit)
    if baseline:
        from jstring import arguments, arity

        return dict(arity=arity.describe(resolver, file, call, unit), types=arguments.describe(flow, file, call, unit))
    from jstring.argument_origins import OriginContract, describe

    pairs = tuple((_point(view, param), _point(view, row["origins"][key]))
                  for param, key in zip(row["parameters"], row["expected"], strict=True))
    rule = OriginContract(file, call, _point(view, row["target"]), pairs)
    plain = describe(flow, file, call, unit)
    exact = describe(flow, file, call, unit, contract=rule)
    if plain != describe(flow, file, call, unit):
        raise ValueError("default fact changed")
    return dict(plain=plain, contract=exact)


def score(row, fact, explicit):
    """One score per call, with separately counted exact source positions."""
    known = 0
    result = "matched"
    if (fact.get("kind") != "argument-origins" or fact.get("call") != row["call"]
            or ("verdict" in fact) != explicit or not isinstance(fact.get("arguments"), list)):
        return "invalid", known
    observed = row["observed"]
    complete = row["verdict"] != "unknown"
    if explicit and fact["verdict"] != row["verdict"]:
        result = "missed" if fact["verdict"] == "unknown" else "wrong"
    if fact.get("complete") is not complete:
        result = "missed" if complete else "wrong"
    if not isinstance(fact.get("reasons"), list) or bool(fact["reasons"]) == fact["complete"]:
        return "invalid", known
    slots = fact["arguments"]
    if observed is None:
        return ("wrong" if slots else "abstained" if result == "matched" else result), known
    if len(slots) != len(observed):
        return ("invalid" if slots else "missed"), known
    if fact.get("target") != row["target"] or fact.get("caller") != row["caller"]:
        return "wrong-declaration", known
    for i, (slot, key) in enumerate(zip(slots, observed, strict=True)):
        if (slot.get("index") != i or slot.get("argument") != row["arguments"][i]
                or slot.get("parameter") != row["parameters"][i]):
            return "wrong-position", known
        if explicit:
            if (slot.get("expected") != row["origins"][row["expected"][i]]
                    or slot.get("matches") is not (None if key == "?" else key == row["expected"][i])):
                return "wrong", known
        elif "expected" in slot or "matches" in slot:
            return "invalid", known
        if not isinstance(slot.get("reasons"), list) or bool(slot["reasons"]) == slot.get("complete"):
            return "invalid", known
        if key == "?":
            if slot.get("complete") is not False or slot.get("origin") is not None:
                return "wrong", known
        else:
            if slot.get("complete") is not True:
                return "missed", known
            if slot.get("origin") != row["origins"][key]:
                return "wrong-origin", known
            if not any(p.get("byteOffset") == slot["origin"]["byteOffset"] and p.get("file") == row["file"]
                       for p in slot.get("path", [])):
                return "invalid", known
            known += 1
    return ("partial" if not complete and result == "matched" else result), known


def run(*, baseline=False):
    rows, results, grades = cases(), [], {}
    known_slots = Counter()
    start = perf_counter_ns()
    for row in rows:
        keys = ("arity", "types") if baseline else ("plain", "contract")
        group = grades.setdefault(row["group"], {key: Counter() for key in keys})
        item = dict(key=row["key"], group=row["group"])
        try:
            item.update(_query(row, baseline))
            for key in keys:
                if baseline:
                    fact = item[key]
                    grade = fact["contract" if key == "arity" else "status"]
                else:
                    grade, known = score(row, item[key], key == "contract")
                    known_slots[key] += known
                item[key + "Grade"] = grade
        except Exception as exc:
            item["exception"] = type(exc).__name__
            for key in keys:
                item[key + "Grade"] = "error"
        for key in keys:
            group[key][item[key + "Grade"]] += 1
        results.append(item)
    elapsed = (perf_counter_ns() - start) / 1e6
    return dict(inventory=inventory(rows), grades=grades, knownSlots=known_slots,
                elapsedMs=round(elapsed, 3), rows=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "baseline", "candidate"), default="inventory")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = (dict(inventory=inventory(cases())) if args.mode == "inventory" else run(baseline=args.mode == "baseline"))
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(cases() if args.mode == "inventory" else data, stream, sort_keys=True, indent=2)
    print(json.dumps({key: value for key, value in data.items() if key != "rows"}, sort_keys=True))
