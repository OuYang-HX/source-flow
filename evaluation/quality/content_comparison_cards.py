"""Title, inequality flag, local assignments, hand-labelled identity and contents.

Lists allocate fresh palettes. Names within them refer to existing strips.
The two equality labels are independent of the spelling of the comparison.
"""


def cards():
    return {
        "calibration": [
            ("matching-pair", False, (("a", [1, 2]), ("b", [1, 2])), (False, True)),
            ("single-chip", True, (("a", [3]), ("b", [3])), (False, True)),
            ("retouch-end", True, (("a", [2, 5]), ("b", [2, 4]), ("b[1]", 5)), (False, True)),
            ("fresh-strip", False, (("a", [6, 2]), ("b", "a"), ("b", [6, 2])), (False, True)),
            ("same-strip", True, (("a", [3, 8]), ("b", "a")), (True, True)),
            ("reverse-strip", False, (("a", [2, 4]), ("b", [4, 2])), (False, False)),
            ("longer-strip", True, (("a", [1, 2]), ("b", [1, 2, 3])), (False, False)),
            ("shared-change", False, (("a", [5, 3]), ("b", "a"), ("a[0]", 7)), (True, True)),
            ("cloud-end", False, (("a", [1, 2]), ("b", [1, 2]), ("a[1]", "mist()")), None),
            ("hidden-chip", True, (("a", [4]), ("b", [5]), ("b[0]", "wash()")), None),
        ],
        "heldout": [
            ("separate-pages", True, (("u", [2, 6]), ("v", [2, 6]),
                                      ("a", ["u"]), ("b", ["v"])), (False, True)),
            ("common-insert", False, (("u", [7]), ("a", ["u"]), ("b", ["u"]),
                                       ("u[0]", 3)), (False, True)),
            ("repeat-pattern", False, (("u", [5]), ("v", [5]), ("a", ["u", "u"]),
                                        ("b", ["v", "u"])), (False, True)),
            ("repaint-page", True, (("u", [2, 4]), ("v", [2, 1]), ("a", ["u"]), ("b", ["v"]),
                                     ("w", "b[0]"), ("w[1]", 4)), (False, True)),
            ("reorder-pages", False, (("u", [2]), ("v", [3]), ("a", ["u", "v"]),
                                       ("b", ["v", "u"])), (False, False)),
            ("same-insert", True, (("u", [6]), ("v", ["u", "u"]), ("a", "v[0]"),
                                   ("b", "v[1]")), (True, True)),
            ("replace-page", True, (("u", [1]), ("v", [3]), ("a", ["u"]), ("b", ["u"]),
                                     ("b[0]", "v")), (False, False)),
            ("shared-book", False, (("u", [4]), ("v", [5]), ("a", ["u"]), ("b", "a"),
                                     ("a[0]", "v")), (True, True)),
            ("blur-page", False, (("u", [4]), ("v", [5]), ("a", ["u"]), ("b", ["v"]),
                                   ("v[0]", "glaze()")), None),
            ("fog-alias", True, (("a", [2, 3]), ("b", [2, 3]), ("u", "a"),
                                 ("u[0]", "tint()")), None),
        ],
    }
