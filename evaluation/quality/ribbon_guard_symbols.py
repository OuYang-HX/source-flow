"""Hand-labelled ribbon joins, observed when the stated condition holds.

In the notes S denotes the line model's newline or the zero model's NUL.
Only input ribbons can supply S. Repeated input names keep the same value.
"""


def cards():
    return {
        ("line", "calibration"): (
            # Both a and aS have the required head.
            ("amber-head", "mixed", ("starts", "x", "a"), ("x", "ba", "x")),
            # The fixed x leaves y free to be empty or S.
            ("loose-fold", "mixed", ("eq", "x", "ba"), ("y", "x", "b")),
            # The only variable piece is exactly ab, including its repeat.
            ("plain-stripe", "never", ("eq", "y", "ab"), ("a", "y", "y")),
            # Both ribbons are fixed to ordinary single letters.
            ("paired-dots", "never", ("and", ("eq", "x", "a"), ("eq", "y", "b")),
             ("x", "ab", "y", "x")),
            # The head test leaves an unknown second condition.
            ("mist-tip", "unknown", ("and", ("starts", "x", "b"), "?"), ("x", "aa")),
            # The whole condition is unspecified.
            ("veiled-band", "unknown", "?", ("ab", "y", "a")),
        ),
        ("line", "heldout"): (
            # x=ab and x=aSb both satisfy the two edge tests.
            ("split-edge", "mixed", ("and", ("starts", "x", "a"), ("ends", "x", "b")),
             ("bb", "x", "a", "x")),
            # With y=b the second arm accepts x=a or x=S.
            ("woven-loop", "mixed", ("or", ("eq", "x", "bb"),
                                     ("and", ("eq", "y", "b"), ("not", ("contains", "x", "b")))),
             ("x", "y", "ba", "y", "x")),
            # Negating the disjunction of mismatches forces x=ab and y=aa.
            ("twin-border", "never", ("not", ("or", ("not", ("eq", "x", "ab")),
                                               ("not", ("eq", "y", "aa")))),
             ("y", "b", "x", "y")),
            # The tail test removes aa, leaving only ab.
            ("trimmed-tail", "never", ("and", ("or", ("eq", "y", "aa"), ("eq", "y", "ab")),
                                       ("ends", "y", "b")), ("y", "bb", "y", "a")),
            # For x=a the second arm needs an unknown answer.
            ("soft-outline", "unknown", ("or", ("contains", "x", "bb"), ("not", "?")),
             ("x", "b", "y", "ab")),
            # The two known tests can both pass, leaving the final test open.
            ("cloud-pair", "unknown", ("and", ("and", ("ends", "y", "a"), ("starts", "x", "b")), "?"),
             ("y", "ab", "x")),
        ),
        ("zero", "calibration"): (
            # A final ba admits ba and Sba.
            ("ochre-tail", "mixed", ("ends", "y", "ba"), ("y", "a", "y")),
            # Both b and bS contain b.
            ("ink-spot", "mixed", ("contains", "x", "b"), ("ab", "x", "b")),
            # Each possible x is a plain ribbon.
            ("two-swatches", "never", ("or", ("eq", "x", "a"), ("eq", "x", "bb")),
             ("x", "b", "x")),
            # The prescribed y has only ordinary letters.
            ("fixed-knot", "never", ("eq", "y", "bab"), ("aa", "y", "bb")),
            # No condition is supplied for this join.
            ("hazy-join", "unknown", "?", ("x", "ba", "y")),
            # The answer is unknown when y lacks a.
            ("silver-loop", "unknown", ("or", ("contains", "y", "a"), "?"), ("y", "ba")),
        ),
        ("zero", "heldout"): (
            # x=b meets the first test. Both y=a and y=Sa avoid the barred head.
            ("copper-trim", "mixed", ("and", ("eq", "x", "b"), ("not", ("starts", "y", "b"))),
             ("y", "x", "ab", "x", "y")),
            # x=ba and x=bSa both contain a, lack aa and differ from a.
            ("broken-rim", "mixed", ("and", ("contains", "x", "a"),
                                     ("not", ("or", ("contains", "x", "aa"), ("eq", "x", "a")))),
             ("b", "x", "ab", "x", "ba")),
            # x is fixed and y has only two ordinary choices.
            ("double-pleat", "never", ("and", ("eq", "x", "ba"),
                                       ("or", ("eq", "y", "ab"), ("eq", "y", "b"))),
             ("x", "y", "aa", "x")),
            # The second alternative requires a prefix but forbids that substring.
            # Only y=aba remains.
            ("painted-bow", "never", ("or", ("eq", "y", "aba"),
                                      ("and", ("starts", "y", "bb"), ("not", ("contains", "y", "bb")))),
             ("a", "y", "ab", "y", "b")),
            # With x=b the unknown test controls the join.
            ("blurred-bow", "unknown", ("not", ("or", ("eq", "x", "a"), "?")),
             ("ba", "x", "aa")),
            # The known alternative fails for x=a and y=b.
            ("hidden-pattern", "unknown", ("or", "?", ("and", ("ends", "x", "b"), ("eq", "y", "b"))),
             ("y", "x", "bb", "y")),
        ),
    }
