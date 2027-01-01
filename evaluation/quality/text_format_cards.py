"""Hand-labelled changes to the whole ribbon text under a shared, fixed y."""


def cards():
    return {
        "calibration": (
            # With y empty, x = "a" and "ab" give different lengths.
            ("leading-band", "vary", ("starts", "x", "a"), ("x", "b", "y")),
            # With y = "b", x can be empty or "a".
            ("loose-border", "vary", ("eq", "y", "b"), ("y", "x")),
            # With y empty, x = "a" and "b" give distinct first letters.
            ("paired-colors", "vary",
             ("or", ("eq", "x", "a"), ("eq", "x", "b")), ("x", "y", "x")),
            # Only x = "ab" passes. Taking y empty or "b" changes the length.
            ("pinned-band", "stable", ("eq", "x", "ab"), ("y", "a", "x")),
            # Neither letter can occur in x, so x is empty for every y.
            ("blank-inset", "stable",
             ("not", ("or", ("contains", "x", "a"), ("contains", "x", "b"))),
             ("x", "ab", "y", "x")),
            # The only passing pair is ("b", "aa").
            ("fixed-braid", "stable",
             ("and", ("eq", "x", "b"), ("eq", "y", "aa")), ("b", "x", "y")),
            ("faint-band", "unknown", "?", ("x", "ba", "y")),
            ("faint-border", "unknown", ("and", ("ends", "y", "b"), "?"),
             ("y", "x", "a")),
        ),
        "heldout": (
            # With y = "ba" both arms pass for their respective x = "a"
            # and "b". The second letter of the ribbon distinguishes them.
            ("overlapping-stencils", "vary",
             ("or", ("and", ("eq", "x", "a"), ("starts", "y", "b")),
              ("and", ("eq", "x", "b"), ("ends", "y", "a"))),
             ("a", "x", "y", "x", "y")),
            # With y empty, both "a" and "aba" fit the end constraints.
            ("echo-stripe", "vary",
             ("and", ("starts", "x", "a"),
              ("and", ("ends", "x", "a"), ("not", ("contains", "y", "b")))),
             ("y", "x", "bb", "x")),
            # With y = "a", x empty and "b" both avoid the excluded pair.
            ("open-weave", "vary",
             ("not", ("or", ("contains", "x", "ab"), ("eq", "y", "b"))),
             ("x", "y", "a", "y", "b", "x")),
            # Unlike overlapping stencils, the two prefixes cannot coincide.
            # y = "a" selects x = "ab", and y = "b" selects x = "ba".
            ("forked-stencils", "stable",
             ("or", ("and", ("starts", "y", "a"), ("eq", "x", "ab")),
              ("and", ("starts", "y", "b"), ("eq", "x", "ba"))),
             ("x", "y", "ab", "y", "x")),
            # A b in y forces x = "aa". Otherwise x = "b", even for empty y.
            ("reversible-trim", "stable",
             ("and", ("or", ("not", ("contains", "y", "b")), ("eq", "x", "aa")),
              ("or", ("contains", "y", "b"), ("eq", "x", "b"))),
             ("y", "a", "x", "x", "y")),
            # x contains only a and cannot contain aa. Requiring a leaves
            # exactly "a", while y can be empty or "ab".
            ("single-stitch", "stable",
             ("and", ("contains", "x", "a"),
              ("not", ("or", ("contains", "x", "b"), ("contains", "x", "aa")))),
             ("x", "b", "y", "ba", "x")),
            ("blurred-stripe", "unknown", ("not", ("or", "?", ("eq", "x", "a"))),
             ("y", "x", "ab", "x")),
            ("blurred-trim", "unknown",
             ("or", ("and", ("starts", "y", "a"), "?"), ("ends", "x", "b")),
             ("x", "y", "b", "y")),
        ),
    }
