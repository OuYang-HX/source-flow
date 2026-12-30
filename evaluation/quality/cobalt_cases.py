"""Static drawing exercises. The last two columns are handwritten evidence."""
import hashlib
import json
import re

_EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", python="py", go="go", c="c", cpp="cpp", rust="rs")
# In dependency order. Each decimal token is unique within an exercise.
_HELPERS = {
    "ink": ("x", "x"),
    "dot": ("x", "11"),
    "edge": ("xy", "y"),
    "wash": ("xy", "x + y"),
    "hue": ("xyz", "(x + z)"),
    "rim": ("xy", "edge(y, x)"),
    "line": ("xy", "ink(y) + 12"),
    "glow": ("xyz", "hue(z, x, y) + 13"),
    "arc": ("xy", "rim(y, x) + x"),
    "shade": ("xyz", "line(z, y) + ink(x)"),
    "tile": ("xyz", "glow(y, z, x) + edge(x, y)"),
    "grain": ("xy", "x * y"),
    "fade": ("xy", "x - y"),
    "grid": ("x", "x * 14"),
    "trim": ("xy", "ink(x) - y"),
}
# Helpers, local definitions (last is tone), selected leaves, selected calls.
_CAL = [
    ("", "2", "2", ""),
    ("", "n", "n", ""),
    ("", "a=3|a + 4", "3 4", ""),
    ("", "a=n|a + 5", "n 5", ""),
    ("ink", "ink(6)", "6", "ink(6)"),
    ("ink", "ink(n)", "n", "ink(n)"),
    ("dot", "dot(n)", "11", "dot(n)"),
    ("wash", "wash(3, n)", "3 n", "wash(3, n)"),
    ("edge", "a=n|edge(a, 4)", "4", "edge(a, 4)"),
    ("edge", "a=n|edge(5, a)", "n", "edge(5, a)"),
    ("hue", "hue(6, n, 7)", "6 7", "hue(6, n, 7)"),
    ("hue", "hue(n, 8, 9)", "n 9", "hue(n, 8, 9)"),
    ("edge rim", "rim(2, n)", "2", "rim(2, n)|edge(y, x)"),
    ("ink line", "line(3, n)", "n 12", "line(3, n)|ink(y)"),
    ("edge", "a=edge(n, 2)|b=edge(n, 3)|a + b", "2 3", "edge(n, 2)|edge(n, 3)"),
    ("edge", "a=edge(n, 4)|b=edge(5, n)|a + b", "4 n", "edge(n, 4)|edge(5, n)"),
]
_HOLD = [
    ("hue glow", "glow(n, 2, 3)", "2 3 13", "glow(n, 2, 3)|hue(z, x, y)"),
    ("hue glow", "glow(4, n, 5)", "n 5 13", "glow(4, n, 5)|hue(z, x, y)"),
    ("edge rim arc", "arc(6, 7)", "6 7", "arc(6, 7)|rim(y, x)|edge(y, x)"),
    ("edge rim arc", "arc(n, 8)", "n 8", "arc(n, 8)|rim(y, x)|edge(y, x)"),
    ("ink line shade", "shade(2, 3, n)", "2 3 12", "shade(2, 3, n)|line(z, y)|ink(y)|ink(x)"),
    ("ink line shade", "shade(4, n, 5)", "4 n 12", "shade(4, n, 5)|line(z, y)|ink(y)|ink(x)"),
    ("edge hue glow tile", "tile(2, 3, 4)", "2 3 4 13", "tile(2, 3, 4)|glow(y, z, x)|hue(z, x, y)|edge(x, y)"),
    ("edge hue glow tile", "tile(5, 6, n)", "5 6 n 13", "tile(5, 6, n)|glow(y, z, x)|hue(z, x, y)|edge(x, y)"),
]
_GUARD = [
    ("grain", "grain(n, 3)", "", ""),
    ("fade", "fade(7, 2)", "", ""),
    ("grid", "grid(n)", "", ""),
    ("ink trim", "trim(n, 4)", "", ""),
]


def _render(lang, names, locals_, serial):
    py = lang == "python"
    go = lang == "go"
    rust = lang == "rust"
    java = lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    js = lang == "javascript"
    param, header, suffix, decl = "int {}", "int ", "", "int "
    if py:
        param, header, decl = "{}", "def ", ""
    elif go:
        param, header, suffix, decl = "{} int", "func ", " int", "var "
    elif rust:
        param, header, suffix, decl = "{}: i32", "fn ", " -> i32", "let "
    elif typed:
        param, header, suffix, decl = "{}: number", "function ", ": number", "let "
    elif js:
        param, header, decl = "{}", "function ", "let "
    elif java:
        header = "static int "
    lead = "    " if java else ""
    indent = lead + "    "
    semi = "" if py or go else ";"
    src = ("#" if py else "//") + f" 色调 {lang} {serial}\n"
    if go:
        src += "package art\n\n"
    if java:
        src += "class Palette {\n"
    returns = {}
    for name in names.split() + ["paint"]:
        args, expr = ("n", "tone") if name == "paint" else _HELPERS[name]
        src += lead + header + name + "("
        if name == "paint":
            n = len(src.encode()) + param.index("{")
        src += ", ".join(param.format(a) for a in args) + ")" + suffix
        src += ":\n" if py else " {\n"
        if name == "paint":
            for item in locals_.split("|"):
                var, val = item.split("=") if "=" in item else ("tone", item)
                src += indent + decl + var + " = " + val + semi + "\n"
        src += indent + "return "
        start = len(src.encode())
        src += expr
        returns[name] = (start, len(src.encode()))
        src += semi + "\n" + ("" if py else lead + "}\n") + "\n"
    return src.rstrip() + ("\n}\n" if java else "\n"), n, returns


def frozen() -> list[dict]:
    rows = []
    for lang, ext in _EXT.items():
        for i, (names, local, leaves, calls) in enumerate(_CAL + _HOLD + _GUARD):
            key = f"cobalt_{lang}_{i:02}"
            src, n, ret = _render(lang, names, local, i)
            data = src.encode()
            origins, hops = [], []
            for token in leaves.split():
                if token == "n":
                    origins.append([n, n + 1, "parameter"])
                else:
                    match, = re.finditer(rb"(?<!\w)" + token.encode() + rb"(?!\w)", data[data.index(b"\n"):])
                    offset = data.index(b"\n")
                    origins.append([offset + match.start(), offset + match.end(), "literal"])
            for call in calls.split("|") if calls else ():
                pos = data.index(call.encode(), ret[call.split("(")[0]][1])
                hops.append([pos, pos + len(call), *ret[call.split("(")[0]]])
            start, end = ret["paint"]
            rows.append(dict(id=key, file=key + "." + ext, language=lang, source=src,
                             start=start, end=end, group="regular" if leaves else "protection",
                             split="calibration" if i < 16 or i in (24, 25) else "holdout",
                             expected=("unknown" if not leaves else "parameter-component"
                                       if "n" in leaves else "literal-only"),
                             origins=sorted(origins), hops=sorted(hops)))
    return rows


def registration() -> dict:
    rows = frozen()
    def digest(keys):
        h = hashlib.sha256()
        for row in rows:
            obj = {k: row[k] for k in keys.split()}
            h.update((json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
        return h.hexdigest()
    return dict(count=len(rows), input_sha256=digest("id file language source start end group split"),
                labels_sha256=digest("id expected origins hops"))
