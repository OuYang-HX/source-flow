"""Independent Java local-write timing tables, without executing any source."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns


# Columns are p,q = 00, 01, 10, 11. A digit is the first evaluated #n
# (one-based, in source order). T and F are the only unread outcomes.
_GUARDS = (
    ("true", "TTTT"), ("false", "FFFF"), ("p", "FFTT"), ("!p", "TTFF"), ("q", "FTFT"),
    ("#n", "1111"), ("#n && #n", "1111"),
    ("false && #n", "FFFF"), ("true || #n", "TTTT"),
    ("true && #n", "1111"), ("false || #n", "1111"),
    ("p && #n", "FF11"), ("p || #n", "11TT"), ("!(p && #n)", "TT11"),
    ("p ? #n : q", "FT11"), ("p ? q : #n", "11FT"), ("p ? #n : #n", "2211"),
    ("(p && #n) || #n", "2211"), ("(p || #n) && #n", "1122"),
    ("(p && #n) || q", "FT11"), ("(p || #n) && q", "11FT"),
    ("p & #n", "1111"), ("p | #n", "1111"), ("(p && #n) == q", "TF11"),
    ("p ? (q && #n) : (q || #n)", "2TF1"),
    ("(p && #n) ? q : #n", "2211"), ("(p || #n) ? #n : q", "1122"),
)
_ARMS = {"R": "return #n;", "W": "%n=false; return #n;", "E": "return false;"}

# @ is the selected destination. A reference to that same slot inside
# the selected instruction still sees its old value, including the implicit
# fetch in ++ and +=. Only post-commit reads receive # markers.
_TIMING = (
    ("int", "int @n=3; return #n+#n;", "R1"),
    ("int", "int @n=3; %n=4; return #n;", "W1"),
    ("int", "int @n=3; %n=#n+1; return #n;", "R1"),
    ("int", "int n=1; @n=n+1; return 0;", "E"),
    ("int", "int n=1; @n=n+1; return #n;", "R1"),
    ("int", "int @n=2; #n+=#n; return 0;", "R1"),
    ("int", "int n=1; @n+=n; return 0;", "E"),
    ("int", "int @n=2; #n++; return 0;", "R1"),
    ("int", "int n=1; @n++; return 0;", "E"),
    ("int", "int n=1; ++@n; return #n;", "R1"),
    ("int", "int @n=1, v=#n; return 0;", "R1"),
    ("int", "int v=1, @n=v; return v;", "E"),
    ("int", "int @n=1; int k=p ? #n : 0; return #n;", "R2 R1"),
    ("int", "int @n=1; int k=p ? #n : 0; %n=2; return k;", "W1 R1"),
    ("int", "int @n=1; %n=p ? #n : 2; return #n;", "W1 R1"),
    ("int", "int @n=1; while(p){} return #n;", "R1 C"),
    ("int", "int @n=1; while(p){} return 0;", "E C"),
    ("int", "int @n=1; while(p){int k=#n; break;} return #n;", "R2 R1"),
    ("int", "int @n=1; if(p){%n=2; return #n;} return 0;", "E W1"),
    ("int", "int @n=1; int x=0; x+=#n; return x;", "R1"),
    ("boolean", "boolean @n=true; %n=p || #n; return #n;", "R1 W1"),
    ("boolean", "boolean @n=true; %n=false && #n; return #n;", "W1"),
    ("boolean", "boolean @n=false; %n=true && #n; return #n;", "R1"),
    ("boolean", "boolean n=true; @n=p && n; return false;", "E"),
)

# Known semantic truths even if a limited proof domain cannot recover them.
# Correlations and direct reads of additional storage types remain scored.
_FRONTIER = (
    ("int", "int @n=2; if(p)return #n; if(!p)return #n; return 0;", "R2 R1"),
    ("int", "int @n=2; if(p && !p)return #n; return 0;", "E E"),
    ("int", "int @n=2; boolean b=false; if(b)return #n; return 0;", "E"),
    ("int", "int @n=2; int k=3; if(k>0)return #n; return 0;", "R1"),
    ("double", "double @n=1.0; return #n;", "R1"),
    ("long", "long @n=2; return #n;", "R1"),
    ("String", "String @n=null; return #n;", "R1"),
    ("int", "var @n=4; return #n;", "R1"),
)

# ? means an unsupported precondition, not a negative label.
_PROTECTED = (
    ("int", "int @n=1; paint(); return #n;"),
    ("int", "int @n=1; return measure(#n);"),
    ("int", "int @n=source(); return #n;"),
    ("int", "int @n=1; int size=1/(p ? 0 : 1); return #n;"),
    ("int", "int @n=1; int size=cells[0]; return #n;"),
    ("int", "int @n=1; int x=(int) scale; return #n;"),
    ("int", "int @n=1; try{return #n;}finally{paint();}"),
    ("int", "int @n=1; int k=(n=2); return k;"),
    ("int", "int @n=1; if(check())return #n; return 0;"),
    ("int", "int @n=1; Integer x=null; int k=x; return #n;"),
    ("int", "int @n=1; int x; return x+#n;"),
    ("int", "int @n; return 0;"),
    ("int", "int @n=1; Runnable fn=()->paint(#n); return 0;"),
    ("int", "int @n=1; int k=0; if(p && ++k>0)return #n; return 0;"),
)
_GROUPS = {"guards": 243, "timing": 24, "frontier": 8, "protected": 14}


def _case(group, returns, body, events):
    marked = f"class Grid {{ {returns} layout(boolean p,boolean q){{ {body} }} }}"
    offsets = {"@": [], "#": [], "%": []}
    source = ""
    for c in marked:
        if c in offsets:
            offsets[c].append(len(source))
        else:
            source += c
    if len(offsets["@"]) != 1 or not source.isascii() or any(source[i] != "n" for v in offsets.values() for i in v):
        raise ValueError("invalid teaching marker")
    reads, kills, stops = set(), set(), set()
    for e in events:
        if e.startswith("R"):
            reads.add(offsets["#"][int(e[1:])-1])
        elif e.startswith("W"):
            kills.add(offsets["%"][int(e[1:])-1])
            stops.add("overwrite")
        elif e in {"E", "C"}:
            stops.add("exit" if e == "E" else "cycle")
        elif e != "?":
            raise ValueError("unknown truth-table entry")
    status = "unknown" if "?" in events or reads and stops else "must" if reads else "never"
    return dict(group=group, source=source, write=offsets["@"][0], events=events, status=status,
                reads=sorted(reads), kills=sorted(kills), stops=sorted(stops))


def fixtures():
    for (expr, table), yes, no in product(_GUARDS, _ARMS, _ARMS):
        prefix = f"boolean @n=true; if({expr}){{"
        body = prefix + _ARMS[yes] + "}else{" + _ARMS[no] + "}"
        events = []
        for token in table:
            if token.isdigit():
                events.append("R" + token)
            else:
                arm = yes if token == "T" else no
                earlier = prefix if token == "T" else prefix + _ARMS[yes]
                if arm == "E":
                    events.append("E")
                else:
                    mark = "#" if arm == "R" else "%"
                    events.append(arm + str(earlier.count(mark)+1))
        yield _case("guards", "boolean", body, events)
    for group, items in (("timing", _TIMING), ("frontier", _FRONTIER)):
        for result, body, expected in items:
            yield _case(group, result, body, expected.split())
    for result, body in _PROTECTED:
        yield _case("protected", result, body, ["?"])


def freeze():
    groups, expected, digest, seen = Counter(), Counter(), sha256(), set()
    for item in fixtures():
        if item["source"] in seen:
            raise ValueError("duplicate teaching source")
        seen.add(item["source"])
        groups[item["group"]] += 1
        expected[item["status"]] += 1
        digest.update((json.dumps(item, sort_keys=True) + "\n").encode())
    if groups != _GROUPS:
        raise ValueError("denominators changed")
    return dict(schema=1, groups=groups, cases=len(seen), expected=expected,
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _interpret(item, result):
    status = result["status"]
    if status in {"must", "never"}:
        return "proved" if status == item["status"] and result["complete"] else "wrong"
    if item["group"] == "protected":
        return "guarded" if status == "unknown" else "wrong"
    if item["status"] == "unknown" and (status == "may" or result.get("firstUses") and result.get("stops")):
        return "mixed"
    return "unresolved"


def _check(file, item, answer, unit):
    keys = {"kind", "status", "complete", "reasons", "definition", "firstUses", "stops"}
    if set(answer) != keys or answer["kind"] != "local-write-uses":
        return "shape"
    status = answer["status"]
    if status not in {"must", "never", "unknown"} or answer["complete"] is not (status != "unknown"):
        return "status"
    if bool(answer["reasons"]) != (status == "unknown"):
        return "reasons"
    d, uses, stops = answer["definition"], answer["firstUses"], answer["stops"]
    if d is None:
        return None if status == "unknown" and not uses and not stops else "partial"
    if (status == "must" and (not uses or stops) or status == "never" and (uses or not stops)
            or status == "unknown" and (not uses or not stops)):
        return "cuts"
    reaching = unit.reaching
    fields = ("id", "block", "slot", "line", "byteOffset")
    actual = reaching.defs[d["id"]]
    if (d != dict(file=file, kind=actual["kind"], **{k: actual[k] for k in fields})
            or d["byteOffset"] != {"start": item["write"], "end": item["write"]+1}):
        return "destination"
    starts, kills, kinds = [], [], set()
    for u in uses:
        row = reaching.uses[u["id"]]
        if (u != dict(file=file, **{k: row[k] for k in fields}) or u["slot"] != d["slot"]
                or row["mayBeUnassigned"] or d["id"] not in row["definitions"]):
            return "use"
        starts.append(u["byteOffset"]["start"])
    for stop in stops:
        if set(stop) != {"kind", "block", "definition"}:
            return "stop-shape"
        block, kind, index = stop["block"], stop["kind"], stop["definition"]
        kinds.add(kind)
        if kind == "overwrite":
            row = reaching.defs[index]
            if row["slot"] != d["slot"] or block != row["block"]:
                return "kill-slot"
            kills.append(row["byteOffset"]["start"])
        elif index is not None or (kind == "exit" and block != 1) or (kind == "cycle" and block < 2):
            return "stop"
    # Infeasible conditional paths may survive an explicitly unresolved result.
    if status != "unknown" or item["status"] == "unknown":
        if sorted(starts) != item["reads"] or sorted(kills) != item["kills"] or sorted(kinds) != item["stops"]:
            return "order"
    return None


def run(baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if not baseline:
        from jstring.uses import describe

    report = freeze()
    outcomes, statuses, groups, errors = Counter(), Counter(), {k: Counter() for k in _GROUPS}, []
    regressions, gains, open_items = [], [], []
    cold = warm = size = 0
    for index, item in enumerate(fixtures()):
        try:
            file, offset = "Layout.java", item["write"]
            view = Inspector({file: item["source"]})
            node = view.evaluator.exact_node(file, offset, offset + 1)
            unit = view._unit(enclosing(node), "java")
            flow = DataFlow(view.evaluator, TypedCalls(view.evaluator, unit_for=view._unit), view._unit)
            start = perf_counter_ns()
            first = unit.read_obligations.describe(node) if baseline else describe(flow, file, node, unit)
            middle = perf_counter_ns()
            again = unit.read_obligations.describe(node) if baseline else describe(flow, file, node, unit)
            end = perf_counter_ns()
            cold += middle - start
            warm += end - middle
            size += len(json.dumps(first, separators=(",", ":"), sort_keys=True).encode())
            outcome = _interpret(item, first)
            statuses[first["status"]] += 1
            if not baseline:
                outcome = _check(file, item, first, unit) or outcome
                before = _interpret(item, unit.read_obligations.describe(node))
                if before == "proved" and outcome != "proved":
                    regressions.append(index)
                if before != "proved" and outcome == "proved":
                    gains.append(index)
            if first != again:
                outcome = "unstable"
        except Exception as exc:
            outcome = "error-" + type(exc).__name__
        outcomes[outcome] += 1
        groups[item["group"]][outcome] += 1
        if outcome == "unresolved":
            open_items.append(index)
        if outcome not in {"proved", "mixed", "guarded", "unresolved"}:
            errors.append(dict(index=index, outcome=outcome))
    return dict(report, fact="obligations" if baseline else "uses", outcomes=outcomes, byGroup=groups,
                statuses=statuses, regressions=regressions, newlyProved=len(gains), unresolved=open_items,
                failures=errors, coldMs=cold/1e6, warmMs=warm/1e6, factBytes=size)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    group = args.add_mutually_exclusive_group()
    group.add_argument("--freeze", action="store_true")
    group.add_argument("--baseline", action="store_true")
    opts = args.parse_args()
    result = freeze() if opts.freeze else run(opts.baseline)
    print(json.dumps(result, sort_keys=True, indent=2))
    if result.get("failures"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
