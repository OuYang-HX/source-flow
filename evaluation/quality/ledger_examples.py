"""Conditional classroom checks of quantities and precedence in ten grammars.

These contracts are supplied by a teacher. The empty marker functions
have no intrinsic meaning. Only the order of their visits is analyzed.
The oracle uses predicates on words, independent of the transition tables.
"""
from __future__ import annotations

from collections import Counter
from itertools import product

from . import anchor_rules, classroom_positions as locations
from .replay import _check, _json
from .structural import _sha

NAMES = {
    179: "recheck-when-protection-changes-material-after-check",
    180: "establish-canonical-form-before-first-check",
    181: "check-filtered-length-before-use",
    455: "stop-or-recover-before-using-failed-setup",
    667: "leave-no-recorded-exclusive-claim-at-exit",
    764: "at-most-one-outstanding-exclusive-claim",
    765: "release-a-paired-claim-at-most-twice",
    826: "retain-use-right-until-the-designated-end-of-work",
    832: "never-return-an-unheld-token",
    909: "initialize-a-required-resource-on-every-normal-exit",
    911: "balance-references-and-recorded-count-at-handoff",
    1419: "use-the-required-initial-mode-before-first-presentation",
}
_HEADERS = {
    "java": "static void draw(boolean dark, boolean wide)",
    "go": "func draw(dark bool, wide bool)",
    "c": "void draw(_Bool dark, _Bool wide)",
    "cpp": "void draw(bool dark, bool wide)",
    "rs": "fn draw(dark: bool, wide: bool)",
    "py": "def draw(dark: bool, wide: bool)",
    "js": "function draw(dark, wide)",
    **dict.fromkeys(("ts", "tsx", "ets"), "function draw(dark: boolean, wide: boolean): void"),
}
SELECTORS = {"step-"+ext: "expression_statement" for ext in _HEADERS}
SELECTORS.update({"scope-"+ext: "function_declaration" if ext == "ets" else anchor_rules.LANGUAGES[ext][1]
                  for ext in _HEADERS})

# Event names are illustrative only. Numeric updates are external, including
# the initial quantity. Track the balance throughout or only at handoff.
_NUMERIC = {
    667: (dict(A="reserveEasel", B="returnEasel"), dict(A=1, B=-1), (0, 0, 0), "currentStatus"),
    764: (dict(A="claimSeat", B="leaveSeat"), dict(A=1, B=-1), (0, 0, 1), "status"),
    765: (dict(A="givePass", B="giveBoth"), dict(A=-1, B=-2), (2, 0, 2), "status"),
    832: (dict(A="holdBrush", B="putBrushBack"), dict(A=1, B=-1), (0, 0, 16), "status"),
    911: (dict(A="shareCopy", B="forgetCopy", C="countUp", D="countDown"),
          dict(A=1, B=-1, C=-1, D=1), (0, 0, 0), "currentStatus"),
}
_ORDER = {
    179: (dict(A="checkSurface", B="applyProtectiveLayer"),
          dict(A=[1, 1, 1], B=[0, 2, 2]), [0, 1]),
    180: (dict(A="canonicalTitle", B="checkTitle"),
          dict(A=[1, 1, 2], B=[2, 1, 2]), [0, 1]),
    181: (dict(A="checkLength", B="removeSpaces", C="presentText"),
          dict(A=[1, 1, 2], B=[0, 0, 2], C=[2, 1, 2]), [0, 1]),
    455: (dict(A="failedSetup", B="loadFallback", C="startSession"),
          dict(A=[1, 1, 2], B=[0, 0, 2], C=[0, 2, 2]), [0, 1]),
    826: (dict(A="startWork", B="finishWork", C="releaseBoard"),
          dict(A=[1, 1, 2], B=[0, 0, 2], C=[0, 2, 2]), [0, 1]),
    909: (dict(A="initializePalette", B="clearPalette"),
          dict(A=[1, 1], B=[0, 0]), [1]),
    1419: (dict(A="setRequiredMode", B="setOtherMode", C="display"),
           dict(A=[1, 1, 2], B=[0, 0, 2], C=[2, 1, 2]), [0, 1]),
}
# Each row is a prefix, choice, choice and suffix. Each choice is a
# true/false pair. Independent spelling chooses the second arm with a
# different input. Repeated spelling deliberately reuses the same input.
_PLANS = {
    667: ("A/B///", "/AB///", "A/B/B//", "/A///", "/A/AB//", "AB/A///"),
    764: ("A/B//A/", "A/B/B/A/", "/A/AB/A/", "A/A/A//", "AB/A///", "/AB/AB/A/"),
    765: ("A/A///", "/B/AA//", "A/B/A//", "/A/B/A/", "B/A/A//", "/A//A/A"),
    832: ("/B//A/", "A/B///", "/B/B//", "/A//B/", "/AB/A//", "/AB/B//A"),
    911: ("A/C///", "AC/BD///", "AC/B///", "A/CC/C//", "/AC/ACBD//", "AC/AC//D/"),
    179: ("A/B///", "B/A/A//", "A/BA//B/", "AB/A/A//", "A/B/B//", "A/B//A/"),
    180: ("A/B/B//", "B/A/A//", "/A/BA/B/", "/AB/A/B/B", "/BA/AB//", "/AB/BA/B/"),
    181: ("A/B//C/", "B/A/A/C/C", "AB/C/AC//", "A/B/BA/C/C", "AB/AC/AC//", "A/B//AC/C"),
    455: ("/A/B/C/", "/AB//C/C", "A/B//C/", "A/C/C//", "/A//B/C", "A/B/B/C/"),
    826: ("A/B//C/", "AB/C/C//", "A/CB/BC//", "AC/B/B//", "A/B/B/C/", "A/B//C/C"),
    909: ("/A/A//", "/A///", "A/B//A/", "AB/A/A//", "A/B/B//", "/AB//A/A"),
    1419: ("B/A//C/C", "A/B//C/", "B/A/A/C/", "B/C/C//", "/A/B/AC/C", "B/A//C/AC"),
}

