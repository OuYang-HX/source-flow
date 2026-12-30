"""A post-implementation, conditional teaching exercise for explicit event tables.

One named rehearsal object per plan. An event's interpretation, an unchanging
identity, and normal continuation are supplied by the exercise. The analyzed
sources contain empty functions. No actual resource or external I/O is involved.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from . import event_protocol
from .replay import _check, _json
from .structural import _sha

# Each flow has two independent decisions, and may take an early return (!).
# Prefix, left/right step, middle, second left/right, suffix.
# Every action lives at its own site. Empty arms include one ordinary no-op.
_POLICIES = {
    666: ("prop", {"p": "prepareProp", "u": "presentProp"}, {"p": [1, 1, 2], "u": [2, 1, 2]}, 0, [0, 1]),
    672: ("desk", {"r": "returnDesk", "a": "reserveDesk", "u": "drawAtDesk"},
          {"r": [1, 1, 2], "a": [0, 0, 2], "u": [0, 2, 2]}, 0, [0, 1]),
    675: ("stamp", {"s": "stampTicket"}, {"s": [1, 2, 2]}, 0, [0, 1]),
    772: ("lamp", {"a": "borrowLamp", "r": "returnLamp"}, {"a": [1, 1], "r": [0, 0]}, 0, [0]),
    1341: ("seat", {"r": "releaseSeat", "a": "reserveSeat"},
           {"r": [1, 2, 2], "a": [0, 0, 2]}, 0, [0, 1]),
}
_PLANS = {
    666: (
        "p/u///u//", "/p/p//u//", "/p/!//u//", "/pu/pu//u/u/",
        "/p///u//", "u/p///u//", "/p/u//u//", "/p/!/u/u/u/",
    ),
    672: (
        "u/r!/u//u//", "r/a/a//u//", "/r/!//a/!/u", "u/r/!/a/u/u/",
        "r/a///u//", "/r/u//u//", "r/u/a//!/u/", "ur/!/a//u//",
    ),
    675: (
        "/s/s////", "/s!///s//", "/!/s///!/", "///s/!//",
        "s/s///!//", "/s///s//", "/!//s//s/", "s/!/s//!//",
    ),
    772: (
        "/ar/////", "/a/!//r/r/", "a/r!/r//ar//", "a/!///r//",
        "a/r/////", "a///r/a//", "/ar/a////", "/a/!//r/!/",
    ),
    1341: (
        "/r/r////", "r/a/a//r//", "r/!//a/r//", "/r!///r//",
        "r/a///r//", "/r///r//", "rr///a/r//", "r/!//a/r/r/r",
    ),
}


def _words(plan):
    p, left, right, mid, up, down, tail = plan.split("/")
    return [(p+a+mid+b+tail).split("!", 1)[0] for a in (left, right) for b in (up, down)]


def _violation(code, text):
    # Plain string predicates on the four concrete flag combinations.
    # No graph, transition matrix or solver participates in these labels.
    if code == 666:
        return "u" in text.partition("p")[0]
    if code == 672:
        return any("u" in suffix.split("a", 1)[0] for suffix in text.split("r")[1:])
    if code == 675:
        return text.count("s") > 1
    if code == 772:
        _check(all(0 <= part.count("a")-part.count("r") <= 1
                   for part in (text[:i] for i in range(len(text)+1))), "ambiguous lamp lifetime")
        return text.count("a") != text.count("r")
    _check(code == 1341, "unknown policy")
    return any(part.count("r") > 1 for part in text.split("a"))


def _render(ext, code, plan):
    name, actions, table, initial, allowed = _POLICIES[code]
    file = "Studio."+ext
    py, go = ext == "py", ext == "go"
    typed = ext in {"ts", "tsx", "ets"}
    statement = "" if py or go else ";"
    start = ("# " if py else "// ")+"排练\n"
    if ext == "java":
        start += "class Studio {\n"
    if go:
        start += "package studio\n"
    declarations = [*actions.values(), "waitBeat"]
    for fn in declarations:
        if py:
            start += f"def {fn}(): pass\n"
        elif go:
            start += f"func {fn}() {{}}\n"
        elif ext in {"java", "c", "cpp"}:
            start += ("static void "+fn+("()" if ext == "java" else "(void)")+" {}\n")
        else:
            start += "function "+fn+"()"+(": void" if typed else "")+" {}\n"
    title = {
        "c": "void scene(int left, int up) {", "cpp": "void scene(bool left, bool up) {",
        "java": "static void scene(boolean left, boolean up) {",
        "py": "def scene(left, up):", "go": "func scene(left bool, up bool) {",
    }.get(ext, "function scene(left: boolean, up: boolean): void {" if typed else "function scene(left, up) {")
    buf, sites = bytearray(start.encode()), []
    begin = len(buf)
    buf.extend((title+"\n").encode())

    def emit(word, depth):
        for token in word:
            buf.extend(b"    "*depth)
            offset = len(buf)
            text = "return" if token == "!" else actions.get(token, "waitBeat")+"()"
            buf.extend((text+statement).encode())
            if token in table:
                sites.append(dict(start=offset, end=len(buf), next=table[token]))
            buf.extend(b"\n")

    def choice(flag, a, b):
        cond = flag if py or go else "("+flag+")"
        buf.extend(("    if "+cond+(":\n" if py else " {\n")).encode())
        emit(a or ".", 2)
        buf.extend(b"    else:\n" if py else b"    } else {\n")
        emit(b or ".", 2)
        if not py:
            buf.extend(b"    }\n")

    prefix, a, b, middle, c, d, suffix = plan.split("/")
    _check("!" not in a or "!" not in b, "dead second decision")
    _check(not suffix or "!" not in c or "!" not in d, "dead suffix")
    emit(prefix, 1)
    choice("left", a, b)
    emit(middle, 1)
    choice("up", c, d)
    emit(suffix, 1)
    if not py:
        buf.extend(b"}")
    stop = len(buf.rstrip())
    buf.extend(b"\n}\n" if ext == "java" else b"\n")
    contract = dict(events=sites, initial=initial, allowed=allowed, phase="exit")
    return dict(file=file, source=buf.decode(), span=[begin, stop], contract=contract)


def cases():
    tasks, labels, seen = [], [], set()
    for code, plans in _PLANS.items():
        for ext in event_protocol._EXT:
            for plan in plans:
                task = _render(ext, code, plan)
                key = _sha(_json(task))
                site = (task["source"], task["file"], *task["span"])
                _check(site not in seen, "repeated lifecycle selection")
                seen.add(site)
                words = _words(plan)
                items = [_violation(code, word) for word in words]
                status = "none" if all(items) else "mixed" if any(items) else "all"
                tasks.append(dict(id=key, **task))
                labels.append(dict(id=key, cwe=code, status=status, words=words, violates=items))
    return tasks, labels


def inventory():
    queries, labels = cases()
    return dict(inputs=_sha(_json(queries)), labels=_sha(_json(labels)), sites=len(queries),
                groups=Counter(f'{r["cwe"]}/{r["status"]}' for r in labels))


def predict(queries):
    from jstring import Inspector

    rows = []
    for q in queries:
        file = q["file"]
        view = Inspector({file: q["source"]})
        args = file, *q["span"]
        key = "event_protocol"
        baseline = view.at(*args, facts=key)
        observed = view.assess(*args, fact=key, contract=q["contract"])
        again = view.assess(*args, fact=key, contract=q["contract"])
        _check(again == observed and view.at(*args, facts=key) == baseline, "event contract cache contamination")
        _check(not baseline["facts"][key]["complete"], "inferred an unstated protocol")
        rows.append(dict(id=q["id"], fact=observed["facts"][key]))
    return rows


def grade(query, label, reply):
    _check(query["id"] == label["id"] == reply["id"], "misaligned lifecycle answer")
    fact = reply["fact"]
    if not fact["complete"]:
        return "unknown" if fact["reasons"] and not fact.get("states") else "overclaim"
    if not fact["assumptions"] or not fact["witnesses"] or fact["phase"] != "exit":
        return "missing-proof"
    if fact["target"]["byteOffset"] != dict.fromkeys(("start", "end"), query["span"][1]):
        return "wrong-site"
    for src, event in zip(query["contract"]["events"], fact["events"], strict=True):
        if event["file"] != query["file"] or event["byteOffset"] != {k: src[k] for k in ("start", "end")}:
            return "wrong-event"
    return "conditional" if fact["status"] == label["status"] else "wrong-status"


def run():
    queries, labels = cases()
    rows = predict(queries)
    grades = [grade(*parts) for parts in zip(queries, labels, rows, strict=True)]
    return dict(registration=inventory(), outcomes=Counter(grades), grades=grades, rows=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--inventory", action="store_true")
    args = cli.parse_args()
    packet = inventory() if args.inventory else run()
    with args.out.open("xb") as stream:
        stream.write(_json(packet))
    print(_json(packet.get("outcomes", packet)).decode().strip())
