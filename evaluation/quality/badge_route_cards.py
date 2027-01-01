"""Hand-labelled drawing lessons. Each bit describes one complete call.

Only x denotes the marked inscription. A question mark reserves an unknown
caption. Columns from different calls must never be combined.
"""


DECK = {
    "frame": (526, ((2, "starts", "frame"), (3, "eq", "plain")), 2, {
        "calibration": (
            ("rose border", "10", (
                ("rose", "x", "frame", "plain"),
                ("lily", "y", "frame", "plain"),
            )),
            ("silver trim", "011", (
                ("moon", "y", "framesilver", "dotted"),
                ("star", "x", "framesilver", "plain"),
                ("sun", "x", "framegold", "plain"),
            )),
            # The marked text in column zero is outside the frame output.
            ("leaf corner", "00", (
                ("x", "y", "frameleaf", "plain"),
                ("fern", "x", "leafframe", "plain"),
            )),
            ("blue ribbon", "000", (
                ("blue", "x", "frameblue", "plainblue"),
                ("cyan", "y", "frameblue", "plain"),
                ("teal", "x", "blue", "plain"),
            )),
            ("mist border", "?", (
                ("mist", "x", "?", "plain"),
                ("rain", "y", "framerain", "plain"),
            )),
            ("cloud trim", "?", (
                ("cloud", "y", "framecloud", "striped"),
                ("snow", "x", "framewhite", "?"),
            )),
        ),
        "heldout": (
            ("woven mat", "001", (
                ("linen", "x", "matframe", "plain"),
                ("silk", "y", "framemat", "plain"),
                ("wool", "x", "framemat", "plain"),
            )),
            ("ochre arch", "101", (
                ("y", "x", "framearch", "plain"),
                ("clay", "x", "framearch", "plains"),
                ("ochre", "x", "framed", "plain"),
            )),
            # Each x row misses a different test. Only the y row meets both.
            ("violet band", "000", (
                ("plum", "x", "frameband", "banded"),
                ("iris", "x", "bandframe", "plain"),
                ("mauve", "y", "frameband", "plain"),
            )),
            ("coral loop", "00", (
                ("coral", "x", "frameloop", "unplain"),
                ("pearl", "y", "frameloop", "plain"),
            )),
            ("amber line", "?", (
                ("amber", "x", "lineframe", "plain"),
                ("honey", "x", "?", "plain"),
                ("gold", "y", "frameline", "plain"),
            )),
            ("peach ring", "?", (
                ("peach", "x", "framering", "?"),
                ("pink", "y", "framering", "plain"),
                ("blush", "x", "ring", "plain"),
            )),
        ),
    }),
    "badge": (539, ((1, "eq", "badge"), (3, "ends", "kept")), 5, {
        "calibration": (
            ("painted star", "10", (
                ("x", "badge", "star", "kept"),
                ("y", "badge", "moon", "kept"),
            )),
            # The second call qualifies through column two alone.
            ("tiny shell", "01", (
                ("y", "badge", "shell", "pale"),
                ("sand", "badge", "x", "shellkept"),
            )),
            ("purple kite", "00", (
                ("x", "badges", "kite", "kept"),
                ("y", "badge", "kite", "kitekept"),
            )),
            ("green fern", "000", (
                ("fern", "badge", "y", "kept"),
                ("fern", "badge", "x", "keptgreen"),
                ("x", "pin", "green", "greenkept"),
            )),
            ("round pin", "?", (
                ("x", "?", "round", "kept"),
                ("y", "badge", "oval", "ovalkept"),
            )),
            ("golden bee", "?", (
                ("bee", "badge", "y", "kept"),
                ("hive", "badge", "x", "?"),
            )),
        ),
        "heldout": (
            ("double crest", "101", (
                ("x", "badge", "x", "crestkept"),
                ("y", "badge", "y", "crestkept"),
                ("y", "badge", "x", "crestkept"),
            )),
            ("striped feather", "011", (
                ("x", "badge", "feather", "keptstripe"),
                ("stripe", "badge", "x", "stripekept"),
                ("x", "badge", "y", "featherkept"),
            )),
            # A leading kept is not a suffix. A decorated name is not badge.
            ("orange swirl", "000", (
                ("orange", "badge", "x", "keptswirl"),
                ("x", "artbadge", "swirl", "swirlkept"),
                ("orange", "badge", "y", "swirlkept"),
            )),
            ("bluebird", "00", (
                ("y", "badge", "wing", "skykept"),
                ("x", "badge", "x", "sky"),
            )),
            ("pink blossom", "?", (
                ("petal", "badge", "x", "?"),
                ("y", "badge", "bud", "budkept"),
                ("x", "blossom", "bud", "kept"),
            )),
            ("silver fish", "?", (
                ("fish", "badge", "y", "fishkept"),
                ("x", "badge", "fin", "keptfin"),
                ("fin", "?", "x", "finkept"),
            )),
        ),
    }),
}