def _words(plan, repeated):
    prefix, a, b, c, d = plan.split("/")
    return [prefix+(a, b)[i]+(c, d)[j] for i, j in product((0, 1), repeat=2)
            if not repeated or i == j]


def _violates(code, w):
    steps = [w[:n] for n in range(1, len(w)+1)]
    if code == 667:
        _check(all(0 <= p.count("A")-p.count("B") <= 1 for p in steps), "not an exit-only problem")
        return w.count("A") != w.count("B")
    if code == 764:
        return any(p.count("A") > p.count("B")+1 for p in steps)
    if code == 765:
        return w.count("A")+2*w.count("B") > 2
    if code == 832:
        return any(p.count("A") < p.count("B") for p in steps)
    if code == 911:
        return w.count("A")-w.count("B") != w.count("C")-w.count("D")
    if code == 179:
        return 0 <= w.rfind("A") < w.rfind("B")
    if code == 180:
        return "B" in w.partition("A")[0]
    if code == 181:
        return any(p.rfind("A") < p.rfind("B") for p in steps if p.endswith("C"))
    if code == 455:
        return any("C" in part.partition("B")[0] for part in w.split("A")[1:])
    if code == 826:
        return any(p.count("A") > p.count("B") for p in steps if p.endswith("C"))
    if code == 909:
        return "A" not in w.split("B")[-1]
    _check(code == 1419, "unknown obligation")
    return any(p.rfind("B") > p.rfind("A") for p in steps if p.endswith("C"))


def _script(ext, code, plan, repeated):
    py, go, rust = ext == "py", ext == "go", ext == "rs"
    line = "" if py or go else ";"
    lines = [("# " if py else "// ") + "版面"]
    if ext == "java":
        lines.append("class Canvas {")
    if go:
        lines.append("package canvas")
    balance = code in _NUMERIC
    if balance:
        names, table, bounds, field = _NUMERIC[code]
        contract = dict(initial=bounds[0], lower=bounds[1], upper=bounds[2])
        fact = "event_balance"
    else:
        names, table, accepted = _ORDER[code]
        contract = dict(initial=0, allowed=accepted)
        fact = "guarded_events" if repeated else "event_protocol"
        field = "status"
    for name in [*names.values(), "pause"]:
        if py:
            lines.append(f"def {name}(): pass")
        elif go:
            lines.append(f"func {name}() {{}}")
        elif rust:
            lines.append(f"fn {name}() {{}}")
        elif ext in {"c", "cpp", "java"}:
            lines.append("static void "+name+("()" if ext == "java" else "(void)")+" {}")
        else:
            lines.append(f"function {name}()"+("" if ext == "js" else ": void")+" {}")
    data = bytearray(("\n".join(lines)+"\n").encode())
    start = len(data)
    data.extend((_HEADERS[ext]+(":\n" if py else " {\n")).encode())
    events = []

    def emit(word, depth):
        for letter in word:
            data.extend(b"    "*depth)
            lo = len(data)
            data.extend((names.get(letter, "pause")+"()"+line).encode())
            if letter in table:
                events.append(dict(start=lo, end=len(data), **{("delta" if balance else "next"): table[letter]}))
            data.extend(b"\n")

    def choice(flag, left, right):
        test = flag if py or go or rust else "("+flag+")"
        data.extend(("    if "+test+(":\n" if py else " {\n")).encode())
        emit(left or ".", 2)
        data.extend(b"    else:\n" if py else b"    } else {\n")
        emit(right or ".", 2)
        if not py:
            data.extend(b"    }\n")

    prefix, a, b, c, d = plan.split("/")
    emit(prefix, 1)
    choice("dark", a, b)
    choice("dark" if repeated else "wide", c, d)
    if not py:
        data.extend(b"}")
    end = len(data.rstrip())
    data.extend(b"\n}\n" if ext == "java" else b"\n")
    required = [["scope-"+ext, start, end], *[["step-"+ext, x["start"], x["end"]] for x in events]]
    return dict(source=data.decode(), file="Canvas."+ext, span=[start, end], fact=fact, field=field,
                required=required, contract=dict(contract, phase="exit", events=events))


