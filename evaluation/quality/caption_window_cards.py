"""Drawing titles with hand counts in code points, UTF-16 units and UTF-8 bytes.

Rows give a name, original, retained prefix, spelling and three length pairs.
None denotes a title or length supplied by an opaque transformation.
"""


def cards():
    return {
        "calibration": [
            ("bell-panel", "bell", "be", "direct", ((4, 2), (4, 2), (4, 2))),
            ("blue-ink", "青墨", "青", "direct", ((2, 1), (2, 1), (6, 3))),
            ("rose-panel", "rose", "rose", "direct", ((4, 4), (4, 4), (4, 4))),
            ("accent-mark", "é", "é", "direct", ((1, 1), (1, 1), (2, 2))),
            ("tinted-title", "ink", None, "opaque-text", None),
        ],
        "heldout": [
            ("sky-palette", "🎨sky", "🎨", "copy", ((4, 1), (5, 2), (7, 4))),
            ("blank-border", "blue", "", "length", ((4, 0), (4, 0), (4, 0))),
            ("stone-brush", "石🖌", "石🖌", "copy-length", ((2, 2), (3, 3), (7, 7))),
            ("watercolor", "水彩画", "水彩画", "length", ((3, 3), (3, 3), (9, 9))),
            ("soft-border", "chalk", None, "opaque-length", None),
        ],
    }
