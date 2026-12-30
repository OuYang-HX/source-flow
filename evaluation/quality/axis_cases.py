"""Deterministic coordinate exercises. The writer never parses its output."""
import hashlib
import json
from random import Random


EXT = dict(java="java", python="py", javascript="js", typescript="ts",
           tsx="tsx", arkts="ets", go="go", rust="rs", c="c", cpp="cpp")


class Writer:
    def __init__(self, lang):
        self.lang = lang
        self.data = bytearray()
        self.indent = int(lang == "java")
        self.tail = "\n" if lang in ("python", "go") else ";\n"
        self.num = {"rust": "i32", "typescript": "number", "tsx": "number",
                    "arkts": "number"}.get(lang, "int")
        self.flag = {"java": "boolean", "typescript": "boolean", "tsx": "boolean",
                     "arkts": "boolean", "python": "bool", "c": "_Bool"}.get(lang, "bool")
        if lang == "java":
            self.put("class Canvas {\n")
        elif lang == "go":
            self.put("package canvas\n\n")

    def put(self, token):
        start = len(self.data)
        self.data.extend(token.encode("utf8"))
        return [start, len(self.data)]

    def line(self, token):
        self.put("    " * self.indent + token)

    def begin(self, name, params, flag=False):
        lang = self.lang
        self.line(dict(java="static int ", c="int ", cpp="int ", python="def ",
                       rust="fn ", go="func ").get(lang, "function ") + name + "(")
        spans = []
        for index, param in enumerate(params):
            if index:
                self.put(", ")
            kind = self.flag if flag else self.num
            if lang in ("java", "c", "cpp"):
                self.put(kind + " ")
            spans.append(self.put(param))
            if lang == "go":
                self.put(" " + kind)
            elif lang not in ("java", "c", "cpp", "javascript"):
                self.put(": " + kind)
        self.put(")" + dict(python=" -> int:", go=" int {", rust=" -> i32 {",
                            typescript=": number {", tsx=": number {",
                            arkts=": number {").get(lang, " {") + "\n")
        self.indent += 1
        return spans

    def end(self):
        self.indent -= 1
        if self.lang != "python":
            self.line("}\n")

    def assign(self, name, new=True, mutable=False):
        prefix = dict(go="var ", rust="let mut " if mutable else "let ",
                      java="int ", c="int ", cpp="int ", python="").get(self.lang, "let ")
        suffix = dict(go=" int", rust=": i32", python=": int", typescript=": number",
                      tsx=": number", arkts=": number").get(self.lang, "")
        self.line((prefix + name + suffix if new else name) + " = ")

    def read(self, name):
        self.line("return ")
        span = self.put(name)
        self.put(self.tail)
        return span


def exercise(lang, n):
    rng = Random(83929 + 997 * list(EXT).index(lang) + n)
    guard = n - 24
    branch = guard < 0 and n % 4 in (1, 2)
    depth = 1 + n // 8 if guard < 0 else 1
    w = Writer(lang)
    helpers = []
    for level in range(depth):
        width = rng.randint(2 if not level else 1, 4)
        slot = rng.randrange(width)
        name = ("pick", "shift", "align")[level]
        params = rng.sample(["row", "col", "base", "step", "side", "unit"], width)
        spans = w.begin(name, params)
        if guard == 0:
            w.line("return " + params[slot] + " + 1" + w.tail)
            returned = None
        else:
            if guard == 1:
                w.assign("temp")
                w.put(params[slot] + w.tail)
            returned = w.read("temp" if guard == 1 else params[slot])
        helpers.append((name, width, slot, spans[slot], returned))
        w.end()
        w.put("\n")

    w.begin("draw", ["flip"] if branch else [], flag=True)
    env = {}

    def literal(name, number, new=True, mutable=False):
        w.assign(name, new, mutable)
        origin = w.put(str(number))
        w.put(w.tail)
        env[name] = [dict(terminal=origin, links=[])]
        return origin

    number = rng.randrange(10, 90)
    live, other = rng.sample(["x", "y"], 2)
    unused = literal(other, number)
    repeat = guard < 0 and n % 5 == 0
    literal(live, number, mutable=branch or repeat)
    if repeat:
        literal(live, rng.randrange(100), False)
    if branch:
        w.line("if flip" if lang in ("go", "rust", "python") else "if (flip)")
        w.put(":\n" if lang == "python" else " {\n")
        w.indent += 1
        literal(live, rng.randrange(100), False)
        left = env[live]
        w.indent -= 1
        w.line("else:\n" if lang == "python" else "} else {\n")
        w.indent += 1
        literal(live, rng.randrange(100), False)
        env[live] = left + env[live]
        w.end()

    current = live
    for level, (name, width, slot, formal, returned) in enumerate(helpers):
        if rng.randrange(2):
            alias = "point" + str(level)
            w.assign(alias)
            w.put(current + w.tail)
            env[alias] = env[current]
            current = alias
        args = [rng.choice([other, current, str(rng.randrange(100))]) for _ in range(width)]
        args[slot] = current
        if not level:
            args[(slot + 1) % width] = other
        if guard == 2:
            args[slot] += " + 2"
        if guard == 3:
            args[slot] = name + "(" + ", ".join(args) + ")"
        dest = "z" if level == depth - 1 else "axis" + str(level)
        w.assign(dest)
        start = w.put(name + "(")[0]
        actual = []
        for i, token in enumerate(args):
            if i:
                w.put(", ")
            actual.append(w.put(token))
        stop = w.put(")")[1]
        w.put(w.tail)
        link = dict(index=slot, call=[start, stop], argument=actual[slot],
                    formal=formal, returned=returned)
        env[dest] = [dict(terminal=r["terminal"], links=[link] + r["links"])
                     for r in env[current]]
        current = dest
    start, end = w.read("z")
    w.end()
    if lang == "java":
        w.put("}\n")
    routes = env["z"] if guard < 0 else None
    focus = rng.choice(routes)["terminal"] if routes and n % 2 else unused
    return dict(id=f"axis_{lang}_{n:02}", language=lang, file="Canvas." + EXT[lang],
                source=w.data.decode("utf8"), start=start, end=end,
                group="regular" if routes else "protection", focus=focus, routes=routes)


def frozen():
    return [exercise(lang, n) for lang in EXT for n in range(28)]


def digest(rows):
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf8")).hexdigest()


def registration():
    rows = frozen()
    inputs = [{k: v for k, v in row.items() if k not in ("routes", "group")} for row in rows]
    labels = [{k: row[k] for k in ("id", "group", "routes")} for row in rows]
    return dict(count=len(rows), input_sha256=digest(inputs), labels_sha256=digest(labels))
