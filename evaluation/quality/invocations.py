"""Hand-labeled drawing exercises. Never import, compile or run the snippets."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from textwrap import indent
from time import perf_counter_ns


def cases():
    """Each marker selects one call. A None budget means an ordinary, uncharged site."""
    rows = []

    def add(key, lang, body, answer, maximum, *, extra=""):
        if lang == "python":
            source = f"def panel(ink, wide, tall{extra}):\n    # 色块\n" + indent(body, "    ") + "\n"
            file = "Grid.py"
        else:
            source = ("class Grid { void ink(int x) {}\n"
                      f"  void panel(boolean wide, boolean tall{extra}) {{\n    // 色块\n"
                      "    " + body + "\n  }\n}\n")
            file = "Grid.java"
        before, site, after = source.split("@")
        start = len(before.encode())
        if type(answer) is int:
            answer = (answer, answer)
        lo, hi = answer if answer is not None else (None, None)
        category = "unknown" if answer is None else "exact" if lo == hi else "range"
        rows.append(dict(key=lang + "." + key, file=file, source=before + site + after,
                         start=start, end=start + len(site.encode()), line=before.count("\n") + 1,
                         expected=category, minimum=lo, maximum=hi, budget=maximum,
                         policy=_policy(lo, hi, maximum)))

    def pair(key, answer, budget, py, java):
        add(key, "python", py, answer, budget)
        add(key, "java", java, answer, budget)

    # Direct counts, with different policies for the two syntactically identical calls.
    pair("once", 1, 1, "@ink(0)@", "@ink(0)@;")
    pair("empty", 0, 0, "for x in range(8, 8): @ink(x)@",
         "for(int x=8;x<8;x++) @ink(x)@;")
    pair("origin", 1, 0, "for x in range(1): @ink(x)@",
         "for(int x=0;x==0;++x) @ink(x)@;")
    pair("stride", 4, 3, "for x in range(-3, 8, 3): @ink(x)@",
         "for(int x=-3; 8>x; x+=3) { @ink(x)@; }")
    pair("reverse", 5, 5, "for x in range(13, -1, -3): @ink(x)@",
         "for(int x=13;x>=0;x-=3) { @ink(x)@; }")
    pair("first", 5, None, "for x in range(5):\n    @ink(x)@\n    ink(x)",
         "for(int x=0;x<5;x++) { @ink(x)@; ink(x); }")
    pair("second", 5, 2, "for x in range(5):\n    ink(x)\n    @ink(x)@",
         "for(int x=0;x<5;x++) { ink(x); @ink(x)@; }")
    pair("outside", 1, 2, "for x in range(50): ink(x)\n@ink(9)@",
         "for(int x=0;x<50;x++) ink(x); @ink(9)@;")
    pair("while", 4, 2, "x=9\nwhile x!=1:\n    @ink(x)@\n    x-=2",
         "int x=9; while(x!=1) { @ink(x)@; x-=2; }")
    pair("nested", 12, 11, "for y in range(3):\n    for x in range(4): @ink(y)@",
         "for(int y=0;y<3;y++) for(int x=0;x<4;x++) @ink(y)@;")
    pair("outer-empty", 0, 0, "for y in range(3,0):\n    for x in range(4): @ink(x)@",
         "for(int y=3;y<0;y++) for(int x=0;x<4;x++) @ink(x)@;")
    pair("layers", 24, None,
         "for z in range(2):\n    for y in range(3):\n        for x in range(4): @ink(x)@",
         "for(int z=0;z<2;z++) for(int y=0;y<3;y++) for(int x=0;x<4;x++) @ink(x)@;")

    # One decision per entry for each Boolean argument, including repeated reads.
    pair("optional", (0, 6), 3, "if wide:\n    for x in range(6): @ink(x)@",
         "if(wide) for(int x=0;x<6;x++) @ink(x)@;")
    pair("correlated", 0, 0, "if tall: return\nif tall: @ink(1)@",
         "if(tall) return; if(tall) @ink(1)@;")
    pair("either", (0, 1), 1, "if wide: return\nif tall: @ink(2)@",
         "if(wide) return; if(tall) @ink(2)@;")
    pair("alternative", (0, 4), 3, "for x in range(4):\n    if wide: ink(x)\n    else: @ink(7)@",
         "for(int x=0;x<4;x++) { if(wide) ink(x); else @ink(7)@; }")
    pair("always", 0, 0, "for x in range(8):\n    if False: @ink(x)@",
         "for(int x=0;x<8;x++) if(false) @ink(x)@;")
    pair("prefix", (1, 7), 0, "for x in range(7):\n    @ink(x)@\n    if tall: break",
         "for(int x=0;x<7;x++) { @ink(x)@; if(tall) break; }")
    pair("skip", 3, 3, "for x in range(7):\n    if x<4: continue\n    @ink(x)@",
         "for(int x=0;x<7;x++) { if(x<4) continue; @ink(x)@; }")
    pair("stop", 3, 1, "for x in range(10,0,-2):\n    if x==4: break\n    @ink(x)@",
         "for(int x=10;x>0;x-=2) { if(x==4) break; @ink(x)@; }")
    pair("missed-stop", 5, 4, "for x in range(1,11,2):\n    if x==4: break\n    @ink(x)@",
         "for(int x=1;x<11;x+=2) { if(x==4) break; @ink(x)@; }")
    pair("suffix", 3, 3, "for x in range(8,0,-1):\n    if 4>x: @ink(x)@",
         "for(int x=8;x>0;x--) if(4>x) @ink(x)@;")
    pair("return-before", 0, 0, "for x in range(7):\n    if x==2: return\n@ink(0)@",
         "for(int x=0;x<7;x++) if(x==2) return; @ink(0)@;")
    pair("return-after", 3, 4, "for x in range(7):\n    @ink(x)@\n    if x==2: return",
         "for(int x=0;x<7;x++) { @ink(x)@; if(x==2) return; }")
    pair("inner-stop", 6, 5,
         "for y in range(3):\n    for x in range(9):\n        if x>=2: break\n        @ink(y)@",
         "for(int y=0;y<3;y++) for(int x=0;x<9;x++) { if(x>=2) break; @ink(y)@; }")
    pair("inner-return", 4, 4,
         "for y in range(3):\n    for x in range(2):\n        if y==2: return\n        @ink(x)@",
         "for(int y=0;y<3;y++) for(int x=0;x<2;x++) { if(y==2) return; @ink(x)@; }")
    pair("large", 10**18, 10**18 - 1,
         "for y in range(1000000000):\n    for x in range(1000000000): @ink(x)@",
         "for(int y=0;y<1000000000;y++) for(int x=0;x<1000000000;x++) @ink(x)@;")

    # Unknown controls stay in the inventory. No implication about actual cost.
    pair("exception", None, 0, "if wide: raise ValueError()\n@ink(1)@",
         "if(wide) throw new RuntimeException(); @ink(1)@;")
    pair("finally", None, 3, "try:\n    @ink(2)@\nfinally:\n    ink(3)",
         "try { @ink(2)@; } finally { ink(3); }")
    pair("counter-write", None, 2, "x=0\nwhile x<6:\n    @ink(x)@\n    x+=1\n    x+=2",
         "for(int x=0;x<6;x++) { @ink(x)@; x+=2; }")
    pair("stalled", None, 3, "x=0\nwhile x<5:\n    if wide: continue\n    @ink(x)@\n    x+=1",
         "int x=0; while(x<5) { if(wide) continue; @ink(x)@; x++; }")
    pair("argument", None, 1, "for x in range(3): @ink(4//x)@",
         "for(int x=0;x<3;x++) @ink(4/x)@;")
    pair("mutable-gate", None, 1, "for x in range(4):\n    wide=not wide\n    if wide: @ink(x)@",
         "for(int x=0;x<4;x++) { wide=!wide; if(wide) @ink(x)@; }")
    add("shadow", "python", "for x in range(3): @ink(x)@", None, 2, extra=", range")
    add("later-local", "python", "for x in range(4): @ink(x)@\nrange=ink", None, 2)
    add("zero-step", "python", "for x in range(0,3,0): @ink(x)@", None, 2)
    add("dynamic", "python", "for x in range(size): @ink(x)@", None, 2, extra=", size")
    add("alias", "python", "a=box\nfor x in range(3):\n    a.fill(x)\n    if box.ready: @ink(x)@",
        None, 2, extra=", box")
    add("wrap", "java", "for(int x=2147483645;x<2147483647;x+=4) @ink(x)@;", None, 1)
    add("wrap-low", "java", "for(int x=-2147483647;x>=-2147483647;x-=2) @ink(x)@;", None, 1)
    add("dynamic", "java", "for(int x=0;x<size;x++) @ink(x)@;", None, 2, extra=", int size")
    add("narrow", "java", "for(byte x=0;x<7;x++) @ink(x)@;", None, 2)
    add("alias", "java", "int[] a=box; for(int x=0;x<box[0];x++) { a[0]--; @ink(x)@; }",
        None, 2, extra=", int[] box")
    return rows


def _policy(lo, hi, budget):
    if budget is None:
        return "ordinary"
    if lo is None:
        return "unknown"
    return "over" if lo > budget else "within" if hi <= budget else "crosses"


def inventory(rows):
    digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(sha256=digest, sites=len(rows), snapshots=len({r["source"] for r in rows}),
                languages=Counter(r["file"].split(".")[-1] for r in rows),
                counts=Counter(r["expected"] for r in rows), policies=Counter(r["policy"] for r in rows))


def query(row, mode):
    from jstring import Inspector

    file, start, end = row["file"], row["start"], row["end"]
    view = Inspector({file: row["source"]})
    if mode in {"public", "baseline"}:
        fact = "iterations" if mode == "baseline" else "invocations"
        return view.at(file, start, end, facts=fact)["facts"][fact]

    from jstring.dataflow import DataFlow
    from jstring.invocations import describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    ev = view.evaluator
    node = ev.exact_node(file, start, end)
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return describe(flow, file, node, unit)


def score(row, fact):
    """Validate both coordinates and the complete claim before comparing an explicit budget."""
    offset = dict(start=row["start"], end=row["end"])
    if (not isinstance(fact, dict) or fact.get("kind") != "invocation-count"
            or fact.get("scope") != "per-function-entry" or fact.get("byteOffset") != offset
            or fact.get("line") != row["line"] or not isinstance(fact.get("reasons"), list)):
        return "invalid", "invalid"
    if fact.get("complete") is False:
        if (fact.get("status") != "unknown" or not fact["reasons"]
                or any(k in fact for k in ("count", "minCount", "maxCount"))):
            return "invalid", "invalid"
        return ("abstained" if row["expected"] == "unknown" else "missed"), "unknown"
    lo, hi = fact.get("minCount"), fact.get("maxCount")
    if (fact.get("complete") is not True or fact["reasons"] or not fact.get("assumptions")
            or not any(e.get("role") == "call" and e.get("byteOffset") == offset for e in fact.get("evidence", ()))
            or not all(type(s) is str and 1 <= len(s) <= 78 and s.isascii() and s.isdigit()
                       and (s == "0" or s[0] != "0") for s in (lo, hi))):
        return "invalid", "invalid"
    lo, hi = int(lo), int(hi)
    if (lo > hi or (lo == hi and (fact.get("status"), fact.get("count")) != ("exact", str(lo)))
            or (lo < hi and (fact.get("status") != "range" or "count" in fact))):
        return "invalid", "invalid"
    result = "matched" if (lo, hi) == (row["minimum"], row["maximum"]) else "wrong"
    return result, _policy(lo, hi, row["budget"])


def run(mode):
    rows = cases()
    summary = dict(mode=mode, inventory=inventory(rows))
    if mode == "inventory":
        return summary
    results = []
    start = perf_counter_ns()
    for row in rows:
        try:
            fact = query({k: row[k] for k in ("file", "source", "start", "end")}, mode)
            if mode == "baseline":
                result, policy = fact["status"], "not-applicable"
            else:
                result, policy = score(row, fact)
            detail = dict(fact=fact)
        except Exception as exc:
            result, policy, detail = "error", "error", dict(exception=type(exc).__name__)
        results.append(dict(key=row["key"], result=result, policy=policy, **detail))
    summary["elapsedMs"] = round((perf_counter_ns() - start) / 1e6, 3)
    summary["results"] = Counter(r["result"] for r in results)
    summary["byPolicy"] = {label: Counter(r["policy"] for row, r in zip(rows, results)
                                         if row["policy"] == label)
                           for label in summary["inventory"]["policies"]}
    return dict(summary, rows=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "baseline", "candidate", "public"), default="inventory")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = run(args.mode)
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(cases() if args.mode == "inventory" else report, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, sort_keys=True))
