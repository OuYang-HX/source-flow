"""Hand-traced drawing stages for xy = 00, 01, 10, 11.

A one means some pair of keys reaches the final drawing without stage two.
In particular the two nonzero names can coincide or designate distinct tiles.
"""


def cards():
    return {
        "calibration": [
            # Only the zero pair forces both operations onto the same tile.
            ("split-paint", ["begin x", "finish y"], "x", "0111"),
            ("fresh-trim", ["prepare y", "complete y", "begin x"], "y", "1001"),
            ("double-wash", ["begin x", "finish x", "complete 2"], "x", "0011"),
            ("open-rim", [("x0", ["return"], []), "begin 0",
                          ("y0", ["finish 0"], [])], "0", "0001"),

            ("paired-dots", ["begin x", "finish x"], "x", "0000"),
            ("shared-pad", ["prepare y", "begin x", "complete y"], "y", "0000"),
            ("fixed-tip", ["begin 3", "finish 3", "prepare 4", "complete 4"], "3", "0000"),
            ("zero-stroke", [("y1", ["return"], []), "prepare 0", "finish y"], "0", "0000"),

            ("mist-layer", ["prepare x", "fog x", "finish x"], "x", "?"),
            ("clouded-ink", ["begin y", "complete y", "fog x"], "y", "?"),
        ],
        "heldout": [
            # Repeated completion breaks the tile only when both names coincide.
            # The early return removes the all-zero collision.
            ("overlaid-stars", [("x0", ["return"], []), "prepare x", "finish x",
                                "complete y"], "x", "0001"),
            ("partial-grid", ["begin 1", "complete 1", ("y1", ["return"], []),
                              ("x1", ["prepare x"], ["begin y"])], "1", "0010"),
            ("turned-sheet", ["prepare 0", "finish 0", ("x0", ["begin y"], ["complete x"]),
                              ("y0", ["return"], [])], "y", "0101"),
            # At 00 both completions land on zero and the second clears it.
            ("thin-arc", ["begin y", "finish y", ("x0", ["complete 0"], ["prepare x", "finish x"])],
             "y", "1000"),

            ("restored-tile", ["begin x", "finish x", "finish y", "prepare x", "complete x"],
             "x", "0000"),
            ("aligned-edges", [("x1", ["prepare x"], ["begin 0"]),
                               ("x0", ["complete 0"], ["finish x"])], "x", "0000"),
            # A second full pair is safe even when both tiles are identical.
            ("folded-ink", ["prepare y", "finish y", "begin x", "complete x"], "y", "0000"),
            ("covered-corner", [("y0", ["begin y"], ["prepare 0"]), "complete 0",
                                ("x1", ["finish x"], ["return"])], "0", "0000"),

            ("hazy-trace", ["begin 0", ("x0", ["fog x"], ["finish 0"])], "0", "?"),
            ("blurred-line", [("y1", ["return"], []), "prepare y", "fog x", "complete y"],
             "y", "?"),
        ],
    }
