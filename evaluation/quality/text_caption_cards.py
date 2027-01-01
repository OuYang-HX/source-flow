"""Hand-labelled captions from a private sketch name x and public paper name y.

Compare the exact joined text for two admitted inputs with the same y.
Both names range independently over all finite words on a and b, including
the empty word. A question mark denotes an unspecified condition.
"""


def cards():
    return {
        "calibration": (
            # With y=b, x=a and x=ab give captions of different lengths.
            ("linen-edge", "vary", ("and", ("starts", "x", "a"), ("eq", "y", "b")),
             ("aba", "x", "y", "x")),
            # At y=a both x values pass. Their first printed letters differ.
            ("ink-pair", "vary", ("and", ("contains", "y", "a"),
                                  ("or", ("eq", "x", "ab"), ("eq", "x", "ba"))),
             ("x", "aba", "y")),
            # At y=b both the empty name and x=a avoid the forbidden ending.
            ("border-gap", "vary", ("and", ("not", ("ends", "x", "b")), ("starts", "y", "b")),
             ("y", "aa", "x", "aba")),
            # Only x=ba passes. Changing y from a to aa lengthens the caption.
            ("fixed-brush", "stable", ("and", ("eq", "x", "ba"), ("contains", "y", "a")),
             ("x", "aba", "y", "b")),
            # Each paper selects one sketch. The two admitted captions start differently.
            ("paper-match", "stable", ("or", ("and", ("eq", "y", "a"), ("eq", "x", "b")),
                                        ("and", ("eq", "y", "b"), ("eq", "x", "a"))),
             ("y", "x", "aba", "x")),
            # The two prefixes cannot coexist. Papers a and b select x=a and x=bb.
            ("split-sheet", "stable", ("or", ("and", ("starts", "y", "a"), ("eq", "x", "a")),
                                       ("and", ("starts", "y", "b"), ("eq", "x", "bb"))),
             ("ba", "x", "y", "y")),
            # The extra test can distinguish sketches even on plain paper a.
            ("mist-panel", "unknown", ("and", ("eq", "y", "a"), "?"),
             ("aba", "y", "x", "ba")),
            # Only one sketch is known to pass. Other names depend on the missing test.
            ("cloud-strip", "unknown", ("or", ("eq", "x", "ab"), "?"),
             ("x", "bb", "y", "aba")),
        ),
        "heldout": (
            # The paper ba satisfies both arms, so x=a and x=b change the first copy.
            ("overlap", "vary", ("or", ("and", ("starts", "y", "b"), ("eq", "x", "a")),
                                 ("and", ("ends", "y", "a"), ("eq", "x", "b"))),
             ("y", "aba", "x", "b", "x", "y")),
            # At y empty the ribbons ab and aab both fit the two edges.
            ("twin-rims", "vary", ("and", ("not", ("contains", "y", "a")),
                                   ("and", ("starts", "x", "a"), ("ends", "x", "b"))),
             ("ab", "x", "y", "aba", "y")),
            # With y=ab, x=ab and x=ba pass and differ immediately after the fixed prefix.
            ("mirror-print", "vary", ("not", ("or", ("eq", "y", "b"),
                                              ("or", ("contains", "x", "aa"), ("ends", "x", "bb")))),
             ("aba", "x", "x", "y", "a")),
            # Presence of ab selects x=aa, absence selects x=b. Papers ab and a differ in length.
            ("paper-grain", "stable", ("or", ("and", ("contains", "y", "ab"), ("eq", "x", "aa")),
                                       ("and", ("not", ("contains", "y", "ab")), ("eq", "x", "b"))),
             ("x", "y", "aba", "y", "x")),
            # Rejecting both mismatches forces x=a for a final b, otherwise x=ba.
            # The papers b and a therefore produce different lengths.
            ("tail-key", "stable", ("not", ("or",
                                  ("and", ("ends", "y", "b"), ("not", ("eq", "x", "a"))),
                                  ("and", ("not", ("ends", "y", "b")), ("not", ("eq", "x", "ba"))))),
             ("aba", "y", "ba", "x", "x")),
            # The second arm requires a prefix and forbids that substring.
            # Only x=aba remains, and y may be empty or b.
            ("single-motif", "stable", ("or", ("eq", "x", "aba"),
                                        ("and", ("starts", "y", "ba"), ("not", ("contains", "y", "ba")))),
             ("y", "aa", "x", "b", "y")),
            # On paper b the unknown test decides whether more than x=a can pass.
            ("hidden-knot", "unknown", ("and", ("ends", "y", "b"), ("or", "?", ("eq", "x", "a"))),
             ("x", "aba", "x", "y", "bb")),
            # Even when the paper lacks aa the other rejection condition is unspecified.
            ("blurred-fold", "unknown", ("not", ("or", "?", ("contains", "y", "aa"))),
             ("b", "y", "x", "aba", "a", "y")),
        ),
    }
