"""Hand-labelled drawing lessons for three independent classroom protocols.

In each table the first six cards calibrate the lesson and the next six are
held out. A row reads x,y in order 00, 01, 10, 11. The instructor supplies
u = x XOR y. A dash means the page closed before observation. Four question
marks reserve the entire card for an unknown action or an unknown argument.
Events have no effects beyond the stated transitions. A pair of transition
lists gives the false and true cases respectively. The final observation
itself is passive and is supplied by the caller.
"""


TABLES = {
    # The regular hall (false) starts selected. The annex (true) has a
    # different pass. Switching halls clears admission, while choosing the
    # current hall again preserves it. An unrelated pass grants nothing.
    # 0/1 waiting at hall/annex, 2/3 admitted to hall/annex.
    "alternate-path": dict(
        cwe=288,
        initial=0,
        allowed=[2, 3],
        events={
            "enterHall": [[0, 0, 2, 0], [1, 1, 1, 3]],
            "checkPass": [[2, 1, 2, 3], [0, 3, 2, 3]],
        },
        rows=[
            ("enterHall:x checkPass:y", "2013"),
            ("checkPass:false x?enterHall:true", "2211"),
            ("enterHall:u checkPass:u", "2332"),
            ("enterHall:x !x?checkPass:false x?checkPass:true", "2233"),
            ("enterHall:y unknownBrush checkPass:y", "????"),
            ("enterHall:x checkPass:randomTone()", "????"),
            ("enterHall:y checkPass:y u?enterHall:x", "2013"),
            ("enterHall:!u checkPass:x y?return", "1-0-"),
            ("enterHall:y checkPass:y x?enterHall:y", "2323"),
            ("enterHall:u checkPass:!x !y?return", "-3-2"),
            ("enterHall:!x checkPass:!x u?unknownBrush", "????"),
            ("enterHall:randomTone() checkPass:true", "????"),
        ],
    ),

    # 0 raw, 1 parsed, 2 normalized, 3 stamped before normalization,
    # 4 stamped final artwork. Parsing or normalizing produces a fresh
    # version. Neither can carry over an earlier stamp. A real revision
    # (true) reopens a parsed draft. False leaves the version untouched.
    # Normalization, editing and stamping require an already parsed draft.
    "normal-before-stamp": dict(
        cwe=551,
        initial=0,
        allowed=[4],
        events={
            "parseArt": [1, 1, 1, 1, 1],
            "normalizeArt": [0, 2, 2, 2, 2],
            "stampArt": [0, 3, 4, 3, 4],
            "reviseArt": [[0, 1, 2, 3, 4], [0, 1, 1, 1, 1]],
        },
        rows=[
            ("parseArt stampArt normalizeArt", "2222"),
            ("parseArt x?normalizeArt stampArt", "3344"),
            ("parseArt normalizeArt stampArt", "4444"),
            ("parseArt normalizeArt reviseArt:y y?normalizeArt stampArt", "4444"),
            ("parseArt unknownBrush stampArt", "????"),
            ("parseArt normalizeArt stampArt reviseArt:randomTone()", "????"),
            ("parseArt normalizeArt stampArt reviseArt:u x?return", "41--"),
            ("parseArt normalizeArt stampArt y?normalizeArt x?parseArt", "4211"),
            ("parseArt normalizeArt stampArt reviseArt:!x !x?normalizeArt !x?stampArt", "4444"),
            ("parseArt y?normalizeArt !y?return stampArt", "-4-4"),
            ("parseArt u?unknownBrush normalizeArt stampArt", "????"),
            ("parseArt reviseArt:randomTone() normalizeArt stampArt", "????"),
        ],
    ),

    # 0 current sheet, 1/2 facing page chosen (false left, true right),
    # 3/4 turn instruction published for that page, 5/6 original sheet
    # marked after publication. Selection alone permits drawing. Publication
    # fixes the destination but does not itself end work on the old sheet.
    # A later selection cannot erase a stroke on the original sheet.
    "after-transfer": dict(
        cwe=698,
        initial=0,
        allowed=[0, 1, 2, 3, 4],
        events={
            "choosePage": [[1, 1, 1, 3, 4, 5, 6], [2, 2, 2, 3, 4, 5, 6]],
            "postTurn": [0, 3, 4, 3, 4, 5, 6],
            "markOriginal": [0, 1, 2, 5, 6, 5, 6],
        },
        rows=[
            ("choosePage:x postTurn markOriginal", "5566"),
            ("choosePage:y postTurn x?return markOriginal", "56--"),
            ("choosePage:x x?postTurn x?return markOriginal", "11--"),
            ("choosePage:u markOriginal postTurn", "3443"),
            ("choosePage:true postTurn unknownBrush", "????"),
            ("choosePage:randomTone() postTurn markOriginal", "????"),
            ("choosePage:!y u?postTurn y?markOriginal", "2541"),
            ("choosePage:x y?choosePage:!x postTurn u?return markOriginal", "5--5"),
            ("choosePage:y x?postTurn !x?markOriginal", "1234"),
            ("choosePage:!u y?choosePage:u postTurn y?return", "4-3-"),
            ("choosePage:false unknownBrush postTurn markOriginal", "????"),
            ("choosePage:u x?choosePage:randomTone() y?postTurn markOriginal", "????"),
        ],
    ),
}
