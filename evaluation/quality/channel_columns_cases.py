"""Hand-labelled PostgreSQL drawing cards. The statements are inert text."""

from .channel_map_cases import _LESSONS
from .column_pass_cases import _Drawing, _SOURCE, _WITH


_CALIBRATION = {
    "gallery": (
        _Drawing("left-haze", "present", (3, 2, 4),
                 f"SELECT x + y, y, z * 2 FROM {_SOURCE}"),
        _Drawing("center-haze", "present", (1, 6, 4),
                 f"{_WITH}\nSELECT x, y - z, z FROM swatch"),
        _Drawing("three-lines", "absent", (1, 2, 4),
                 f"SELECT x * 2, y + 1, z FROM {_SOURCE}"),
        _Drawing("blank-wing", "absent", (0, 2, 4),
                 f"{_WITH}\nSELECT 5, y, z + 1 FROM swatch"),
        _Drawing("unknown-wing", "unknown", None,
                 f"SELECT soften(x), y + 2, z FROM {_SOURCE}"),
        _Drawing("unknown-center", "unknown", None,
                 f"{_WITH}\nSELECT x, washink(y, z), 3 FROM swatch"),
    ),
    "board": (
        _Drawing("outside-band", "present", (7, 1, 6),
                 f"SELECT x + y + z, x, y + z FROM {_SOURCE}"),
        _Drawing("inside-band", "present", (4, 2, 4),
                 f"{_WITH}\nSELECT z, y * 3, z FROM swatch"),
        _Drawing("studio-band", "absent", (3, 5, 4),
                 f"SELECT x - y, x + z, z FROM {_SOURCE}"),
        _Drawing("clear-band", "absent", (2, 4, 0),
                 f"{_WITH}\nSELECT y + 4, z, 6 FROM swatch"),
        _Drawing("unknown-stripe", "unknown", None,
                 f"SELECT y, stripe(x), z + 1 FROM {_SOURCE}"),
        _Drawing("unknown-edging", "unknown", None,
                 f"{_WITH}\nSELECT x, z, edging(y) FROM swatch"),
    ),
    "trace": (
        _Drawing("tinted-number", "present", (1, 1, 6),
                 f"SELECT x + 3, x, y + z FROM {_SOURCE}"),
        _Drawing("mixed-base", "present", (0, 5, 2),
                 f"{_WITH}\nSELECT 4, x + z, y FROM swatch"),
        _Drawing("fixed-number", "absent", (0, 1, 6),
                 f"SELECT 8, x * 2, y - z FROM {_SOURCE}"),
        _Drawing("blank-base", "absent", (0, 0, 4),
                 f"{_WITH}\nSELECT 2, 0, z * 2 FROM swatch"),
        _Drawing("unknown-number", "unknown", None,
                 f"SELECT dotmark(z), x, y FROM {_SOURCE}"),
        _Drawing("unknown-base", "unknown", None,
                 f"{_WITH}\nSELECT 7, brushink(x), z FROM swatch"),
    ),
}

_HELDOUT = {
    "gallery": (
        _Drawing("turned-wings", "present", (2, 4, 1),
                 f"SELECT p, q, r FROM (SELECT y, z, x FROM {_SOURCE}) AS wings(p, q, r)"),
        _Drawing("right-haze", "present", (1, 2, 5),
                 f"{_WITH}\nSELECT g.x, g.y, g.z + g.x FROM swatch AS g"),
        _Drawing("aligned-wings", "absent", (1, 2, 4),
                 f"{_WITH},\nwings(p, q, r) AS (SELECT z, x, y FROM swatch)\n"
                 "SELECT q, r, p FROM wings"),
        _Drawing("quiet-center", "absent", (1, 0, 4),
                 "SELECT ink, 4, rim FROM "
                 f"(SELECT z AS rim, x AS ink, y AS tint FROM {_SOURCE}) AS wings"),
        _Drawing("unknown-frame", "unknown", None,
                 f"{_WITH}\nSELECT g.x, g.y, glaze(g.z) FROM swatch AS g"),
        _Drawing("two-wings", "unknown", None,
                 f"SELECT wing, 2, z FROM (SELECT x AS wing, y AS wing, z FROM {_SOURCE}) AS g"),
    ),
    "board": (
        _Drawing("turned-boards", "present", (2, 4, 1),
                 f"{_WITH},\nboards(x, y, z) AS (SELECT y, z, x FROM swatch)\n"
                 "SELECT x, y, z FROM boards"),
        _Drawing("mixed-workshop", "present", (4, 3, 4),
                 f"SELECT p, q + r, p FROM (SELECT z, y, x FROM {_SOURCE}) AS boards(p, q, r)"),
        _Drawing("three-studio-colors", "absent", (7, 5, 4),
                 f"{_WITH}\nSELECT b.z + b.y + b.x, b.z - b.x, b.z FROM swatch AS b"),
        _Drawing("aligned-boards", "absent", (2, 1, 4),
                 f"SELECT r, p, q FROM (SELECT x, z, y FROM {_SOURCE}) AS boards(p, q, r)"),
        _Drawing("unknown-board", "unknown", None,
                 f"{_WITH},\nboards AS (SELECT x, y, stripeink(z) AS rim FROM swatch)\n"
                 "SELECT y, x, rim FROM boards"),
        _Drawing("two-stripes", "unknown", None,
                 f"SELECT z, band, z FROM (SELECT x AS band, y AS band, z FROM {_SOURCE}) AS b"),
    ),
    "trace": (
        _Drawing("reordered-mark", "present", (0, 1, 3),
                 f"{_WITH},\nmarks(p, q, r) AS (SELECT y, z, x FROM swatch)\n"
                 "SELECT 6, r, p + r FROM marks"),
        _Drawing("borrowed-number", "present", (4, 1, 2),
                 f"SELECT r, q, p FROM (SELECT y, x, z FROM {_SOURCE}) AS marks(p, q, r)"),
        _Drawing("aligned-mark", "absent", (0, 1, 6),
                 f"SELECT 1, q, p + r FROM (SELECT z, x, y FROM {_SOURCE}) AS marks(p, q, r)"),
        _Drawing("single-ink", "absent", (0, 1, 2),
                 f"{_WITH}\nSELECT 5, t.x + 1, t.y FROM swatch AS t"),
        _Drawing("unknown-mark", "unknown", None,
                 f"SELECT 1, ink, y FROM (SELECT stampink(x) AS ink, y, z FROM {_SOURCE}) AS t"),
        _Drawing("two-marks", "unknown", None,
                 f"{_WITH},\nmarks AS (SELECT x, y AS mark, z AS mark FROM swatch)\n"
                 "SELECT 2, x, mark FROM marks"),
    ),
}


def cases() -> list[dict]:
    rows = []
    prefix = "-- 绘画课 · 三栏色样\n"
    start = len(prefix.encode())
    for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, drawings in models.items():
            _, allow, baseline = _LESSONS[model]
            for drawing in drawings:
                rows.append({
                    "id": f"sql-{split}-{model}-{drawing.family}",
                    "language": "sql", "file": "Sketch.sql",
                    "source": prefix + drawing.statement + ";\n-- 结束\n",
                    "model": model, "split": split, "family": drawing.family,
                    "entry": "swatch", "allow": list(allow), "baseline": list(baseline),
                    "start": start, "end": start + len(drawing.statement.encode()),
                    "group": "protection" if drawing.expected == "unknown" else "regular",
                    "expected": drawing.expected,
                    "dependencies": None if drawing.deps is None else list(drawing.deps),
                })
    return rows
