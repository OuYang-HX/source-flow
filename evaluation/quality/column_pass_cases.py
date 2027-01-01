"""Hand-labelled PostgreSQL drawing lessons. The SELECT text is never executed."""

from typing import NamedTuple


_MASKS = {"card": (1, 5), "journal": (6, 2), "redact": (1, 1)}
_SOURCE = "paints AS swatch(x, y, z)"
_WITH = "WITH swatch(x, y, z) AS (SELECT a, b, c FROM paints)"


class _Drawing(NamedTuple):
    family: str
    expected: str
    deps: tuple[int, ...] | None
    statement: str


_CALIBRATION = {
    "card": (
        _Drawing("outer-panels", "present", (1, 4), f"SELECT x, y, z FROM {_SOURCE}"),
        _Drawing("border-mix", "present", (6, 3),
                 f"{_WITH}\nSELECT y + z, 4, x + y FROM swatch"),
        _Drawing("private-center", "absent", (2, 4), f"SELECT y, x, z FROM {_SOURCE}"),
        _Drawing("plain-corner", "absent", (0, 6),
                 f"{_WITH}\nSELECT 8, x + y, z - y FROM swatch"),
        _Drawing("opaque-border", "unknown", None, f"SELECT dye(x), y, z FROM {_SOURCE}"),
        _Drawing("opaque-corner", "unknown", None,
                 f"{_WITH}\nSELECT 2, x, foldink(y, z) FROM swatch"),
    ),
    "journal": (
        _Drawing("middle-note", "present", (2,),
                 f"SELECT 1, swatch.y AS note, 3 FROM {_SOURCE}"),
        _Drawing("mixed-note", "present", (5,),
                 f"{_WITH}\nSELECT y, (x + z) * 2 AS note, x FROM swatch"),
        _Drawing("fixed-note", "absent", (0,), f"SELECT y, 7 AS note, z FROM {_SOURCE}"),
        _Drawing("scaled-note", "absent", (1,),
                 f"{_WITH}\nSELECT z, x * 3 AS note, y + z FROM swatch"),
        _Drawing("opaque-note", "unknown", None, f"SELECT x, tint(y + z), 0 FROM {_SOURCE}"),
        _Drawing("opaque-line", "unknown", None,
                 f"{_WITH}\nSELECT 3, x + ink(y), z FROM swatch"),
    ),
    "redact": (
        _Drawing("unchanged", "present", (1,), f"SELECT swatch.x AS color FROM {_SOURCE}"),
        _Drawing("cancelled", "present", (3,), f"{_WITH}\nSELECT (x - x) + y FROM swatch"),
        _Drawing("blank", "absent", (0,), f"SELECT 0 AS color FROM {_SOURCE}"),
        _Drawing("public-blend", "absent", (6,), f"{_WITH}\nSELECT y * 2 + z FROM swatch"),
        _Drawing("opaque-eraser", "unknown", None, f"SELECT erase(x) FROM {_SOURCE}"),
        _Drawing("opaque-palette", "unknown", None,
                 f"{_WITH}\nSELECT maskink(x + z) FROM swatch"),
    ),
}

