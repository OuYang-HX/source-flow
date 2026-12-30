"""Produce inert drawing-board worksheets. No source interpreter is used."""
import hashlib
import json

EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
           arkts="ets", python="py")
WORDS = "Clay Rose Flax Ink Leaf Plum Sky Silk Moss Sand Snow Pine Mint".split()
NAMES = "hue tile mark tone wash edge dust fold sheet tint grain rim".split()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def worksheet(lang, index):
    key = hashlib.sha256(f"ochre/{lang}/{index}".encode()).hexdigest()
    seed = int(key[:8], 16)
    py, java = lang == "python", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    pad = " " * (4 if seed % 2 else 2)
    indent = pad * (2 if java else 1)
    cls = "Canvas" + key[:8]
    fname = "shade" + key[8:14]
    source = bytearray()

    def emit(token):
        start = len(source)
        source.extend(token.encode())
        return start, len(source)

    def variable(name):
        return ("String " if java else "") + name + (": string" if typed else "")

    if java:
        emit("class " + cls + " {\n" + pad + "static String ")
    else:
        emit("def " if py else "function ")
    emit(fname + "(")
    leaves = {}
    params = ["pigment", "paper"][:1 + (seed // 7) % 2]
    for i, param in enumerate(params):
        if i:
            emit(", ")
        prefix, suffix = variable(param).split(param)
        emit(prefix)
        leaves[param] = {(*emit(param), "parameter")}
        emit(suffix)
    emit("):\n" if py else ("): string {\n" if typed else ") {\n"))

    def bind(name, expression):
        emit(indent + ("" if java or py else "const ") + variable(name) + " = ")
        deps = set()
        for token in expression:
            pos = emit(token)
            if token.startswith('"'):
                deps.add((*pos, "literal"))
            elif token in leaves:
                deps.update(leaves[token])
            elif token == "glaze":
                deps.add((-1, -1, "opaque"))
        leaves[name] = deps
        emit("\n" if py else ";\n")
        return pos

    def word(i):
        return '"' + WORDS[(seed + i * 3) % len(WORDS)] + '"'

    def local(i):
        return NAMES[(seed + i) % len(NAMES)]

    protected = index >= 24
    slot = index % 12
    count = 3 + slot % 5
    injection = (seed // 13) % (count - 1)
    gap = " + " if seed % 3 else "+"
    bind(local(0), [word(0)])
    for i in range(1, count):
        prev = local(i - 1)
        part = word(i)
        if i == injection + 1 and index >= 12:
            part = params[seed % len(params)]
        mode = (slot + i + seed) % 6
        if mode == 0 and part.startswith('"'):
            expr = [prev]
        elif mode == 1:
            expr = ["(", part, gap, prev, ")", gap, prev]
        elif mode == 2:
            expr = [prev, gap, "(", local(seed % i), gap, part, ")"]
        elif mode == 3:
            expr = [part, gap, prev]
        elif mode == 4:
            expr = ["(", prev, ")", gap, part]
        else:
            expr = [prev, gap, part]
        if protected and i == 1 + slot % (count - 1):
            expr = ["glaze", "("] + expr + [")"]
        bind(local(i), expr)
        if i == 2 and seed % 4 == 0:
            emit("\n")
    alias = local(count - 1)
    if seed % 3 == 1:
        bind(local(count), [alias])
        alias = local(count)
    start, end = bind("name", [alias])
    emit(indent + "return name" + ("\n" if py else ";\n"))
    if not py:
        emit(pad + "}\n}\n" if java else "}\n")
    kinds = {kind for _, _, kind in leaves[alias]}
    expected = ("unknown" if "opaque" in kinds else
                "parameter-component" if "parameter" in kinds else "literal-only")
    holdout = index >= 26 if protected else slot >= 8
    return dict(id="text-" + key[:16], language=lang, file=cls + "." + EXT[lang],
                source=source.decode(), start=start, end=end,
                group="protection" if protected else "regular",
                split="holdout" if holdout else "calibration", expected=expected,
                origins=[] if expected == "unknown" else sorted(map(list, leaves[alias])))


def frozen():
    return sorted((worksheet(lang, i) for lang in EXT for i in range(28)),
                  key=lambda row: row["id"])


def registration():
    rows = frozen()
    inputs = [{k: v for k, v in row.items() if k not in ("expected", "origins")}
              for row in rows]
    labels = [{k: row[k] for k in ("id", "expected", "origins")} for row in rows]
    return dict(count=len(rows), inputs_sha256=digest(inputs), labels_sha256=digest(labels))
