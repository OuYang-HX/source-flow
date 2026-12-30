"""Deterministic drawing exercises. Source text is only ever written as data."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from random import Random

LANGS = "java python javascript typescript tsx arkts c cpp go rust".split()
EXT = "java py js ts tsx ets c cpp go rs".split()
TYPED = {"typescript", "tsx", "arkts"}
EVENTS = {"stroke": 2, "finish": 1}


def chain(rng, n):
    """Leaf index and a sequence of maps from callee slots into caller slots."""
    widths = [rng.randrange(1, 5) for _ in range(2 + n % 3)]
    leaf = rng.randrange(widths[0])
    maps = [tuple(rng.randrange(w) for _ in range(prev))
            for prev, w in zip(widths, widths[1:])]
    return widths, leaf, maps


def lesson(rng, n, width):
    first, second = rng.sample(["a", "b"], 2)
    flag, other = rng.sample(["f", "g"], 2)
    args = tuple(rng.choice(("a", "b", "y")) for _ in range(width))
    steps = [("copy", "y", first),
             ("if", flag, [("set", "y", second)], [("stroke", first)]),
             ("call", "x", args)]
    if n % 2:
        more = tuple(rng.choice(("a", "b", "x", "y")) for _ in range(width))
        steps += [("stroke", "x"), ("rebind", "x", more)]
    steps += [("if", other, [("stroke", "x"), ("finish", "y")],
               [("stroke", "y"), ("finish", "x")])]
    if n % 6 == 0:
        steps += [("finish", second), ("finish", first)]
    elif n % 6 == 1:
        steps += [("stroke", "x")]
    elif n % 6 == 2:
        steps += [("if", flag, [("finish", first), ("finish", second)],
                   [("stroke", "x")])]
    elif n % 6 == 3:
        steps += [("if", flag, [("if", other, [("finish", first)],
                                               [("stroke", second)])],
                   [("finish", "x")])]
    elif n % 6 == 4:
        steps += [("set", "y", "x"), ("finish", "y")]
    return steps


def truth(steps, leaf, maps):
    slot = leaf
    for mapping in maps:
        slot = mapping[slot]

    def walk(block):
        for op, name, *tail in block:
            if op == "if":
                walk(tail[0 if flags[name] else 1])
            elif op in EVENTS:
                state[values[name]] = EVENTS[op]
            else:
                source = tail[0][slot] if op in ("call", "rebind") else tail[0]
                values[name] = values[source]

    rows = []
    for f, g in product((False, True), repeat=2):
        flags = dict(f=f, g=g)
        values = dict(a=0, b=1)
        state = [0, 0]
        walk(steps)
        rows.append(state)
    return rows


class Writer:
    def __init__(self, lang):
        self.lang = lang
        self.text = ""
        self.level = 0
        self.semi = "" if lang in ("go", "python") else ";"
        self.contract = dict(tickets=[], events=[], initial=0, allowed=[0, 1], phase="exit")
        if lang == "javascript":
            self.contract["booleanInputs"] = True
        if lang == "go":
            self.line("package pastel\n")
        if lang == "java":
            self.line("class Pastel {")
            self.level += 1

    def line(self, body, mark=None):
        self.text += "    " * self.level
        start = len(self.text.encode())
        if mark is not None:
            pos = start + len(body[:body.index(mark)].encode())
            span = dict(start=pos, end=pos + len(mark.encode()))
            if mark.isdigit():
                self.contract["tickets"].append(span)
            else:
                state = EVENTS[mark.split("(")[0]]
                self.contract["events"].append(dict(**span, next=[state] * 3))
        self.text += body + "\n"
        return start

    def begin(self, name, names, returns=False):
        lang = self.lang
        kind = "int"
        if lang in TYPED:
            kind = "number"
        elif lang == "rust":
            kind = "i32"
        arg = kind if name != "draw" else (
            "_Bool" if lang == "c" else "boolean" if lang in TYPED | {"java"} else "bool")
        result = kind if returns else "void"
        if lang in TYPED | {"python", "rust"}:
            params = ", ".join(f"{p}: {arg}" for p in names)
        elif lang == "go":
            params = ", ".join(f"{p} {arg}" for p in names)
        elif lang == "javascript":
            params = ", ".join(names)
        else:
            params = ", ".join(f"{arg} {p}" for p in names)
        head = f"{name}({params})"
        if lang == "python":
            header = "def " + head + (" -> int:" if returns else " -> None:")
        elif lang == "rust":
            header = "fn " + head + (" -> i32" if returns else "") + " {"
        elif lang == "go":
            header = "func " + head + (" int" if returns else "") + " {"
        elif lang in TYPED | {"javascript"}:
            header = "function " + head + ("" if lang == "javascript" else ": " + result) + " {"
        else:
            header = ("static " if lang == "java" else "") + result + " " + head + " {"
        start = self.line(header)
        self.level += 1
        return start

    def close(self):
        self.level -= 1
        if self.lang != "python":
            self.line("}")

    def assign(self, name, rhs, declare=True, ticket=False, mutable=False):
        left = name
        if declare:
            if self.lang == "rust":
                left = ("let mut " if mutable else "let ") + name + ": i32"
            elif self.lang in TYPED:
                left = "let " + name + ": number"
            elif self.lang == "javascript":
                left = "let " + name
            elif self.lang == "go":
                left = "var " + name + " int"
            elif self.lang != "python":
                left = "int " + name
        self.line(f"{left} = {rhs}" + self.semi, rhs if ticket else None)

    def block(self, steps, outer, n):
        for op, name, *tail in steps:
            if op == "if":
                header = dict(python=f"if {name}:", go=f"if {name} {{",
                              rust=f"if {name} {{").get(self.lang, f"if ({name}) {{")
                self.line(header)
                self.level += 1
                self.block(tail[0], outer, n)
                self.level -= 1
                self.line("else:" if self.lang == "python" else "} else {")
                self.level += 1
                self.block(tail[1], outer, n)
                self.close()
            elif op in EVENTS:
                call = f"{op}({name})"
                self.line(call + self.semi, call)
            elif op in ("call", "rebind"):
                args = list(tail[0])
                if n == 26:
                    args[0] = "7"
                if n == 27:
                    args[0] += " + 1"
                self.assign(name, f"{outer}({', '.join(args)})", op == "call", mutable=n % 2)
            else:
                self.assign(name, tail[0], op == "copy", mutable=True)


def exercise(lang, n):
    rng = Random(f"pastel/{lang}/{n}")
    widths, leaf, maps = chain(rng, n)
    steps = lesson(rng, n, widths[-1])
    w = Writer(lang)
    for name in EVENTS:
        w.begin(name, ["ticket"])
        if lang == "python":
            w.line("pass")
        w.close()
        w.text += "\n"
    for i, width in enumerate(widths):
        params = "pqrs"[:width]
        name = f"shade{i}"
        w.begin(name, params, True)
        if i:
            args = ", ".join(params[j] for j in maps[i - 1])
            expr = f"shade{i-1}({args})"
        else:
            expr = params[leaf]
            if n == 24:
                expr += " + 1"
            if n == 25:
                w.assign("temp", expr)
                expr = "temp"
        w.line("return " + expr + w.semi)
        w.close()
        w.text += "\n"
    start = w.begin("draw", "fg")
    for var, ticket in zip("ab", rng.sample(range(10, 90), 2)):
        w.assign(var, str(ticket), ticket=True)
    w.block(steps, name, n)
    w.close()
    end = len(w.text.rstrip().encode())
    if lang == "java":
        w.close()
    key = f"pastel_{lang}_{n:02d}"
    return dict(id=key, language=lang, file=key + "." + EXT[LANGS.index(lang)],
                source=w.text, start=start, end=end, contract=w.contract,
                group="regular" if n < 24 else "protection",
                rows=truth(steps, leaf, maps) if n < 24 else None)


def frozen():
    return [exercise(lang, n) for lang in LANGS for n in range(28)]


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def registration():
    cases = frozen()
    inputs = [{k: v for k, v in c.items() if k not in ("group", "rows")} for c in cases]
    labels = [{k: c[k] for k in ("id", "group", "rows")} for c in cases]
    return dict(count=len(cases), input_sha256=sha256(encode(inputs)).hexdigest(),
                labels_sha256=sha256(encode(labels)).hexdigest())


if __name__ == "__main__":
    dest = Path(__file__).parent / "results/pastel_cases/registration.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(encode(registration()))
