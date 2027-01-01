"""Hand-labelled caption writes. Initially c aliases a, and b is separate.

Only the final contents of a are displayed. A saved string keeps the
contents at its read, even when its original container changes later.
"""


def cards():
    return {
        "calibration": [
            ("plain-border", ["put a k", "push b p"], "literal-only"),
            ("separate-tiles", ["both a b k p"], "literal-only"),
            ("detached-brush", ["set c b", "wrap c p", "put a k"], "literal-only"),
            ("fresh-sheet", ["put c p", "new a", "wrap a k"], "literal-only"),
            ("early-print", ["push b k", "save t b", "put b p", "put a t"], "literal-only"),

            ("shared-stroke", ["put c p"], "parameter-component"),
            ("joined-rims", ["both a c k p"], "parameter-component"),
            ("new-palette", ["wrap b p", "set a b"], "parameter-component"),
            ("copied-label", ["push b p", "save t b", "wrap c t"], "parameter-component"),
            ("retained-wash", ["push a p", "set c b", "put c k"], "parameter-component"),

            ("mist-trim", ["put a k", "opaque c"], "?"),
            ("spiral-ink", ["cycle a k"], "?"),
        ],
        "heldout": [
            # The two writes share the old sheet. Only its earlier print survives.
            ("saved-outline", ["put c k", "save t a", "both c a p k", "new a", "wrap a t"],
             "literal-only"),
            ("folded-corner", ["set b c", "set a b", "new c", "both c b p k"], "literal-only"),
            ("swapped-panel", ["set a b", "set b c", "wrap b p", "push a k"], "literal-only"),
            ("empty-stamp", ["save t c", "push a p", "both b b t k", "set a b"], "literal-only"),
            ("layered-paper", ["new b", "set c b", "both a c k p", "new c", "set a c", "put a k"],
             "literal-only"),

            # The old sheet remains reachable through b after a and c move away.
            ("restored-strip", ["set b c", "new a", "set c a", "both b c p k", "set a b"],
             "parameter-component"),
            ("nested-frame", ["wrap c p", "save t a", "new a", "both c a k t"],
             "parameter-component"),
            ("paired-stamp", ["set c b", "both b c k p", "save t c", "new b", "put a t"],
             "parameter-component"),
            ("traced-pattern", ["new c", "set b c", "set a c", "put b p", "new c", "wrap a k"],
             "parameter-component"),
            ("transferred-band", ["both b a p k", "save t b", "set b a", "push b t"],
             "parameter-component"),

            ("clouded-print", ["set c b", "opaque c", "save t b", "put a t"], "?"),
            ("looped-ribbon", ["set b a", "new c", "cycle b k"], "?"),
        ],
    }