_HELDOUT = {
    "card": (
        _Drawing("rotated-panels", "present", (4, 3),
                 f"{_WITH},\nframe(l, m, r) AS (SELECT z, y, x + y FROM swatch)\n"
                 "SELECT frame.l, m, frame.r FROM frame"),
        _Drawing("paired-trims", "present", (5, 7),
                 "SELECT u, v, u + v FROM "
                 f"(SELECT x + z, y FROM {_SOURCE}) AS trimcard(u, v)"),
        _Drawing("turned-center", "absent", (4, 2),
                 f"{_WITH},\nframe AS (SELECT x AS mid, y AS rim, z AS base FROM swatch)\n"
                 "SELECT base, mid, rim FROM frame"),
        _Drawing("split-border", "absent", (6, 0),
                 f"SELECT p + q, r, 2 FROM (SELECT y, z, x FROM {_SOURCE}) AS panel(p, q, r)"),
        _Drawing("unlisted-trim", "unknown", None,
                 f"{_WITH},\nframe AS (SELECT shade(z) AS rim, x, y FROM swatch)\n"
                 "SELECT y, x, rim FROM frame"),
        _Drawing("duplicate-rim", "unknown", None,
                 f"SELECT rim, z, 4 FROM (SELECT x AS rim, y AS rim, z FROM {_SOURCE}) AS panel"),
    ),
    "journal": (
        _Drawing("layered-note", "present", (7,),
                 f"{_WITH},\nbase(p, q) AS (SELECT x + z, y FROM swatch),\n"
                 "page AS (SELECT p - q AS note FROM base)\nSELECT 1, note, 2 FROM page"),
        _Drawing("renamed-note", "present", (4,),
                 f"SELECT x, page.y, z FROM (SELECT y, z, x FROM {_SOURCE}) AS page(x, y, z)"),
        _Drawing("side-notes", "absent", (1,),
                 f"{_WITH},\npage AS (SELECT y + z AS margin, x AS note FROM swatch)\n"
                 "SELECT margin, note + 2, margin FROM page"),
        _Drawing("empty-note", "absent", (0,),
                 f"SELECT p, q, r FROM (SELECT y, 9, z FROM {_SOURCE}) AS page(p, q, r)"),
        _Drawing("unlisted-note", "unknown", None,
                 f"{_WITH}\nSELECT x, stamp(z), y FROM swatch"),
        _Drawing("duplicate-note", "unknown", None,
                 f"SELECT 1, note, 2 FROM (SELECT y AS note, x AS note FROM {_SOURCE}) AS page"),
    ),
    "redact": (
        _Drawing("restored-color", "present", (5,),
                 f"{_WITH},\nwash AS (SELECT z AS base, x AS saved FROM swatch)\n"
                 "SELECT base + saved FROM wash"),
        _Drawing("zero-factor", "present", (1,),
                 f"SELECT color * 0 FROM (SELECT x AS color FROM {_SOURCE}) AS wash"),
        _Drawing("replaced-color", "absent", (4,),
                 f"{_WITH},\nwash(x, y) AS (SELECT z, x FROM swatch)\nSELECT wash.x FROM wash"),
        _Drawing("second-wash", "absent", (2,),
                 f"{_WITH},\nwash(p, q) AS (SELECT x, y FROM swatch),\n"
                 "finish AS (SELECT q AS color FROM wash)\nSELECT color FROM finish"),
        _Drawing("unlisted-wash", "unknown", None,
                 f"SELECT color FROM (SELECT blend(x, y) AS color FROM {_SOURCE}) AS wash"),
        _Drawing("duplicate-color", "unknown", None,
                 f"{_WITH},\nwash AS (SELECT x AS color, z AS color FROM swatch)\n"
                 "SELECT color FROM wash"),
    ),
}


def cases() -> list[dict]:
    rows = []
    prefix = "-- 绘画课 · 色样\n"
    start = len(prefix.encode())
    for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, drawings in models.items():
            inputs, outputs = _MASKS[model]
            for drawing in drawings:
                rows.append({
                    "id": f"sql-{split}-{model}-{drawing.family}",
                    "language": "sql", "file": "Sketch.sql",
                    "source": prefix + drawing.statement + ";\n-- 结束\n",
                    "model": model, "split": split, "family": drawing.family,
                    "entry": "swatch", "inputMask": inputs, "outputMask": outputs,
                    "start": start, "end": start + len(drawing.statement.encode()),
                    "group": "protection" if drawing.expected == "unknown" else "regular",
                    "expected": drawing.expected,
                    "dependencies": None if drawing.deps is None else list(drawing.deps),
                })
    return rows
