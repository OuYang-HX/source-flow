"""Frozen canvas traversal fixtures. Source strings are data only."""

import hashlib
import json
from pathlib import Path

_EXT = dict(java="java", python="py", javascript="js", typescript="ts", tsx="tsx",
            arkts="ets", go="go", rust="rs", c="c", cpp="cpp")

# nMax, budget, dimensions. Uppercase means inclusive. + marks closed literals.
_PLAN = (
    (1, 1, "n"),
    (2, 1, "N"),
    (3, 0, "0"),
    (4, 2, "2+"),
    (5, 20, "n n"),
    (6, 36, "n N"),
    (4, 6, "n a"),
    (3, 5, "n A"),
    (2, 10, "N A"),
    (5, 10, "2 n"),
    (4, 0, "n 0+"),
    (6, 1, "1 a"),
    (5, 10, "n a b"),
    (4, 15, "n A B"),
    (3, 20, "N a A"),
    (2, 9, "n 2+ a"),
    (1, 4, "N n N"),
    (6, 60, "n a 3"),
    (4, 5, "n a b c"),
    (3, 10, "n A b A"),
    (5, 50, "2+ n a B"),
    (6, 5, "n a b c d"),
    (2, 12, "N A B C D"),
    (4, 30, "n 2 a B c"),
)
_GUARDS = ("reverse", "stride", "break", "mutation", "branch")
_NAMES = "abcde"


def _dimensions(plan):
    return [(token[0].lower(), token.isupper() or token.endswith("+"))
            for token in plan.split()]


def _visits(dims, n):
    values = {"n": n}

    def walk(depth):
        if depth == len(dims):
            return 1
        bound, closed = dims[depth]
        stop = int(bound) if bound.isdigit() else values[bound]
        visits = 0
        for value in range(stop + int(closed)):
            values[_NAMES[depth]] = value
            visits += walk(depth + 1)
        return visits

    return walk(0)


def _wrapper(lang):
    if lang == "python":
        return "def paint(n):\n", "", 1
    if lang == "java":
        return "class Canvas {\n    static void paint(int n) {\n", "    }\n}\n", 2
    head = {
        "javascript": "function paint(n)",
        "go": "package art\n\nfunc paint(n int)",
        "rust": "fn paint(n: i32)",
        "c": "void paint(int n)",
        "cpp": "void paint(int n)",
    }.get(lang, "function paint(n: number): void")
    return head + " {\n", "}\n", 1


def _header(lang, var, bound, closed, guard):
    reverse = guard == "reverse"
    stride = guard == "stride"
    if lang == "python":
        args = "n, 0, -1" if reverse else "0, n, 2" if stride else (
            bound + (" + 1" if closed else ""))
        return f"for {var} in range({args}):"
    if lang == "rust":
        seq = "0.." + ("=" if closed else "") + bound
        if reverse or stride:
            seq = f"({seq})." + ("rev()" if reverse else "step_by(2)")
        return f"for {var} in {seq} {{"
    begin = "n" if reverse else "0"
    test = "> 0" if reverse else ("<= " if closed else "< ") + bound
    step = "--" if reverse else " += 2" if stride else "++"
    tail = f"; {var} {test}; {var}{step}"
    if lang == "go":
        return f"for {var} := {begin}{tail} {{"
    decl = "int " if lang in ("java", "c", "cpp") else "let "
    hint = ": number" if lang == "arkts" else ""
    return f"for ({decl}{var}{hint} = {begin}{tail}) {{"


def _render(lang, dims, guard=None):
    prefix, suffix, base = _wrapper(lang)
    if lang == "rust" and guard == "mutation":
        prefix = prefix.replace("(n:", "(mut n:")
    py = lang == "python"
    lines = []
    for level, (bound, closed) in enumerate(dims):
        lines.append("    " * (base + level) +
                     _header(lang, _NAMES[level], bound, closed, guard))
    indent = "    " * (base + len(dims))
    if guard == "branch":
        if py:
            lines.extend([indent + "if a == 0:", indent + "    pass"])
        else:
            test = "a == 0" if lang in ("rust", "go") else "(a == 0)"
            lines.append(indent + "if " + test + " {}")
    elif guard in ("break", "mutation"):
        stmt = "break" if guard == "break" else "n -= 1"
        lines.append(indent + stmt + ("" if py or lang == "go" else ";"))
    elif py:
        lines.append(indent + "pass")
    if not py:
        for level in reversed(range(len(dims))):
            lines.append("    " * (base + level) + "}")
    body = "\n".join(lines)
    return (prefix + body + "\n" + suffix, len(prefix.encode()) + 4 * base,
            len((prefix + body).encode()))


def frozen():
    """Return a fresh ordered list on every call."""
    rows = []
    for lang, ext in _EXT.items():
        for number, (limit, maximum, plan) in enumerate(
                _PLAN + ((4, 3, "n"),) * len(_GUARDS), 1):
            guard = None if number <= len(_PLAN) else _GUARDS[number - len(_PLAN) - 1]
            dims = _dimensions(plan)
            source, start, end = _render(lang, dims, guard)
            rows.append(dict(
                id=f"canvas-{lang}-{number:02d}", language=lang, file="paint." + ext,
                source=source, start=start, end=end,
                group="protection" if guard else "regular",
                nMax=limit, maximum=maximum,
                counts=None if guard else [_visits(dims, n) for n in range(limit + 1)],
            ))
    return rows


def _digest(data):
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def registration():
    rows = frozen()
    sources = [{k: v for k, v in row.items() if k != "counts"} for row in rows]
    labels = [{k: row[k] for k in ("id", "counts", "maximum")} for row in rows]
    return dict(
        generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256=_digest(sources), labels_sha256=_digest(labels),
        total=len(rows), regular=len(_PLAN) * len(_EXT),
        protection=len(_GUARDS) * len(_EXT),
        by_language={lang: dict(regular=len(_PLAN), protection=len(_GUARDS))
                     for lang in _EXT},
    )
