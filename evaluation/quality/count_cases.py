"""Written arity of ordinary classroom functions. Never execute these sources."""

# formal declaration inside parentheses, argument list, expected relation
_PARTS = {
    "calibration": (
        ("int x", "k", "equal"),
        ("int x, int y", "k, 4", "equal"),
        ("int a, int b, int c", "1, 2, k", "equal"),
        ("void", "", "equal"),
        ("int x", "", "fewer"),
        ("int x, int y", "4", "fewer"),
        ("int x", "k, 5", "more"),
        ("void", "k", "more"),
        ("int x, ...", "k, 3", "unknown"),
        ("int *x", "k", "unknown"),
    ),
    "heldout": (
        ("int u, int v", "k + 2, (k)", "equal"),
        ("int n", "3 + k", "equal"),
        ("int w, int x, int y, int z", "k, 3, 5, 8", "equal"),
        ("int row, int col, int hue", "(k), k - 1, 3", "equal"),
        ("int r, int s, int t", "k", "fewer"),
        ("int u, int v, int w, int q", "k, k, 7", "fewer"),
        ("int a, int b", "k, 4, k + 9", "more"),
        ("int q", "k, k, 3, 5", "more"),
        ("int items[2]", "k", "unknown"),
        ("int u", "other(k)", "unknown"),
    ),
}


def cases():
    rows = []
    for lang in ("c", "cpp"):
        for split, group in _PARTS.items():
            for i, (params, actual, label) in enumerate(group):
                name = "sketch" if split == "calibration" else "stamp"
                prefix = "static " if lang == "cpp" else ""
                call = f"{name}({actual})"
                code = (f"// 小画布\n{prefix}void {name}({params}) {{}}\n"
                        f"void render(int k) {{ {call}; }}\n")
                start = code.encode().rindex(call.encode())
                key = f"{lang}-{split}-{i}"
                target = code.encode().index(name.encode())
                formal_count = 0 if params == "void" else 1 + params.count(",")
                actual_count = 0 if not actual else 1 + actual.count(",")
                rows.append(dict(id=key, file=f"paper.{lang}", language=lang,
                                 source=code, split=split, expected=label,
                                 group="protection" if label == "unknown" else "regular",
                                 start=start, end=start + len(call.encode()), arguments=actual_count,
                                 target=[target, target + len(name)], parameters=formal_count))
    return rows
