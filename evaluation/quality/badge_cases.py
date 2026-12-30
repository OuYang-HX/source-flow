"""Two brush tickets. The oracle operates solely on the lesson plan."""
import hashlib
import itertools
import json

EXT = dict(java="java", python="py", javascript="js", typescript="ts",
           tsx="tsx", arkts="ets", go="go", c="c", cpp="cpp", rust="rs")
TRANSITIONS = dict(prime=[1, 1, 1], reset=[0, 0, 0], paint=[2, 1, 2])
# A line is (guard, destination or event, operands). An uppercase guard
# denotes the else block immediately following the corresponding if.
ROUTES = (
    "f:x:b F:x:a g:y:x G:y:b",
    "g:t:x g:x:y g:y:t f:x:y",
    "f:y:a F:x:b g:x:a G:y:b",
    "g:x:b G:x:a f:y:x F:x:y",
    "f:t:y f:y:x f:x:t g:y:a",
    "g:y:a G:y:b f:x:b F:x:y",
    "f:x:b f:y:a g:t:x g:x:y g:y:t",
    "g:x:y G:y:x f:y:b F:x:a",
)


def plan(index):
    variant, route = divmod(index, 8)
    width = route % 4 + 1
    slot = (route // 4 + variant + width - 1) % width
    args = ["xyab"[(index + j) % 4] for j in range(width)]
    args[slot] = "xy"[route % 2]
    steps = [("", "x", "a"), ("", "y", "b"), ("", "t", "y"), ("", "y", "t"), ("", "t", "x"),
             ("", "prime", "xy"[route % 2])]
    steps.extend(tuple(word.split(":")) for word in ROUTES[route].split())
    steps.append(("", "z", "@" + "".join(args)))
    if route >= 4:
        steps += [("g", "x", "z"), ("G", "x", "y"),
                  ("", "z", "@" + "".join(reversed(args)))]
    guard = "fg"[route % 2]
    other = "gf"[route % 2]
    # Keep a snapshot even when the projected variable is later rebound.
    alias = "t" if route % 2 else "z"
    if alias == "t":
        steps += [("", "t", "z"), ("", "z", "x")]
    if variant == 0:
        steps += [("", "reset", alias), (guard, "prime", "x"),
                  ("", "prime", alias), (other, "prime", "y")]
    elif variant == 1:
        steps += [("", "prime", alias), (other, "prime", "t"),
                  (guard, "reset", alias)]
    else:
        steps += [("", "prime", alias), (guard, "reset", "x"),
                  ("", "reset", alias)]
    if alias == "t":
        steps.append(("", "z", "t"))
    steps.append(("", "paint", "z"))
    return width, slot, steps


def oracle(slot, steps):
    rows = []
    for f, g in itertools.product((False, True), repeat=2):
        values = {"a": 0, "b": 1}
        states = [0, 0]
        for guard, op, args in steps:
            if guard and dict(f=f, g=g)[guard.lower()] == guard.isupper():
                continue
            if args.startswith("@"):
                values[op] = values[args[slot + 1]]
            elif op in ("x", "y", "t", "z"):
                values[op] = values[args]
            else:
                ticket = values[args]
                if op == "paint":
                    if states[ticket] != 1:
                        states[ticket] = 2
                else:
                    states[ticket] = int(op == "prime")
        rows.append(states)
    return rows


def render(lang, index, used):
    protection = index >= 24
    width, slot, steps = plan(index if not protection else index - 16)
    name = f"Brush{index + 1:02}"
    py, go, rust, java = (lang == key for key in ("python", "go", "rust", "java"))
    js = lang == "javascript"
    ts = lang in ("typescript", "tsx", "arkts")
    integer = "number" if ts else "i32" if rust else "int"
    boolean = "boolean" if ts or java else "_Bool" if lang == "c" else "bool"
    semi = "" if py or go else ";"
    base = int(java)
    buf, tickets, events = bytearray(), [], []

    def line(depth, body, mark=None):
        buf.extend(("    " * (depth + base)).encode())
        if mark:
            span = dict(start=len(buf), end=len(buf) + len(body.encode()))
            if mark == "ticket":
                tickets.append(span)
            else:
                events.append(dict(**span, next=TRANSITIONS[mark].copy()))
        buf.extend((body + "\n").encode())

    def signature(fn, params, typ, returns=False):
        def param(p):
            if js:
                return p
            if go:
                return p + " " + typ
            if py or ts or rust:
                return p + ": " + typ
            return typ + " " + p
        head = fn + "(" + ", ".join(map(param, params)) + ")"
        if py:
            return "def " + head + (" -> int:" if returns else " -> None:")
        if go:
            return "func " + head + (" int" if returns else "") + " {"
        if rust:
            return "fn " + head + (" -> i32" if returns else "") + " {"
        result = integer if returns else "void"
        if ts or js:
            return "function " + head + (": " + result if ts else "") + " {"
        return ("static " if java else "") + result + " " + head + " {"

    def close():
        if not py:
            line(0, "}")
        buf.extend(b"\n")

    def assignment(var, new):
        prefix = ""
        if new:
            if rust:
                prefix = "let mut "
            elif js or ts:
                prefix = "let "
            elif not (py or go):
                prefix = "int "
        return prefix + var + (" := " if new and go else " = ")

    if java:
        line(-1, "class " + name + " {")
    if go:
        line(0, "package main\n")
    for fn in TRANSITIONS:
        line(0, signature(fn, "v", integer))
        if py:
            line(1, "pass")
        close()
    params = "pqrs"[:width]
    line(0, signature("pick", params, integer, True))
    if index == 25:
        line(1, assignment("extra", True) + params[slot] + semi)
    line(1, "return " + ("extra" if index == 25 else params[slot]) + (" + 1" if index == 24 else "") + semi)
    close()
    line(0, signature("lesson", "fg", boolean))
    for var, number in zip("ab", (index + 1, index + 31)):
        prefix = assignment(var, True)
        line(1, prefix + str(number) + semi, "ticket")
        tickets[-1]["start"] += len(prefix)
        tickets[-1]["end"] -= len(semi)
    guard = ""
    declared = set("ab")
    for condition, op, args in steps:
        if condition != guard:
            if guard and not py and not condition.isupper():
                line(1, "}")
            if condition.isupper():
                line(1, "else:" if py else "} else {")
            elif condition:
                test = condition if py or go or rust else "(" + condition + ")"
                line(1, "if " + test + (":" if py else " {"))
            guard = condition
        depth = 1 + bool(guard)
        if op in TRANSITIONS:
            if op == "paint":
                while len(buf) + 4 * (base + depth) in used:
                    buf.extend(b"\n")
                used.add(len(buf) + 4 * (base + depth))
            line(depth, op + "(" + args + ")" + semi, op)
            events[-1]["end"] -= len(semi)
        else:
            value = args
            if args.startswith("@"):
                actual = list(args[1:])
                if index == 26:
                    actual[slot] += " + 1"
                if index == 27:
                    actual[slot] = "3"
                value = "pick(" + ", ".join(actual) + ")"
            line(depth, assignment(op, op not in declared) + value + semi)
            declared.add(op)
    close()
    if java:
        line(-1, "}")
    contract = dict(tickets=tickets, events=events, initial=0, allowed=[0, 1], phase="after")
    if js:
        contract["booleanInputs"] = True
    return dict(id=lang + "-" + name, language=lang, file=name + "." + EXT[lang],
                source=buf.decode(), start=events[-1]["start"], end=events[-1]["end"],
                group="protection" if protection else "regular", contract=contract,
                rows=None if protection else oracle(slot, steps))


def frozen():
    cases = []
    for lang in EXT:
        used = set()
        cases.extend(render(lang, i, used) for i in range(28))
    return cases


def registration():
    def digest(obj):
        data = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(data.encode()).hexdigest()
    cases = frozen()
    labels = [dict(id=c["id"], rows=c.pop("rows")) for c in cases]
    return dict(count=len(cases), inputs_sha256=digest(cases), labels_sha256=digest(labels))
