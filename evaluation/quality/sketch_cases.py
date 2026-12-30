"""Fixed single-file drawing exercises. Source strings are data only."""

_FILES = {
    "java": "Art.java", "python": "art.py", "javascript": "art.js",
    "typescript": "art.ts", "tsx": "art.tsx", "arkts": "art.ets",
    "c": "art.c", "cpp": "art.cpp", "go": "art.go", "rust": "art.rs",
}

# Helper, first parameter, second parameter, arguments, baseline index, operator.
_FAMILIES = (
    ("radius", "inner", "outer", 2, 7, 0, "+"),
    ("width", "thin", "wide", 3, 9, 1, "*"),
    ("height", "high", "low", 8, 3, 0, "-"),
    ("shade", "dark", "light", 4, 6, 1, "+"),
    ("offset", "nearby", "distant", 5, 8, 1, "*"),
    ("length", "longer", "shorter", 9, 2, 0, "-"),
)


def _render(language, name, a, b, x, y, expression):
    call = f"{name}({x}, {y})"
    if language == "python":
        return (f"def {name}({a}: int, {b}: int) -> int:\n"
                f"    return {expression}\n\n\n"
                "def draw() -> int:\n"
                f"    picked = {call}\n"
                "    return picked\n")
    if language == "go":
        return ("package art\n\n"
                f"func {name}({a} int, {b} int) int {{\n"
                f"\treturn {expression}\n}}\n\n"
                "func draw() int {\n"
                f"\tpicked := {call}\n"
                "\treturn picked\n}\n")
    if language == "rust":
        return (f"fn {name}({a}: i32, {b}: i32) -> i32 {{\n"
                f"    {expression}\n}}\n\n"
                "fn draw() -> i32 {\n"
                f"    let picked = {call};\n"
                "    picked\n}\n")
    if language in ("java", "c", "cpp"):
        prefix = "static int" if language == "java" else "int"
        params = f"int {a}, int {b}"
        empty = "void" if language == "c" else ""
        suffix, local = "", "int picked"
    else:
        suffix = "" if language == "javascript" else ": number"
        prefix, params, empty = "function", f"{a}{suffix}, {b}{suffix}", ""
        local = f"const picked{suffix}"
    body = (f"{prefix} {name}({params}){suffix} {{\n"
            f"    return {expression};\n}}\n\n"
            f"{prefix} draw({empty}){suffix} {{\n"
            f"    {local} = {call};\n"
            "    return picked;\n}\n")
    if language == "java":
        return "class Art {\n" + "".join(
            "    " + line if line.strip() else line
            for line in body.splitlines(keepends=True)
        ) + "}\n"
    return body


def cases() -> list[dict]:
    rows = []
    for language, file in _FILES.items():
        for index, (name, a, b, x, y, selected, op) in enumerate(_FAMILIES):
            family = f"{language}-{name}"
            args = language, name, a, b, x, y
            before = _render(*args, (a, b)[selected])
            variants = (
                ("same", before),
                ("move", "\n" + before),
                ("redirect", _render(*args, (b, a)[selected])),
                ("opaque", _render(*args, f"{a} {op} {b}")),
            )
            for kind, after in variants:
                rows.append(dict(id=f"sketch-{len(rows) + 1:03d}",
                                 language=language, file=file, before=before,
                                 after=after, kind=kind, family=family,
                                 split="calibration" if index < 4 else "heldout"))
    return rows
