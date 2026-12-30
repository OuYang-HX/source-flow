"""Hand-labelled drawing class fixtures. Digits encode ordered branch lengths."""

_BANK = """
@single a
1 a = 3
1 4 < a
0 b = 1
0 c >= 9
1 a <= 0
0 5 > d
@pair ab
2 (a = 1 AND b > 3)
1 (b = 2 AND 7 < a)
0 (b = 2 AND c = 3)
0 (d > 4 AND b <= 1)
2 (4 = b AND 2 = a)
- (a >= 2 AND a < 2)
@choice ab
11 (a = 1 OR 2 > a)
11 (a >= 0 OR a <= 2)
01 (b = 7 OR a = 6)
10 (3 = a OR b < 4)
00 (b = 1 OR c = 7)
11 (a = 2 OR a = 2)
@discrete abc
3 ((a > 1 AND a < 3) AND (b = 1 AND c <= 3))
2 ((a >= 2 AND a <= 2) AND (c = 4 AND b > 3))
0 ((b >= 1 AND b <= 1) AND (c = 1 AND d < 2))
0 ((c > 0 AND c < 2) AND (b > 1 AND b < 3))
- ((a > 1 AND a < 2) AND (b = 2 AND c = 3))
1 ((1 < a AND 4 > a) AND (b = 1 AND c = 1))
@gap abcd
1 (a = 1 AND (c = 1 AND d = 2))
2 (a = 4 AND (d = 5 AND b = 1))
0 (b = 1 AND (c = 2 AND d = 3))
0 (d = 1 AND (c = 1 AND b > 3))
3 (c < 7 AND (a = 1 AND b = 2))
1 (a >= 0 AND (b = 1 AND c = 1))
@parallel ab cd
22 ((a = 1 AND b = 2) OR (c = 3 AND d = 4))
12 ((c > 2 AND d = 1) OR (a = 1 AND b < 3))
02 ((b = 1 AND d = 1) OR (c = 2 AND d > 1))
10 ((a = 2 AND d = 4) OR (b < 2 AND d > 3))
1 ((a = 1 AND a = 2) OR (c = 4 AND b = 2))
- ((a < 1 AND a > 0) OR (b = 1 AND b > 1))
@shared abc acd
3 ((a = 1 AND c = 2) AND d >= 4)
2 ((a = 1 AND b < 2) AND c = 1)
0 ((c = 3 AND b = 1) AND d = 2)
0 ((b < 3 AND c < 7) AND d = 10)
3 ((c = 4 AND b = 1) AND a = 2)
1 ((a < 1 AND b = 2) AND c = 1)
@reverse abc cba
23 ((a = 3 OR c = 2) AND (b = 1 AND a = 3))
32 ((a = 1 OR c = 2) AND (b = 4 AND c = 2))
02 ((d = 1 OR a = 1) AND (b = 1 AND d > 0))
20 ((c = 2 OR b = 4) AND (b = 4 AND d < 3))
3 ((a = 1 OR c = 2) AND (b = 1 AND a > 1))
- ((b = 1 OR b = 2) AND (3 <= b AND d = 7))
@product ab
2121 ((a = 1 OR a = 2) AND (b = 1 OR c = 2))
2211 ((a = 1 OR a > 2) AND (b = 3 OR b < 8))
2100 ((a = 2 OR d = 3) AND (b = 2 OR c = 2))
0201 ((b = 1 OR c = 1) AND (d = 3 OR a = 4))
122 ((a = 1 OR b = 2) AND (a = 3 OR a = 1))
- ((a = 1 OR a = 2) AND (a > 2 OR a < 1))
@threeway ab bc cd
211 ((a = 1 AND b = 2) OR (b = 1 OR c > 2))
111 ((b = 1 AND d = 2) OR (a = 1 OR c < 2))
201 ((b = 1 AND c = 2) OR (d = 1 OR a = 3))
010 ((d = 1 AND d < 3) OR (a > 2 OR d > 1))
11 ((a < 2 AND a > 1) OR (b < 3 OR c = 4))
211 ((c = 1 AND d < 2) OR (a = 1 OR b = 2))
@nested abcd
43 (a = 1 AND (b = 2 AND ((c = 3 OR c > 4) AND d = 1)))
21 (a = 1 AND (d = 2 AND ((b = 3 OR c > 4) AND d = 2)))
40 (b = 2 AND (c = 3 AND ((a = 1 OR d > 0) AND d = 4)))
01 (d = 1 AND (c = 2 AND ((b = 1 OR a > 1) AND b = 1)))
4 (a = 1 AND (b = 2 AND ((a > 1 OR c = 3) AND d = 1)))
- (a = 1 AND (b = 2 AND ((a > 1 OR b > 3) AND d = 1)))
@ladder a ab abc
31 (((a = 1 AND b = 1) AND c = 1) OR a > 1)
21 (((a = 1 AND b < 2) AND c = 2) OR a = 3)
30 (((a = 1 AND b = 2) AND c < 1) OR d = 1)
01 (((b = 1 AND c = 2) AND d > 1) OR a = 2)
0 (((a = 1 AND a > 1) AND b = 2) OR c = 1)
11 (((a = 1 AND d = 3) AND c = 1) OR a = 3)
@fork abc bda dac
3122 ((a = 1 OR d = 2) AND ((b = 1 AND c = 1) OR a = 1))
3222 ((b = 1 OR a > 2) AND ((d = 1 AND a = 3) OR d = 2))
1011 ((c = 1 OR a > 2) AND ((b = 2 AND c = 1) OR c = 1))
2120 ((a = 1 OR c = 2) AND ((b = 2 AND d > 0) OR c = 2))
21 ((d = 1 OR d = 2) AND ((a = 1 AND d = 1) OR d = 2))
- ((a = 1 OR a = 2) AND ((a = 3 AND c = 1) OR a > 2))
@window dabc
33 (((d > 2 AND 4 > d) OR d = 6) AND (a = 1 AND (b > 3 AND c = 1)))
14 (((d >= 2 AND d < 4) OR d = 1) AND (a = 1 AND (b = 3 AND c = 1)))
04 (((a >= 2 AND a <= 2) OR d = 1) AND (a = 2 AND (b = 3 AND c = 1)))
10 (((d > 0 AND d < 3) OR c = 1) AND (a = 2 AND (b = 3 AND c = 1)))
4 (((d > 0 AND d < 2) OR a = 1) AND (a = 2 AND (b = 3 AND c = 1)))
- (((d > 0 AND d < 1) OR a = 1) AND (a = 2 AND (b = 3 AND c = 1)))
@cube ab ca
22221212 (((a = 1 OR c = 2) AND (b = 1 OR b = 2)) AND (d = 1 OR a = 1))
22221111 (((a = 1 OR a > 2) AND (b = 1 OR b = 2)) AND (d = 1 OR d = 2))
22220202 (((a = 1 OR d = 2) AND (b = 1 OR b = 2)) AND (d = 2 OR a = 1))
02021212 (((d = 1 OR a > 2) AND (b = 1 OR b = 2)) AND (d = 1 OR a = 3))
22 (((a = 1 OR a = 2) AND (a = 2 OR a = 1)) AND (b = 1 OR a = 3))
- (((a = 1 OR a = 2) AND (a = 3 OR a = 4)) AND (b = 1 OR c = 3))
@cascade acbd db
431 (a = 1 AND ((c = 2 AND (b = 3 AND d = 4)) OR ((c = 1 AND b > 2) OR d = 1)))
212 (d = 1 AND ((b = 1 AND (a = 2 AND c > 4)) OR ((a = 1 AND d = 1) OR b > 1)))
420 (c = 1 AND ((a = 1 AND (b = 2 AND d = 3)) OR ((d = 2 AND b = 3) OR b = 1)))
021 (b = 2 AND ((c = 1 AND (b = 2 AND c > 0)) OR ((d = 1 AND c = 2) OR a = 1)))
21 (a = 1 AND ((a = 2 AND (b = 1 AND c = 3)) OR ((c = 1 AND d = 2) OR b = 1)))
- (a = 1 AND ((a = 3 AND (b = 1 AND c = 2)) OR ((a > 1 AND c = 2) OR a < 1)))
"""

