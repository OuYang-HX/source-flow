"""Hand-traced kite ribbons. Each digit describes one complete call in order."""


DECK = {
    "relay": (319, ((1, "ends", "air"), (2, "eq", "open")), 9, {
        "calibration": (
            # Either outside ribbon can carry x through the open air.
            ("red-sail", "10", (
                ("x", "air", "open", "red"),
                ("y", "air", "open", "blue"),
            )),
            ("blue-tail", "01", (
                ("y", "airflow", "open", "x"),
                ("blue", "midair", "open", "x"),
            )),
            # A leading air is insufficient. The matching row carries y.
            ("bent-spar", "00", (
                ("x", "airfoil", "open", "reed"),
                ("reed", "air", "open", "y"),
            )),
            ("tied-bow", "000", (
                ("y", "fair", "open", "bow"),
                ("bow", "air", "opened", "x"),
                ("x", "wind", "open", "bow"),
            )),
            ("pale-wing", "?", (
                ("x", "?", "open", "gold"),
                ("gold", "air", "open", "y"),
            )),
            ("hazy-line", "?", (
                ("y", "air", "open", "line"),
                ("line", "midair", "?", "x"),
            )),
        ),
        "heldout": (
            # The two qualifying rows put x on opposite ends.
            ("twin-streamers", "101", (
                ("y", "fair", "open", "x"),
                ("x", "airborne", "open", "y"),
                ("x", "clearair", "open", "y"),
            )),
            ("center-knot", "010", (
                ("x", "air", "reopen", "silk"),
                ("x", "stillair", "open", "x"),
                ("silk", "midair", "open", "y"),
            )),
            # Neither failed row can borrow the other row's passing field.
            ("split-wind", "000", (
                ("silk", "air", "shut", "x"),
                ("y", "pair", "open", "y"),
                ("x", "airy", "open", "silk"),
            )),
            ("folded-sail", "00", (
                ("linen", "freshair", "open", "y"),
                ("x", "fair", "opener", "x"),
            )),
            ("faint-streamer", "?", (
                ("y", "air", "open", "paper"),
                ("paper", "?", "open", "x"),
                ("x", "air", "folded", "paper"),
            )),
            ("misty-spar", "?", (
                ("x", "highair", "?", "y"),
                ("wood", "airway", "open", "x"),
            )),
        ),
    }),
    "shelf": (524, ((0, "contains", "shelf"), (2, "eq", "guest")), 8, {
        "calibration": (
            # Only the final ribbon counts, even if the second slot has x.
            ("low-rack", "10", (
                ("shelf", "red", "guest", "x"),
                ("shelf", "x", "guest", "y"),
            )),
            ("high-rack", "01", (
                ("ledge", "green", "guest", "y"),
                ("topshelfbox", "green", "guest", "x"),
            )),
            ("paper-perch", "00", (
                ("shelfside", "paper", "guest", "y"),
                ("shelter", "paper", "guest", "x"),
            )),
            ("quiet-perch", "000", (
                ("redshelf", "reed", "guests", "x"),
                ("rack", "reed", "guest", "x"),
                ("shelf", "reed", "guest", "y"),
            )),
            ("cloudy-rack", "?", (
                ("?", "blue", "guest", "x"),
                ("shelf", "blue", "guest", "y"),
            )),
            ("dim-perch", "?", (
                ("rack", "gold", "guest", "y"),
                ("shelf", "gold", "?", "x"),
            )),
        ),
        "heldout": (
            # The substring can be at either end of the rack name.
            ("paired-perches", "011", (
                ("shelftop", "x", "guest", "y"),
                ("shelftop", "y", "guest", "x"),
                ("tallshelf", "silk", "guest", "x"),
            )),
            ("woven-stand", "010", (
                ("blueshelf", "y", "newguest", "x"),
                ("inkshelfend", "blue", "guest", "x"),
                ("inkstand", "blue", "guest", "x"),
            )),
            # The center row passes both tests but x is only a decoration.
            ("painted-stand", "000", (
                ("stand", "y", "guest", "x"),
                ("woodshelfbox", "x", "guest", "y"),
                ("shelfbox", "y", "guestbook", "x"),
            )),
            ("reed-cradle", "00", (
                ("reedshelf", "x", "visitor", "x"),
                ("reedshelf", "x", "guest", "y"),
            )),
            ("faded-cradle", "?", (
                ("shelfrim", "x", "guest", "y"),
                ("?", "y", "guest", "x"),
            )),
            ("misty-stand", "?", (
                ("shortshelf", "reed", "?", "x"),
                ("shortshelf", "reed", "guest", "y"),
                ("shortstand", "reed", "guest", "x"),
            )),
        ),
    }),
}
