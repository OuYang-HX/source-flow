"""Hand traces of fold(x, y) in entry order 00, 01, 10, 11.

Calls leave the caller's flags unchanged. A 1 means the call never returns.
"""


def cards():
    return {
        "calibration": (
            # Both rows with x set call themselves.
            ("fixed-crease", "0011", (("x", ("x", "y")),)),
            # Rows 00 and 10 alternate. The other two return immediately.
            ("turning-page", "1010", (("y", "return"), ("", ("!x", "y")))),
            # Swapping sends 01 to the base row 10, but 11 stays at 11.
            ("diagonal-fold", "0001", (("y", ("y", "x")),)),
            # Each call clears the only flag that can enable another call.
            ("flat-paper", "0000", (("x", ("false", "y")),)),
            # The only recursive row is 01, which reaches 10 and returns.
            ("corner-tuck", "0000", (("x", "return"), ("y", ("y", "x")))),
            # Rows 00 and 10 both reach a row with y set.
            ("lifted-edge", "0000", (("!y", ("x", "true")),)),
            # The undecided stroke runs at 10 and 11.
            ("faint-crease", "?", (("!x", "return"), ("", "?"))),
            # At 01 the stroke runs directly. At 11 the call reaches 01.
            ("faint-corner", "?", (("x", ("false", "y")), ("y", "?"))),
        ),
        "heldout": (
            # Both 10 and 11 return from 00 first. Only 11 then calls itself.
            ("second-crease", "0001", (
                ("!x", "return"), ("", ("false", "false")), ("y", ("x", "y")),
            )),
            # Every y-clear row first visits 01 and returns from it.
            # The next call alternates 00 and 10 indefinitely.
            ("turning-flap", "1010", (
                ("y", "return"), ("", ("false", "true")), ("", ("!x", "y")),
            )),
            # The two calls connect 10 to 01 and back. Row 11 joins via 01.
            ("woven-corners", "0111", (
                ("x", ("false", "x")), ("y", ("y", "false")),
            )),
            # Each child has one fewer set flag. At 11 both children return.
            ("flattened-corners", "0000", (
                ("x", ("false", "y")), ("y", ("x", "false")),
            )),
            # Only 10 passes both exits. Its children 01 and 11 exit early.
            ("offset-flap", "0000", (
                ("!x", "return"), ("y", "return"),
                ("", ("y", "x")), ("", ("x", "!y")),
            )),
            # The first call clears y. Only 10 reaches the last call, to 00.
            # Row 11 visits 10, then exits with its original y still set.
            ("layered-page", "0000", (
                ("y", ("x", "!y")), ("y", "return"), ("x", ("y", "!x")),
            )),
            # At 10 the call to 01 returns before the undecided stroke.
            ("faint-flap", "?", (
                ("!x", "return"), ("", ("false", "x")), ("!y", "?"),
            )),
            # At 01 the first call reaches 00 and returns, exposing the stroke.
            ("faint-layers", "?", (
                ("y", ("false", "false")), ("x", "return"), ("y", "?"),
            )),
        ),
    }
