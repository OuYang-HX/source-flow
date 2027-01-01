"""Only the two listed pairs are admitted. Compare complete ribbon strings."""


def cards():
    return {
        "calibration": [
            ("moving-seam", "stable", (("ab", "a"), ("a", "ba")),
             ("x", "y")),  # aba
            ("reverse-seam", "stable", (("bb", "a"), ("b", "ab")),
             ("y", "x")),  # abb
            ("middle-stitch", "stable", (("b", "ab"), ("ba", "b")),
             ("x", "a", "y")),  # baab
            ("double-thread", "stable", (("a", "aab"), ("aa", "b")),
             ("x", "x", "y")),  # aaaab

            ("visible-seam", "vary", (("a", "bb"), ("ab", "b")),
             ("x", "|", "y")),  # a|bb versus ab|b
            ("swapped-dyes", "vary", (("a", "b"), ("b", "a")),
             ("a", "y", "x")),  # aba versus aab
            ("extra-strand", "vary", (("", "ab"), ("a", "b")),
             ("x", "y", "x")),  # ab versus aba
            ("tipped-band", "vary", (("ba", ""), ("b", "a")),
             ("y", "x", "b")),  # bab versus abb

            ("misty-edge", "unknown", None, ("a", "x", "y")),
            ("misty-strand", "unknown", None, ("y", "b", "x")),
        ],
        "heldout": [
            ("mirrored-loop", "stable", (("aba", ""), ("b", "a")),
             ("b", "y", "x", "y", "a")),  # babaa
            ("joined-fringe", "stable", (("", "bba"), ("b", "ba")),
             ("|", "x", "b", "y", "|")),  # |bbba|
            ("paired-loops", "stable", (("ba", "b"), ("a", "bb")),
             ("y", "x", "|", "y", "x")),  # bba|bba
            ("alternating-fold", "stable", (("ab", ""), ("", "ab")),
             ("x", "y", "a", "y", "x")),  # abaab

            ("offset-loop", "vary", (("aba", "b"), ("ab", "ab")),
             ("x", "y", "|", "y", "x")),  # abab|baba versus abab|abab
            ("border-shift", "vary", (("aa", "b"), ("a", "ab")),
             ("b", "x", "b", "y", "a")),  # baabba versus bababa
            ("wrapped-tail", "vary", (("b", "aa"), ("baa", "")),
             ("y", "x", "x", "y")),  # aabbaa versus baabaa
            ("broken-repeat", "vary", (("ab", "ba"), ("ba", "ab")),
             ("a", "y", "x", "y", "x", "b")),  # second letters differ

            ("hazy-fringe", "unknown", None, ("x", "a", "y", "|", "x")),
            ("hazy-loop", "unknown", None, ("b", "y", "x", "x", "a", "y")),
        ],
    }
