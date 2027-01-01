"""Inert studio actions. Each table starts with six calibration cards.

The last six are held out. Columns are xy = 00, 01, 10, 11 with u = x XOR y.
A dash skips the final display. Four question marks reserve an unknown card.
"""


TABLES = {
    # Two desks, each with its own matching role. The state is twice the
    # desk number plus the role number. Moving never changes the role.
    "desk-switch": dict(
        cwe=270, initial=0, allowed=[0, 3],
        events={
            "desk": [[0, 1, 0, 1], [2, 3, 2, 3]],
            "role": [[0, 0, 2, 2], [1, 1, 3, 3]],
            "swapDesk": [2, 3, 0, 1],
            "swapRole": [1, 0, 3, 2],
        },
        rows=[
            ("desk:x role:y", "0123"),
            ("swapDesk x?swapRole", "2233"),
            ("desk:u role:u", "0330"),
            ("y?swapDesk y?swapRole", "0303"),
            ("desk:y unknownBrush", "????"),
            ("role:randomTone()", "????"),

            ("role:!x desk:x u?return", "1--2"),
            ("desk:y role:y x?swapDesk !y?swapRole", "1331"),
            ("desk:!y role:x !u?return", "-03-"),
            ("x?swapDesk y?swapDesk role:u", "0330"),
            ("desk:!x role:y u?unknownBrush", "????"),
            ("x?return desk:randomTone() swapRole", "????"),
        ],
    ),
    # The final display hands the drawing to an assistant. State 0 grants
    # the full palette, 1 only the assistant palette. A later expansion
    # cancels an earlier restriction, even for the same drawing.
    "handover": dict(
        cwe=271, initial=0, allowed=[1],
        events={
            "restrictInk": [1, 1],
            "expandInk": [0, 0],
            "fullPalette": [[1, 1], [0, 0]],
        },
        rows=[
            ("x?restrictInk", "0011"),
            ("restrictInk y?expandInk", "1010"),
            ("fullPalette:false", "1111"),
            ("!x?restrictInk x?return", "11--"),
            ("restrictInk unknownBrush", "????"),
            ("fullPalette:randomTone()", "????"),

            ("fullPalette:u x?restrictInk y?expandInk", "1010"),
            ("restrictInk !y?expandInk u?return", "0--1"),
            ("fullPalette:x x?restrictInk y?return", "1-1-"),
            ("restrictInk u?expandInk u?restrictInk", "1111"),
            ("y?return fullPalette:y !x?unknownBrush", "????"),
            ("x?expandInk !x?fullPalette:randomTone()", "????"),
        ],
    ),
    # State 0 has no request. A new request always enters pending state 1.
    # Only the first reply while pending counts. Success is 2, refusal is 3.
    # Either result belongs solely to that request. The display requires 2.
    "lower-confirm": dict(
        cwe=273, initial=0, allowed=[2],
        events={
            "askLess": [1, 1, 1, 1],
            "reply": [[0, 3, 2, 3], [0, 2, 2, 3]],
        },
        rows=[
            ("askLess reply:x", "3322"),
            ("askLess reply:true y?askLess", "2121"),
            ("askLess reply:true", "2222"),
            ("askLess reply:y !y?return", "-2-2"),
            ("askLess unknownBrush", "????"),
            ("askLess reply:randomTone()", "????"),

            ("reply:true x?askLess y?reply:u", "0013"),
            ("askLess reply:u !x?askLess reply:true", "2223"),
            ("askLess reply:false askLess reply:!u u?return", "2--2"),
            ("x?askLess !x?askLess reply:true y?reply:false", "2222"),
            ("y?askLess x?unknownBrush reply:y", "????"),
            ("!u?return askLess u?reply:randomTone()", "????"),
        ],
    ),
}
