"""Inert drawing exercises with explicit ticket identities and event tables.

The reference interpreter consumes structured, handwritten actions, never
the rendered source or the analyzer's CFG. See alias_events.md.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
from time import perf_counter_ns

_EXT = ("java", "py", "go", "js", "ts", "tsx", "ets", "c", "cpp", "rs")
_WEB = {"js", "ts", "tsx", "ets"}
_OPEN, _CLOSE, _TOGGLE = (1, 2, 2), (2, 0, 2), (1, 0, 2)


def _check(value, reason):
    if not value:
        raise ValueError(reason)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _let(slot, source):
    return "let", slot, source


def _set(slot, source):
    return "set", slot, source


def _event(key, slot, row):
    return "marker", key, slot, row


def _if(flag, yes, no=()):
    return "if", flag, tuple(yes), tuple(no)


def _while(flag, *body):
    return "while", flag, body


def _plans():
    create = _event("start", "pen", _OPEN)
    finish = _event("finish", "pen", _CLOSE)
    close_a = _event("finish", "left", _CLOSE)
    close_b = _event("finish", "right", _CLOSE)
    toggle = _event("flip", "pen", _TOGGLE)
    a, b = _set("pen", "left"), _set("pen", "right")
    choice = _if("wide", [b])
    save = _let("saved", "pen")
    other = _set("saved", "right")
    restore = _event("finish", "saved", _CLOSE)
    # Every plan starts with pen holding ticket zero, after a distinct copy.
    yield "same", (create, close_a)
    yield "different", (create, close_b)
    yield "overwrite", (create, b, finish)
    yield "saved", (save, create, b, restore)
    yield "copy-not-link", (save, create, _set("left", "right"), restore)
    yield "restored", (create, b, a, finish)
    yield "choice", (choice, create, close_a)
    yield "repeated-guard", (save, choice, create, _if("wide", [other]), restore)
    yield "opposite", (save, choice, create, _if("wide", [_set("saved", "left")], [other]), restore)
    yield "independent", (save, choice, create, _if("dark", [other]), restore)
    yield "joint", (choice, create)
    yield "nested", (choice, create, _if("dark", [_if("wide", [a], [b])]), finish)
    yield "early", (create, _if("wide", ["return"]), finish)
    yield "filtered", (_if("wide", ["return"]), _if("wide", [create]), finish)
    yield "loop-break", (_while("wide", create, b, "break"), finish)
    yield "cycle", (_while("wide", toggle, b),)
    yield "three", (_let("third", 2), choice, create, _if("dark", [_set("pen", "third")]), finish)
    yield "permuted", (b, create, a, toggle, b, finish)


def _test(flag, env):
    return env[flag]


def _execute(plan, flags, ticket_count, keys, target):
    """Concrete finite-input traces with a structured loop-head recurrence."""
    slots, trace, seen = {}, [], False
    state, recent = [0] * ticket_count, [None] * len(keys)
    visits = []

    def step(seq):
        nonlocal seen
        for action in seq:
            if action in ("break", "return"):
                return action
            tag = action[0]
            if tag in ("let", "set"):
                _, slot, src = action
                slots[slot] = src if type(src) is int else slots[src]
            elif tag == "if":
                step_result = step(action[2] if _test(action[1], flags) else action[3])
                if step_result:
                    return step_result
            elif tag == "while":
                heads = set()
                while _test(action[1], flags):
                    head = tuple(sorted(slots.items())), tuple(state), tuple(recent), seen
                    if head in heads:
                        return "infinite"
                    heads.add(head)
                    result = step(action[2])
                    if result == "break":
                        break
                    if result:
                        return result
            elif tag == "marker":
                _, key, slot, row = action
                index, ticket = keys.index(key), slots[slot]
                before, prior = state.copy(), recent.copy()
                state[ticket] = row[state[ticket]]
                recent[index] = ticket
                trace.append(index)
                if key == target:
                    visits.append((before, state.copy(), prior, recent.copy(), seen, trace.copy()))
                    seen = True
            else:
                raise ValueError("invalid plan")
        return None

    end = step(plan)
    if target is None and end != "infinite":
        visits.append((state.copy(), state.copy(), recent.copy(), recent.copy(), False, trace))
    return visits


def _reference(plan, ext, tickets, keys, target, phase):
    arity = 0 if ext == "js" else 2
    visits, reached = [], 0
    for inputs in product((False, True), repeat=arity):
        flags = dict(zip(("wide", "dark"), inputs or (True, False), strict=True))
        paths = _execute(plan, flags, tickets, keys, target)
        reached += bool(paths)
        for before, after, prior, recent, repeated, trace in paths:
            visits.append(dict(inputs=list(inputs), before=before, after=after, repeated=repeated,
                               lastBefore=prior, lastAfter=recent, trace=trace))
    before = sorted({tuple(w["before"]) for w in visits})
    after = sorted({tuple(w["after"]) for w in visits})
    states = after if phase == "after" else before
    allowed = [all(s == 0 for s in state) for state in states]
    status = ("unreachable" if not allowed else "all" if all(allowed)
              else "none" if not any(allowed) else "mixed")
    pairs = []
    selected = [v["lastAfter" if phase == "after" else "lastBefore"] for v in visits]
    for i, j in combinations(range(len(keys)), 2):
        outcomes = [x[i] == x[j] for x in selected if x[i] is not None and x[j] is not None]
        relation = ("absent" if not outcomes else "same" if all(outcomes)
                    else "distinct" if not any(outcomes) else "mixed")
        pairs.append(dict(left=i, right=j, relation=relation, missing=len(outcomes) < len(visits)))
    return dict(phase=phase, status=status, states=states, pairs=pairs, before=before, after=after,
                inputCount=2**arity, reachedInputs=reached, visits=visits)


class _Writer:
    """Render one ordinary function with byte positions recorded during emission."""
    def __init__(self, ext):
        self.ext, self.file = ext, "Studio." + ext
        self.body = ("# " if ext == "py" else "// ") + "绘图练习\n"
        if ext == "go":
            self.body += "package studio\n"
        if ext == "java":
            self.body += "class Studio {\n"
        self.keys, self.events, self.tickets = [], [], []
        self.body += self.header("trace", ["paper"], True)
        self.body += " pass\n" if ext == "py" else "}\n"
        self.start = len(self.body.encode())
        self.body += self.header("draw", [] if ext == "js" else ["wide", "dark"], False) + "\n"

    def header(self, name, args, marker):
        t = "int" if marker else ("boolean" if self.ext == "java" else "_Bool" if self.ext == "c" else "bool")
        if self.ext == "py":
            return f"def {name}(" + ", ".join(f"{p}: {t}" for p in args) + "):"
        if self.ext == "go":
            return f"func {name}(" + ", ".join(f"{p} {t}" for p in args) + ") {"
        if self.ext == "rs":
            kind = "i32" if marker else "bool"
            return f"fn {name}(" + ", ".join(f"{p}: {kind}" for p in args) + ") {"
        if self.ext in _WEB:
            kind = "number" if marker else "boolean"
            params = ", ".join(args if self.ext == "js" else [f"{p}: {kind}" for p in args])
            ending = ") {" if self.ext == "js" else "): void {"
            return f"function {name}(" + params + ending
        start = "static " if self.ext == "java" else ""
        return start + f"void {name}(" + ", ".join(f"{t} {p}" for p in args) + ") {"

    def suite(self, steps, depth=1):
        ext, pad = self.ext, "    " * depth
        for stmt in steps:
            self.body += pad
            start = len(self.body.encode())
            if stmt in ("break", "return"):
                self.body += stmt
            elif stmt[0] in ("if", "while"):
                op, cond = stmt[:2]
                if ext == "js":
                    cond = "true" if cond == "wide" else "false"
                if ext == "go" and op == "while":
                    op = "for"
                if ext not in {"go", "rs", "py"}:
                    cond = f"({cond})"
                self.body += op + " " + cond + (":\n" if ext == "py" else " {\n")
                self.suite(stmt[2], depth + 1)
                if stmt[0] == "if" and stmt[3]:
                    self.body += pad + ("else:\n" if ext == "py" else "} else {\n")
                    self.suite(stmt[3], depth + 1)
                if ext != "py":
                    self.body += pad + "}\n"
                continue
            elif stmt[0] in ("let", "set"):
                _, slot, value = stmt
                prefix, op = "", "="
                if stmt[0] == "let":
                    if ext == "go":
                        op = ":="
                    elif ext in _WEB:
                        prefix = "let "
                    elif ext == "rs":
                        prefix = "let mut "
                    elif ext != "py":
                        prefix = "int "
                self.body += f"{prefix}{slot} {op} "
                if type(value) is int:
                    begin = len(self.body.encode())
                    token = str((17, 23, 29, 31)[value])
                    self.tickets.append(dict(start=begin, end=begin + len(token)))
                    self.body += token
                else:
                    self.body += value
            elif stmt[0] == "marker":
                _, key, value, row = stmt
                self.body += f"trace({value})"
                self.keys.append(key)
                self.events.append(dict(start=start, end=len(self.body.encode()), next=list(row)))
            else:
                raise ValueError("unknown action")
            self.body += "\n" if ext in {"go", "py"} else ";\n"

    def finish(self, plan):
        self.suite(plan)
        if self.ext != "py":
            self.body += "}"
        self.span = dict(start=self.start, end=len(self.body.rstrip().encode()))
        self.body += "\n}\n" if self.ext == "java" else "\n"
        return self

    def query(self, key, phase, target=None):
        focus = self.span if phase == "exit" else self.events[self.keys.index(target)]
        contract = dict(tickets=self.tickets, events=self.events, initial=0, allowed=[0], phase=phase)
        return dict(key=self.ext + "/" + key, file=self.file, source=self.body,
                    start=focus["start"], end=focus["end"], contract=deepcopy(contract))


def _controls(ext, initial):
    a = _event("a", "pen", _OPEN)
    b = _event("b", "left", _CLOSE)

    def problem(key, *steps, target=None):
        source = _Writer(ext).finish(initial + tuple(steps))
        return source.query("protect/" + key, "after" if target else "exit", target)

    yield problem("computed-binding", _set("pen", "left + 0"), a, b)
    yield problem("computed-argument", _event("a", "pen + 0", _OPEN), b)
    yield problem("external-argument", _event("a", "outside", _OPEN), b)
    q = problem("unmarked-operation", a, b)
    q["contract"]["events"].pop()
    yield q
    q = problem("untracked-ticket", a, b)
    q["contract"]["tickets"].pop()
    yield q
    q = problem("equal-literals", a, b)
    q["source"] = q["source"].replace("23", "17")
    yield q
    q = problem("wrong-origin", a, b)
    start = q["source"].encode().index(b"trace(pen)") + len("trace(")
    q["contract"]["tickets"][0] = dict(start=start, end=start+3)
    yield q
    q = problem("duplicate-marker", a, b)
    q["contract"]["events"][0] = q["contract"]["events"][1].copy()
    yield q
    q = problem("partial-transition", a, b)
    q["contract"]["events"][1]["next"].pop()
    yield q
    yield problem("too-many-events", *(_event(str(i), "pen", _TOGGLE) for i in range(17)))
    # Each marker advances only its own ticket. Four periods generate
    # hundreds of distinct repeated visits and deliberately exceed the
    # witness budget. The contract itself respects all size limits.
    events = [_event(str(i), slot, tuple((j+1) % n for j in range(8)))
              for i, (slot, n) in enumerate(zip(("pen", "right", "third", "fourth"), (5, 7, 8, 3), strict=True))]
    yield problem("witness-budget", _let("third", 2), _let("fourth", 3),
                  _while("wide", *events), target="3")


def freeze():
    queries, labels = [], []
    initial = (_let("left", 0), _let("right", 1), _let("pen", "right"), _set("pen", "left"))
    for ext in _EXT:
        for name, tail in _plans():
            plan = initial + tail
            source = _Writer(ext).finish(plan)
            for phase in ("before", "after", "exit"):
                target = None if phase == "exit" else source.keys[0 if name == "filtered" else -1]
                question = source.query(name + "/" + phase, phase, target)
                verdict = _reference(plan, ext, len(source.tickets), source.keys, target, phase)
                queries.append(question)
                labels.append(dict(key=question["key"], **verdict))
        for question in _controls(ext, initial):
            queries.append(question)
            labels.append(dict(key=question["key"], status="unknown"))
    _check(len(queries) == len({q["key"] for q in queries}) == 650, "question inventory changed")
    return queries, labels


def inventory(queries, labels):
    return dict(inputs=digest(queries), labels=digest(labels), requests=len(labels),
                byStatus=Counter(y["status"] for y in labels),
                bySyntax=Counter(q["file"].rsplit(".", 1)[1] for q in queries))


def _matches(q, site, span):
    offset = dict(start=span["start"], end=span["end"])
    return (site["file"] == q["file"] and site["byteOffset"] == offset
            and site["line"] == q["source"].encode()[:offset["start"]].count(b"\n") + 1)


def _audit(q, y, report):
    protocol, target = q["contract"], report["target"]
    for key in ("tickets", "events"):
        _check(all(_matches(q, s, anchor) for s, anchor in zip(
            report[key], protocol[key], strict=True)), "wrong source anchor")
    anchor = dict(start=q["end"], end=q["end"]) if y["phase"] == "exit" else q
    _check(_matches(q, target, anchor), "wrong observation anchor")
    events = {site["block"]: i for i, site in enumerate(report["events"])}
    _check(len(events) == len(protocol["events"]), "duplicate marker block")
    fields = ("before", "after", "lastBefore", "lastAfter", "repeated")

    def key(visit):
        return digest([visit[k] for k in fields])

    expected, present = defaultdict(set), set()
    for row in y["visits"]:
        expected[key(row)].add(digest([row["inputs"], row["trace"]]))
    for w in report["witnesses"]:
        blocks = w["blocks"]
        trace = [events[b] for b in blocks if b in events]
        _check(blocks[0] == 0 and blocks[-1] == target["block"], "bad witness endpoints")
        _check(key(w) in expected and digest([w["inputs"], trace]) in expected[key(w)], "wrong input or history")
        _check(0 < w["supportCount"] <= len(expected[key(w)]), "incorrect support bound")
        present.add(key(w))
    _check(present == expected.keys(), "missing witness")


def grade(q, y, answer):
    _check(q["key"] == y["key"], "misaligned observations")
    if "error" in answer:
        return "error"
    control = y["status"] == "unknown"
    if answer.get("complete") is False:
        if (answer.get("status") != "unknown" or not answer.get("reasons") or any(answer.get(key) for key in (
                "states", "before", "after", "slots", "events", "tickets", "parameters", "pairs",
                "witnesses", "target", "assumptions"))):
            return "uncleared"
        return "protected" if control else "unknown"
    if answer.get("complete") is not True or answer.get("reasons") != []:
        return "schema"
    if control:
        return "overclaim"
    for key in ("phase", "status", "states", "pairs", "before", "after", "inputCount", "reachedInputs"):
        if encode(y[key]) != encode(answer.get(key)):
            return "different-" + key
    try:
        _audit(q, y, answer)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return "wrong-witness"
    return "exact"


def _ask(view, q, mode):
    file, start, end, data = q["file"], q["start"], q["end"], q["contract"]
    if mode != "typed":
        name = "alias_events" if mode == "public" else mode
        obj = data if name == "alias_events" else {k: v for k, v in data.items() if k != "tickets"}
        return view.assess(file, start, end, fact=name, contract=obj)["facts"][name]
    from jstring.alias_events import AliasContract, describe
    from jstring.structure import enclosing

    ev = view.evaluator

    def node(row):
        return ev.exact_node(file, row["start"], row["end"])

    point = node(q)
    unit = view._unit(enclosing(point), ev.language_of(file))
    spec = AliasContract(file, point, tuple(map(node, data["tickets"])), tuple(map(node, data["events"])),
                         tuple(tuple(item["next"]) for item in data["events"]),
                         data["initial"], tuple(data["allowed"]), data["phase"])
    return describe(view._ensure_flow(), file, point, unit, contract=spec)


def _check_previous(q, y, result):
    if y["status"] == "unknown":
        return "outside-baseline"
    if "error" in result:
        return "error"
    if not result.get("complete"):
        return "unknown"
    return "same-scalar-status" if y["status"] == result["status"] else "different-scalar-status"


def run(mode="typed", *, reverse=False, times=None):
    from jstring import Inspector

    _check(mode in ("typed", "public", "event_protocol", "guarded_events"), "unsupported mode")
    queries, labels = freeze()
    baseline = mode in ("event_protocol", "guarded_events")
    totals, by_language, rows = Counter(), defaultdict(Counter), []
    order = range(len(queries))
    previous, view, first, repeat = None, None, 0, 0
    begin = perf_counter_ns()
    for index in reversed(order) if reverse else order:
        q, y = queries[index], labels[index]
        if (q["file"], q["source"]) != previous:
            previous = q["file"], q["source"]
            view = Inspector({q["file"]: q["source"]})

        def request():
            try:
                return _ask(view, q, mode)
            except Exception as exc:
                return dict(error=type(exc).__name__)

        start = perf_counter_ns()
        answer = request()
        first += perf_counter_ns() - start
        start = perf_counter_ns()
        again = request()
        repeat += perf_counter_ns() - start
        grade_ = _check_previous(q, y, answer) if baseline else grade(q, y, answer)
        totals[grade_] += 1
        by_language[q["file"].rsplit(".", 1)[1]][grade_] += 1
        rows.append(dict(key=q["key"], grade=grade_, stable=encode(answer) == encode(again), answer=answer))
    if reverse:
        rows.reverse()
    if times is not None:
        times.update(firstNs=first, repeatNs=repeat, wallNs=perf_counter_ns() - begin)
    return dict(inventory=inventory(queries, labels), bySyntax=by_language, totals=totals,
                unstable=sum(not r["stable"] for r in rows), rows=rows, rowsSha256=digest(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "event_protocol", "guarded_events", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    times = {}
    if args.mode == "freeze":
        q, y = freeze()
        result = dict(inputs=q, labels=y, inventory=inventory(q, y))
    else:
        result = run(args.mode, reverse=args.reverse, times=times)
    content = encode(result)
    with args.output.open("xb") as stream:
        stream.write(content)
    print(json.dumps(dict(times=times, **{k: v for k, v in result.items() if k not in {"rows", "inputs", "labels"}}),
                     sort_keys=True))
    if args.verify and args.verify.read_bytes() != content:
        raise ValueError("replay changed")


if __name__ == "__main__":
    main()
