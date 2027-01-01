"""Inert studio symbols. Each table starts with six calibration drawings,
then six held-out drawings. Hand traces use xy = 00, 01, 10, 11 and u = x XOR y.
A dash means the artist left before observation. Question marks reserve a
drawing with an unknown action or input. No real credentials or clocks occur.
"""


TABLES = {
    # The next stroke changes the artist's personal emblem. State 0 has no
    # proof, 1 has an entry ticket alone, 2 has current confirmation. A ticket
    # never confirms identity. confirm checks the artist's old emblem proof,
    # and witness is a separate trusted in-person check. A failed check
    # revokes confirmation. Switching artists clears all previous evidence.
    "artist-confirm": dict(
        cwe=620,
        initial=0,
        allowed=[2],
        events={
            "ticket": [1, 1, 2],
            "confirm": [[0, 1, 0], [2, 2, 2]],
            "witness": [2, 2, 2],
            "swapArtist": [0, 0, 0],
        },
        rows=[
            ("ticket confirm:x", "1122"),
            ("u?witness x?ticket", "0221"),
            ("ticket confirm:y !y?witness", "2222"),
            ("confirm:x !x?return ticket", "--22"),
            ("ticket unknownBrush", "????"),
            ("confirm:randomTone()", "????"),
            # Held out
            ("witness u?swapArtist x?ticket", "2012"),
            ("ticket confirm:u y?swapArtist x?return", "10--"),
            ("confirm:!u u?witness y?ticket", "2222"),
            ("ticket witness x?swapArtist x?confirm:x !y?return", "-2-2"),
            ("witness y?unknownBrush", "????"),
            ("ticket u?confirm:randomTone()", "????"),
        ],
    ),
    # State 0 means no label, 1 newly received and unchecked, 2 checked and
    # current, 3 expired. sunset crosses this label's deadline. A later check
    # cannot revive an expired label. receive always supplies a new label.
    "fresh-label": dict(
        cwe=1469,
        initial=0,
        allowed=[2],
        events={
            "receive": [1, 1, 1, 1],
            "checkDate": [[0, 3, 3, 3], [0, 2, 2, 3]],
            "sunset": [0, 3, 3, 3],
        },
        rows=[
            ("receive checkDate:y", "3232"),
            ("receive checkDate:true x?sunset", "2233"),
            ("receive checkDate:x !x?return", "--22"),
            ("receive u?sunset u?receive checkDate:true", "2222"),
            ("receive unknownBrush", "????"),
            ("receive checkDate:randomTone()", "????"),
            # Held out
            ("x?receive checkDate:true y?sunset", "0023"),
            ("receive checkDate:true u?sunset checkDate:true", "2332"),
            ("receive x?sunset x?receive checkDate:true !y?return", "-2-2"),
            ("receive sunset receive checkDate:!u u?return", "2--2"),
            ("receive sunset !x?unknownBrush", "????"),
            ("receive y?receive !u?checkDate:randomTone()", "????"),
        ],
    ),
    # A mural request is pending in 0. The studio's answer grants the
    # promised mural in 1 or reports insufficient role in 2. In state 3 the
    # artist has reduced the promise to an ordinary sketch. In 4 the project
    # has been abandoned permanently. Observation audits the commitment,
    # including an explicit cancellation. A new request requires a new answer.
    "insufficient-role": dict(
        cwe=274,
        initial=0,
        allowed=[1, 3, 4],
        events={
            "request": [0, 0, 0, 0, 4],
            "answer": [[2, 2, 2, 2, 4], [1, 1, 1, 1, 4]],
            "scaleDown": [0, 1, 3, 3, 4],
            "abandon": [4, 4, 4, 4, 4],
        },
        rows=[
            ("answer:x", "2211"),
            ("answer:false y?scaleDown", "2323"),
            ("answer:u scaleDown", "3113"),
            ("answer:y !y?abandon", "4141"),
            ("answer:false unknownBrush", "????"),
            ("answer:randomTone()", "????"),
            # Held out
            ("answer:true x?request x?answer:y", "1121"),
            ("answer:false u?scaleDown x?abandon", "2344"),
            ("answer:x !x?scaleDown y?request y?answer:true", "3111"),
            ("answer:!u u?return !x?abandon", "4--1"),
            ("answer:u !u?unknownBrush", "????"),
            ("answer:true request x?answer:randomTone()", "????"),
        ],
    ),
}
