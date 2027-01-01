"""Ribbon observations when the given condition holds. Witness pairs are (x, y)."""


def cards():
    return {
        ("start", "calibration"): (
            # Both "=a" and "a" have the required tail.
            ("tail-thread", "mixed", ("ends", "x", "a"), ("x", "a")),
            # An empty x exposes the clasp, whereas "a" covers it.
            ("open-clasp", "mixed", ("not", ("starts", "x", "=")), ("x", "=")),
            # The first thread is nonempty and begins with a.
            ("plain-thread", "never", ("starts", "x", "a"), ("x", "y")),
            # The fixed plain first thread precedes the clasp.
            ("short-hem", "never", ("eq", "y", "aa"), ("y", "=", "x")),
            ("misty-clasp", "unknown", "?", ("x", "=a")),
            ("misty-hem", "unknown", ("and", ("ends", "y", "="), "?"), ("y", "x")),
        ),
        ("start", "heldout"): (
            # ("", "=") exposes y, while ("a", "=") starts on x.
            ("sliding-knot", "mixed",
             ("and", ("not", ("contains", "x", "=")), ("eq", "y", "=")),
             ("x", "y", "x")),
            # ("=a", "") and ("a=", "") both pass the first alternative.
            ("turned-loop", "mixed",
             ("or", ("contains", "x", "="), ("starts", "y", "a")),
             ("x", "a=", "y")),
            # Either y starts plain or it is exactly the plain double stitch.
            ("paired-stitch", "never",
             ("or", ("starts", "y", "a="), ("eq", "y", "aa")),
             ("y", "x", "y")),
            # Neither thread starts with a clasp. Two empty threads expose a.
            ("double-fold", "never",
             ("not", ("or", ("starts", "x", "="), ("starts", "y", "="))),
             ("x", "y", "a", "=")),
            ("faded-knot", "unknown", ("not", "?"), ("y", "=", "y")),
            ("faded-loop", "unknown",
             ("or", ("eq", "x", "a"), ("and", "?", ("ends", "y", "a"))),
             ("x", "y", "aa")),
        ),
        ("mark", "calibration"): (
            # "a~" and "a" have the same first stitch.
            ("woven-dot", "mixed", ("starts", "x", "a"), ("a", "x")),
            # With x fixed, y can be "~" or empty.
            ("loose-dot", "mixed", ("eq", "x", "a"), ("x", "y")),
            # Repeating an unmarked thread cannot add a mark.
            ("plain-weave", "never", ("not", ("contains", "y", "~")), ("y", "a", "y")),
            # The entire ribbon is made of a stitches.
            ("solid-band", "never", ("eq", "x", "aa"), ("a", "x", "a")),
            ("misty-dot", "unknown", "?", ("y", "aa")),
            ("misty-band", "unknown", ("or", "?", ("eq", "x", "a")), ("x", "x")),
        ),
        ("mark", "heldout"): (
            # ("a~a", "") and ("aa", "") both have plain ends.
            ("hidden-dot", "mixed",
             ("and", ("starts", "x", "a"), ("ends", "x", "a")),
             ("x", "aa", "x")),
            # ("a", "~a") and ("a", "aa") take different y alternatives.
            ("offset-dot", "mixed",
             ("and", ("not", ("contains", "x", "~")),
              ("or", ("eq", "y", "aa"), ("ends", "y", "~a"))),
             ("y", "x", "a", "y")),
            # Both threads exclude the dot, including when either is empty.
            ("clear-braid", "never",
             ("not", ("or", ("contains", "x", "~"), ("contains", "y", "~"))),
             ("y", "x", "y", "a")),
            # The two possible x lengths and every allowed y use only a.
            ("measured-braid", "never",
             ("and", ("or", ("eq", "x", "a"), ("eq", "x", "aa")),
              ("not", ("contains", "y", "~"))),
             ("x", "a", "y", "x")),
            ("faded-dot", "unknown", ("and", "?", ("starts", "x", "a")),
             ("y", "aa", "x")),
            ("faded-braid", "unknown", ("not", ("or", ("eq", "y", "aa"), "?")),
             ("a", "y", "x")),
        ),
    }