def _status(code, words):
    flags = {_violates(code, word) for word in words}
    return "mixed" if len(flags) == 2 else "none" if True in flags else "all"


def freeze():
    queries, labels, seen = [], [], set()
    for code, plans in sorted(_PLANS.items()):
        for ext, plan in product(_HEADERS, plans):
            repeatable = code in _ORDER and ext not in {"rs", "js"} and any(plan.split("/")[3:])
            for repeated in (False, True) if repeatable else (False,):
                row = _script(ext, code, plan, repeated)
                site = row["file"], row["source"], *row["span"]
                _check(site not in seen, "duplicate classroom program")
                seen.add(site)
                key = _sha(_json(row))
                words = _words(plan, repeated)
                labels.append(dict(id=key, cwe=code, words=words, status=_status(code, words),
                                   independent=_status(code, _words(plan, False))))
                queries.append(dict(id=key, **row))
    return queries, labels


def population(queries):
    return {f"Example{i:04d}."+q["file"].split(".")[-1]: (q["id"], q["source"], q["required"])
            for i, q in enumerate(queries)}


def manifest():
    queries, labels = freeze()
    return dict(inputs=_sha(_json(queries)), labels=_sha(_json(labels)), count=len(queries),
                selectors=locations.inventory(population(queries), SELECTORS),
                facts=Counter(q["fact"] for q in queries),
                groups=Counter(f'{y["cwe"]}/{y["status"]}' for y in labels))


def predict(queries, *, reverse=False):
    from jstring import Inspector
    rows = []
    for q in queries[::-1] if reverse else queries:
        view = Inspector({q["file"]: q["source"]})
        args = q["file"], *q["span"]
        key, contract = q["fact"], q["contract"]
        ordinary = view.at(*args, facts=key)
        data = view.assess(*args, fact=key, contract=contract)
        _check(not ordinary["facts"][key]["complete"] and view.at(*args, facts=key) == ordinary
               and view.assess(*args, fact=key, contract=contract) == data, "unstable explicit contract")
        answer = dict(id=q["id"], fact=data["facts"][key])
        if key == "guarded_events":
            answer["independent"] = view.assess(*args, fact="event_protocol",
                                                contract=contract)["facts"]["event_protocol"]
        rows.append(answer)
    return rows[::-1] if reverse else rows


def judge(q, y, r):
    _check(q["id"] == y["id"] == r["id"], "changed query order")
    if q["fact"] == "guarded_events":
        previous = r["independent"]
        _check(previous["complete"] and previous["status"] == y["independent"], "unexpected structural result")
    a = r["fact"]
    if not a["complete"]:
        _check(a["reasons"], "missing abstention reason")
        return "unknown", None
    _check(a["assumptions"] and a["phase"] == "exit" and a["target"]["block"] == 1,
           "expected a conditional exit")
    _check([v["byteOffset"] for v in a["events"]] ==
           [{k: t[k] for k in ("start", "end")} for t in q["contract"]["events"]], "changed event positions")
    status = a[q["field"]]
    _check(status in {"all", "none", "mixed"}, "missing normal completion")
    return ("conditional" if status == y["status"] else "conflict"), status != "all"
