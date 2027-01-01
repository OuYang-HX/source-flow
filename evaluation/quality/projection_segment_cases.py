"""Inert studio SQL, hand-labelled by output segment and physical source.

A physical star represents an unknown-width segment. A scalar subquery is
assumed to return at most one row. No table is created, read or modified.
"""

from copy import deepcopy


def _named(label, *sources):
    return {"kind": "named", "label": label, "sources": [list(pair) for pair in sources]}


def _expr(label, *sources):
    return {"kind": "expression", "label": label, "sources": [list(pair) for pair in sources]}


def _star(table):
    return {"kind": "wildcard", "label": "*", "sources": [[table, "*"]]}


# Each tuple supplies the card name, statement, ordered output segments and target.
_CALIBRATION = (
    ("wash", "SELECT * FROM washes",
     [_star("washes")], None),
    ("tool", "SELECT b.* FROM brushes AS b",
     [_star("brushes")], None),
    ("two-trays", "SELECT * FROM pigments AS p, trays AS t",
     [_star("pigments"), _star("trays")], None),
    ("one-tray", "SELECT t.*, p.hue FROM pigments AS p, trays AS t",
     [_star("trays"), _named("hue", ("pigments", "hue"))], None),
    ("edging", "SELECT s.rim AS border, s.*, s.tone + 2 FROM studio.sheets AS s",
     [_named("border", ("studio.sheets", "rim")), _star("studio.sheets"),
      _expr("s.tone + 2", ("studio.sheets", "tone"))], None),
    ("paired-colors", "SELECT p.red + p.blue, p.red - p.blue AS tint FROM paints AS p",
     [_expr("p.red + p.blue", ("paints", "red"), ("paints", "blue")),
      _named("tint", ("paints", "red"), ("paints", "blue"))], None),
    ("shade", "SELECT CASE WHEN lit THEN gold ELSE grey END FROM swatches",
     [_expr("CASE WHEN lit THEN gold ELSE grey END", ("swatches", "lit"),
            ("swatches", "gold"), ("swatches", "grey"))], None),
    ("mount", "SELECT * FROM (SELECT edge AS rim, shade FROM tiles) AS panel",
     [_named("rim", ("tiles", "edge")), _named("shade", ("tiles", "shade"))], None),
    ("paper", "SELECT panel.* FROM (SELECT * FROM papers) AS panel",
     [_star("papers")], None),
    ("stripe", "SELECT panel.* FROM (SELECT hue AS stripe, p.* FROM paints AS p) AS panel",
     [_named("stripe", ("paints", "hue")), _star("paints")], None),
    ("small-note", "SELECT hue, (SELECT s.width FROM strokes AS s) AS thick FROM inks",
     [_named("hue", ("inks", "hue")), _named("thick", ("strokes", "width"))], None),
    ("copy-strip", "INSERT INTO sketch (band, tint) SELECT span + 1, ink AS hue FROM strips",
     [_named("band", ("strips", "span")), _named("tint", ("strips", "ink"))], "sketch"),
    ("paper-copy", "CREATE TABLE sketch AS SELECT p.*, p.wash AS tint FROM paper AS p",
     [_star("paper"), _named("tint", ("paper", "wash"))], "sketch"),
    ("empty-wall", "SELECT *", None, None),
    ("shared-name", "SELECT p.* FROM paper AS p, pencils AS p", None, None),
    ("unbound-shade", "SELECT shade FROM brushes AS b, paints AS p", None, None),
    ("extra-note", "SELECT (SELECT hue, tone FROM pigments) AS sample FROM paper", None, None),
    ("narrow-slot", "INSERT INTO panels (hue) SELECT * FROM swatches", None, "panels"),
    ("unmeasured-pair", "SELECT * FROM pads UNION ALL SELECT * FROM sheets", None, None),
)

