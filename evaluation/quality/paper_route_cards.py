"""Hand-labelled paper craft calls. Each digit belongs to one complete row.

Only the selected output carrying x counts, even when x also decorates
another column. A question mark leaves the whole exercise unresolved.
"""


DECK = {
    "folio": (313, ((0, "eq", "folio"), (1, "eq", "plain")), 4, {
        "calibration": (
            # Both rows match the paper choice. Only the first sends x.
            ("foldedleaf", "10", (
                ("folio", "plain", "x", "leaf"),
                ("folio", "plain", "y", "leaf"),
            )),
            ("ivoryfold", "01", (
                ("folio", "lined", "x", "y"),
                ("folio", "plain", "x", "ivory"),
            )),
            # The matching row has x in the decoration column only.
            ("silkedge", "00", (
                ("sheet", "plain", "x", "silk"),
                ("folio", "plain", "y", "x"),
            )),
            ("oatpage", "000", (
                ("folio", "plain", "y", "oat"),
                ("folio", "dotted", "x", "oat"),
                ("book", "plain", "x", "oat"),
            )),
            ("mistfold", "?", (
                ("?", "plain", "x", "mist"),
                ("folio", "plain", "y", "mist"),
            )),
            ("cloudpage", "?", (
                ("folio", "lined", "y", "cloud"),
                ("folio", "?", "x", "cloud"),
            )),
        ),
        "heldout": (
            ("triplepleat", "101", (
                ("folio", "plain", "x", "y"),
                ("folio", "plain", "y", "x"),
                ("folio", "plain", "x", "petal"),
            )),
            # A longer name beginning with folio fails exact equality.
            ("narrowspine", "001", (
                ("foliobox", "plain", "x", "reed"),
                ("folio", "plain", "reed", "x"),
                ("folio", "plain", "x", "y"),
            )),
            ("wovenrim", "000", (
                ("folio", "plainweave", "x", "y"),
                ("folio", "plain", "y", "weave"),
                ("artfolio", "plain", "x", "weave"),
            )),
            ("turnedcorner", "000", (
                ("plain", "folio", "x", "corner"),
                ("folio", "plain", "corner", "x"),
                ("folio", "plain", "y", "corner"),
            )),
            ("veiledsheet", "?", (
                ("folio", "plain", "y", "veil"),
                ("folio", "inked", "x", "veil"),
                ("?", "plain", "x", "veil"),
            )),
            ("hiddencrease", "?", (
                ("folio", "?", "x", "y"),
                ("paper", "plain", "x", "crease"),
                ("folio", "plain", "y", "crease"),
            )),
        ),
    }),
    "label": (317, ((0, "starts", "label"), (3, "eq", "shown")), 2, {
        "calibration": (
            # Both the bare prefix and a longer strip name are accepted.
            ("goldstrip", "01", (
                ("label", "y", "gold", "shown"),
                ("labelgold", "x", "gold", "shown"),
            )),
            ("paperstar", "10", (
                ("label", "x", "y", "shown"),
                ("labelstar", "x", "star", "folded"),
            )),
            # A label inside a longer word is not at the start.
            ("roseband", "00", (
                ("roselabel", "x", "rose", "shown"),
                ("labelrose", "y", "x", "shown"),
            )),
            ("blueband", "000", (
                ("labelblue", "y", "blue", "shown"),
                ("labelblue", "x", "blue", "covered"),
                ("band", "x", "blue", "shown"),
            )),
            ("softstrip", "?", (
                ("?", "x", "soft", "shown"),
                ("label", "y", "soft", "shown"),
            )),
            ("paleleaf", "?", (
                ("label", "y", "pale", "folded"),
                ("labelleaf", "x", "pale", "?"),
            )),
        ),
        "heldout": (
            ("ribbonfan", "110", (
                ("labelfan", "x", "fan", "shown"),
                ("label", "x", "y", "shown"),
                ("fanlabel", "x", "fan", "shown"),
            )),
            ("silverwing", "010", (
                ("labelwing", "y", "x", "shown"),
                ("labelsilver", "x", "wing", "shown"),
                ("labelsilver", "x", "wing", "shownfold"),
            )),
            # Neither failing row can borrow the other row's matching field.
            ("foldedbow", "000", (
                ("labelbow", "x", "bow", "hidden"),
                ("bowlabel", "x", "bow", "shown"),
                ("labelbow", "y", "x", "shown"),
            )),
            ("cutpetal", "000", (
                ("label", "petal", "x", "shown"),
                ("labelpetal", "y", "petal", "shown"),
                ("labelpetal", "x", "y", "unshown"),
            )),
            ("losttint", "?", (
                ("labeltint", "y", "tint", "shown"),
                ("?", "x", "tint", "shown"),
                ("tintlabel", "x", "y", "shown"),
            )),
            ("faintdot", "?", (
                ("labeldot", "x", "dot", "?"),
                ("labeldot", "y", "x", "shown"),
                ("label", "x", "dot", "folded"),
            )),
        ),
    }),
}