_GUARDS = {
    "sum": ("a + b = 2", "3 > b + c", "a + d < 4", "c + d >= 5"),
    "membership": ("a IN (1,2)", "b IN (3,4)", "c IN (4,5,6)", "d IN (7,8)"),
    "ordering": ("a = 1 ORDER BY b", "c < 3 ORDER BY d DESC",
                 "b = 1 ORDER BY a, c", "d = 4 ORDER BY a ASC"),
    "projection": ("a = 3", "b > 1", "c <= 3", "d = 2"),
}


def cases() -> list[dict]:
    rows = []

    def add(family, split, indexes, label, predicate, projection="*"):
        uid = f"mosaic_{len(rows)+1:03}"
        head = "CREATE TABLE paints (a INT NOT NULL, b INT NOT NULL, c INT NOT NULL, d INT NOT NULL);\n"
        for n, keys in enumerate(indexes):
            head += f"CREATE INDEX brush{n} ON paints ({', '.join(keys)});\n"
        head += f"SELECT {projection} FROM "
        start = len(head.encode())
        expected = ("unknown" if label == "?" else "empty" if label == "-"
                    else "uncovered" if "0" in label else "covered")
        rows.append(dict(id=uid, file=uid+".sql", source=head+"paints WHERE "+predicate+";\n",
                         start=start, end=start+6, family=family, split=split,
                         group="protection" if label == "?" else "regular",
                         expected=expected, prefixes=[int(x) for x in label if x.isdigit()]))

    for line in _BANK.strip().splitlines():
        if line.startswith("@"):
            family, *indexes = line[1:].split()
            split = "calibration" if len(rows) < 72 else "heldout"
        else:
            label, predicate = line.split(" ", 1)
            add(family, split, indexes, label, predicate)
    for i, (family, guards) in enumerate(_GUARDS.items()):
        for col, predicate in zip("abcd", guards):
            add(family, "calibration" if i < 2 else "heldout", ["ab", "cd"], "?",
                predicate, col if family == "projection" else "*")
    return rows