_HELDOUT = (
    ("archive", "SELECT c.* FROM attic.canvases AS c",
     [_star("attic.canvases")], None),
    ("reversed-racks", "SELECT r.*, p.* FROM pencil AS p, rack AS r",
     [_star("rack"), _star("pencil")], None),
    ("selected-rack", "SELECT p.width AS span, r.* FROM papers AS p, studio.racks AS r",
     [_named("span", ("papers", "width")), _star("studio.racks")], None),
    ("stacked-sheets", "SELECT * FROM (SELECT p.* FROM (SELECT * FROM studio.pages) AS p) AS stack",
     [_star("studio.pages")], None),
    ("two-panes", "SELECT * FROM (SELECT ink, border AS rim FROM panels) AS p, frames AS f",
     [_named("ink", ("panels", "ink")), _named("rim", ("panels", "border")), _star("frames")], None),
    ("layered-wash", "SELECT q.*, s.dot AS mark FROM "
     "(SELECT p.*, p.red + p.blue AS mix FROM palette AS p) AS q, stars AS s",
     [_star("palette"), _named("mix", ("palette", "red"), ("palette", "blue")),
      _named("mark", ("stars", "dot"))], None),
    ("ink-span", "SELECT a.tip * 2 + b.base FROM nibs AS a, inks AS b",
     [_expr("a.tip * 2 + b.base", ("nibs", "tip"), ("inks", "base"))], None),
    ("edge-choice", "SELECT CASE WHEN p.wet THEN p.edge ELSE p.base END AS band, p.* FROM pages AS p",
     [_named("band", ("pages", "wet"), ("pages", "edge"), ("pages", "base")),
      _star("pages")], None),
    ("trim-size", "SELECT f.rim + (SELECT b.width FROM bands AS b) AS span FROM frames AS f",
     [_named("span", ("frames", "rim"), ("bands", "width"))], None),
    ("sample-paper", "SELECT (SELECT p.tone FROM palette AS p) AS swatch, p.* FROM paper AS p",
     [_named("swatch", ("palette", "tone")), _star("paper")], None),
    ("boxed-sheet", "INSERT INTO gallery.sketch (mark, edge) SELECT q.* FROM "
     "(SELECT dot AS spot, rim + 1 AS outline FROM tiles) AS q",
     [_named("mark", ("tiles", "dot")), _named("edge", ("tiles", "rim"))], "gallery.sketch"),
    ("archive-sheet", "CREATE TABLE gallery.border AS SELECT a.hue, a.width + 3 FROM attic.ribbons AS a",
     [_named("hue", ("attic.ribbons", "hue")), _expr("a.width + 3", ("attic.ribbons", "width"))],
     "gallery.border"),
    ("copy-panels", "CREATE TABLE prints AS SELECT * FROM "
     "(SELECT red AS warm, blue AS cool FROM inks) AS panel",
     [_named("warm", ("inks", "red")), _named("cool", ("inks", "blue"))], "prints"),
    ("unmeasured-name", "SELECT q.mark FROM (SELECT p.*, p.dot AS mark FROM dots AS p) AS q",
     None, None),
    ("unmeasured-slot", "INSERT INTO archive (rim, tile) SELECT s.edge, s.* FROM sheets AS s",
     None, "archive"),
    ("unmeasured-union", "SELECT p.* FROM paper AS p UNION SELECT edge, tone FROM tiles", None, None),
    ("lost-board", "SELECT g.* FROM frames AS f", None, None),
    ("ambiguous-board", "SELECT hue + 1 AS tint FROM inks AS i, jars AS j", None, None),
    ("wide-swatch", "SELECT (SELECT b.* FROM blocks AS b) AS tile FROM frames", None, None),
)


def cases() -> list[dict]:
    return [
        {"id": f"projection-segment-{split}-{family}", "split": split, "source": source,
         "outputs": deepcopy(outputs), "target": target}
        for split, group in (("calibration", _CALIBRATION), ("heldout", _HELDOUT))
        for family, source, outputs, target in group
    ]
