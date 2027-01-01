"""Inert color lessons with a separate permission set for each display position."""

from .entry_slots_cases import _Drawing, _EXTENSIONS, _render


_LESSONS = {
    "gallery": ("hangTriptych", (1, 2, 4), (3, 6, 5)),
    "board": ("shareBoard", (7, 5, 4), (7, 5, 4)),
    "trace": ("paintNote", (0, 1, 6), (0, 1, 6)),
}

_CALIBRATION = {
    "gallery": (
        _Drawing("left-overlap", "present", (3, 2, 4), "x + y, y, z"),
        _Drawing("center-glaze", "present", (1, 6, 4), "x, glaze, z",
                 (("base", "y"), ("glaze", "base + z"))),
        _Drawing("three-studies", "absent", (1, 2, 4), "x, y, z"),
        _Drawing("plain-center", "absent", (1, 0, 4), "rim, 3, z", (("rim", "x + 2"),)),
        _Drawing("borrowed-panel", "unknown", None, "wash(y), y, z"),
        _Drawing("unsigned-study", "unknown", None, "x, z, z", route="missing"),
    ),
    "board": (
        _Drawing("public-stripe", "present", (1, 4, 2), "x, z, y"),
        _Drawing("workshop-tint", "present", (4, 3, 4), "z, stripe, z",
                 (("stripe", "x + y"),)),
        _Drawing("studio-blend", "absent", (7, 5, 4), "mix, x + z, z",
                 (("pair", "x + y"), ("mix", "pair + z"))),
        _Drawing("public-dot", "absent", (2, 1, 0), "y, x, 6"),
        _Drawing("loaned-stripe", "unknown", None, "x, stripe(y), z"),
        _Drawing("unsigned-board", "unknown", None, "y, x, z", route="missing"),
    ),
    "trace": (
        _Drawing("numbered-guide", "present", (4, 1, 2), "z, x, y"),
        _Drawing("extra-pigment", "present", (0, 5, 6), "1, mark, y + z",
                 (("mark", "x + z"),)),
        _Drawing("line-guide", "absent", (0, 1, 2), "4, x, y"),
        _Drawing("paired-guide", "absent", (0, 0, 6), "2, 0, pair", (("pair", "y + z"),)),
        _Drawing("borrowed-guide", "unknown", None, "stamp(x), x, z"),
        _Drawing("unsigned-note", "unknown", None, "0, x, y + z", route="missing"),
    ),
}

_HELDOUT = {
    "gallery": (
        _Drawing("right-glaze", "present", (1, 2, 5), "x, y, shade(z, x)", helper="a + b"),
        _Drawing("shifted-panels", "present", (2, 4, 1), "u, v, w", route="two"),
        _Drawing("selected-study", "absent", (1, 2, 4), "shade(y, x), y, z", helper="b"),
        _Drawing("aligned-panels", "absent", (1, 2, 4), "v, w, u", route="one"),
        _Drawing("unlisted-glaze", "unknown", None, "x, y, edge", (("edge", "glaze(x)"),)),
        _Drawing("neighbor-study", "unknown", None, "v, w, u + v", route="other"),
    ),
    "board": (
        _Drawing("shared-stencil", "present", (2, 1, 5), "y, x, shade(x, z)", helper="a + b"),
        _Drawing("turned-stencil", "present", (4, 2, 4), "u, w, u", route="one"),
        _Drawing("selected-stripe", "absent", (3, 4, 4), "x + y, z, shade(z, x)", helper="a"),
        _Drawing("framed-board", "absent", (2, 5, 4), "u, v + w, v", route="two"),
        _Drawing("unlisted-stencil", "unknown", None, "y, x, edge", (("edge", "stencil(z)"),)),
        _Drawing("neighbor-board", "unknown", None, "v, u, w + 3", route="other"),
    ),
    "trace": (
        _Drawing("extra-mark", "present", (0, 1, 3), "6, x, shade(y, x)", helper="a + b"),
        _Drawing("rotated-guide", "present", (2, 1, 4), "u, w, v", route="two"),
        _Drawing("selected-mark", "absent", (0, 1, 4), "5, shade(z, x), z", helper="b"),
        _Drawing("folded-guide", "absent", (0, 1, 6), "3, v, u + w", route="one"),
        _Drawing("unlisted-mark", "unknown", None, "2, ink, y", (("ink", "mark(z)"),)),
        _Drawing("neighbor-note", "unknown", None, "1, v, u + w", route="other"),
    ),
}


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
            for model, drawings in models.items():
                destination, allow, baseline = _LESSONS[model]
                for drawing in drawings:
                    source, start, end = _render(lang, destination, drawing)
                    deps = drawing.dependencies
                    rows.append({
                        "id": f"{lang}-{split}-{model}-{drawing.family}",
                        "language": lang, "file": f"Sketch.{ext}", "source": source,
                        "model": model, "split": split, "family": drawing.family,
                        "entry": "sketch", "allow": list(allow), "baseline": list(baseline),
                        "start": start, "end": end,
                        "group": "protection" if drawing.expected == "unknown" else "regular",
                        "expected": drawing.expected,
                        "dependencies": None if deps is None else list(deps),
                    })
    return rows
