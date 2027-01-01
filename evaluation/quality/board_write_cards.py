"""Hand-labelled board writes. Compare each write at a fixed p on the final x."""


def cards():
    return {
        "calibration": [
            ("rim-stroke", ["put x k", "put x fill"], True),
            ("shared-wash", ["put z rim", "send z h"], True),
            ("paired-border", ["pair x a b", "put y edge"], True),
            # Copying the key before resetting h keeps b available on k.
            ("saved-tone", ["key k h", "key h fill", "send x h", "put z k"], True),
            ("open-panel", [
                ("p", ["move z y"], []), "send z a", "pair x rim fill",
            ], True),

            ("other-easel", ["pair y k h", "put x rim", "send z fill"], False),
            ("fixed-trim", ["key k edge", "key h tag", "pair z k h"], False),
            ("fresh-board", [
                "put x a", "move x y", "send z b", "pair x rim fill",
            ], False),
            # The choice of fixed keys changes only when p changes.
            ("two-palettes", [
                ("p", ["key k rim"], ["key k edge"]), "put x k", "put z fill",
            ], False),
            ("closed-studio", [
                "put z h", ("p", ["return"], ["move x y"]), "pair x fill rim",
            ], False),

            ("blurred-rim", ["put x rim", "fog z k", "send x fill"], None),
            ("spiral-wash", [
                ("p", ["cycle x b"], []), "pair z rim fill",
            ], None),
        ],
        "heldout": [
            # Swap the boards. The early pair on y now belongs to x.
            ("exchanged-sheets", [
                "pair y k fill", "move x y", "move y z", "send y h", "put x rim",
            ], True),
            # Fixed later strokes cover both possible keys without erasing history.
            ("covered-border", [
                "send z k", "key k rim", "pair x k edge", "move z y", "put z b",
            ], True),
            ("borrowed-corner", [
                "move z y", "key h k", "key k fill", "pair z k h",
                ("p", ["move x z"], ["pair x rim fill"]),
            ], True),
            ("restored-panel", [
                "send z h", "move x y", "put x rim", "key h edge",
                ("p", ["return"], ["move x z"]), "put x h",
            ], True),
            ("crossed-colors", [
                ("p", ["key k b", "key h a"], ["key h rim", "key k fill"]),
                "move y x", "pair y h k", "key h tag", "send z h",
            ], True),

            # The variable pair always lands on the board that is not selected.
            ("opposite-panels", [
                ("p", ["move z y"], ["move x y"]), "pair z a b", "pair x edge fill",
            ], False),
            ("erased-labels", [
                "key h k", "key k rim", "key h k", "put z h",
                "key k b", "send y k", "send x h",
            ], False),
            ("separate-corners", [
                "move z y", "pair x k h", "move x z", "move y x",
                ("p", ["key k tag"], ["key k rim"]), "send y k", "put z fill",
            ], False),
            # The only arriving path keeps the original x and its two fixed keys.
            ("shuttered-tray", [
                "pair x rim tag", "put y b",
                ("p", ["move x y", "send x a", "return"], ["move z y"]), "send z k",
            ], False),
            ("parallel-strokes", [
                ("p", ["key k edge", "key h k"], ["key h fill", "key k h"]),
                "pair z h k", "move y z", "key k a", "put y h",
            ], False),

            ("clouded-panel", [
                "move z y", "key h a", "fog z h", "move x z", "pair x fill edge",
            ], None),
            ("curled-border", [
                "pair x rim fill", ("p", ["key k h", "cycle z k"], ["send y a"]),
            ], None),
        ],
    }
