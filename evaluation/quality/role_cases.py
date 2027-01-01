"""Drawing exercises with explicit role contracts and handwritten sources."""

_EXTENSIONS = {
    "cpp": "cpp", "javascript": "js", "typescript": "ts",
    "tsx": "tsx", "arkts": "ets", "python": "py",
}

# Family, required paint slots, local initializers for x/y/z, draw arguments,
# actual paint slots, verdict. Empty actual slots mean no complete sequence.
_PLANS = {
    "calibration": (
        ("point", "ab", "", "a, b", "ab", "matched"),
        ("offset", "ca", "c", "x, a", "ca", "matched"),
        ("echo", "bdb", "bd", "x, y, b", "bdb", "matched"),
        ("mirror", "cd", "", "d, c", "dc", "permuted"),
        ("wheel", "abc", "b", "x, c, a", "bca", "permuted"),
        ("stripe", "aac", "ca", "y, x, a", "aca", "permuted"),
        ("dot", "bc", "c", "x, c", "cc", "duplicate"),
        ("shade", "bad", "a", "b, x, c", "bac", "different"),
        ("sum", "ad", "", "a + b, d", "", "unknown"),
        ("gap", "cab", "c", "x, a, b - d", "", "unknown"),
    ),
    "heldout": (
        ("tile", "dba", "abd", "z, y, x", "dba", "matched"),
        ("pair", "cc", "cc", "y, x", "cc", "matched"),
        ("arc", "bdc", "", "b, d, c", "bdc", "matched"),
        ("flip", "ad", "ad", "y, x", "da", "permuted"),
        ("spin", "dca", "cd", "a, y, x", "adc", "permuted"),
        ("band", "dbd", "d", "b, x, x", "bdd", "permuted"),
        ("hatch", "cba", "bc", "y, x, x", "cbb", "duplicate"),
        ("wash", "dd", "d", "a, x", "ad", "different"),
        ("scale", "dcb", "b", "d, c * a, x", "", "unknown"),
        ("shift", "ba", "ba", "x, y + d", "", "unknown"),
    ),
}


def _render(language, split, plan):
    family, required, copies, arguments, actual, expected = plan
    python = language == "python"
    cpp = language == "cpp"
    typed = language in ("typescript", "tsx", "arkts")
    prefix = "def " if python else "void " if cpp else "function "
    annotation = ": number" if typed else ""
    result = ": void" if typed else ""
    indent = {"python": "    ", "tsx": "    ", "arkts": "\t"}.get(language, "  ")
    local = "" if python else "int " if cpp else "let " if language == "arkts" else "const "
    newline = "\n" if python else ";\n"
    source = bytearray()

    def emit(text):
        start = len(source)
        source.extend(text.encode("utf-8"))
        return [start, len(source)]

    def signature(name, names):
        emit(prefix + name + "(")
        spans = {}
        for i, letter in enumerate(names):
            if i:
                emit(", ")
            if cpp:
                emit("int ")
            spans[letter] = emit(letter)
            emit(annotation)
        emit(")" + result)
        return spans

    formals = signature("draw", "uvw"[:len(required)])
    emit(":\n    pass" if python else " {}")
    target = [0, len(source)]
    emit("\n\n")
    inputs = signature("paint", "abcd")
    emit(":\n" if python else " {\n")
    for name, value in zip("xyz", copies):
        emit(f"{indent}{local}{name}{annotation} = {value}{newline}")
    emit(indent)
    start, end = emit(f"draw({arguments})")
    emit(newline)
    if not python:
        emit("}\n")

    return {
        "id": f"{language}-{split}-{family}",
        "file": f"{family}.{_EXTENSIONS[language]}",
        "source": source.decode("utf-8"),
        "language": language, "split": split, "family": family,
        "group": "regular" if actual else "protection", "expected": expected,
        "start": start, "end": end, "target": target,
        "formals": list(formals.values()),
        "required": [inputs[name].copy() for name in required],
        "origins": [inputs[name].copy() for name in actual],
    }


def cases() -> list[dict]:
    return [_render(language, split, plan)
            for language in _EXTENSIONS
            for split, plans in _PLANS.items()
            for plan in plans]
