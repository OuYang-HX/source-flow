from collections import Counter

from evaluation.quality.paint_columns import _evaluate, cases, registration


def test_paint_columns_balance():
    rows = cases()
    ids = [row["id"] for row in rows]
    assert len(rows) == 64
    assert ids == sorted(set(ids))
    seen = set()
    for split in ("calibration", "heldout"):
        families = {r["family"] for r in rows if r["split"] == split}
        assert len(families) == 4 and seen.isdisjoint(families)
        seen.update(families)
        for family in families:
            counts = Counter(
                (r["group"], r["expected"]) for r in rows
                if r["split"] == split and r["family"] == family
            )
            assert counts == {
                ("regular", "changed"): 3,
                ("regular", "equal"): 3,
                ("protection", "unknown"): 2,
            }


def test_paint_columns_selection():
    for row in cases():
        assert (row["file"], row["language"]) == ("Sheet.sql", "sql")
        contexts, expressions = [], []
        for side in (row["before"], row["after"]):
            data = side["source"].encode("utf-8")
            start, end = side["start"], side["end"]
            assert 0 <= start < end <= len(data)
            contexts.append((data[:start], data[end:]))
            text = data[start:end].decode("ascii")
            expressions.append(text)
            line = next(s for s in side["source"].splitlines() if s.startswith("SELECT "))
            fields = line[7:].split(" FROM ")[0].rstrip(";").split(", ")
            assert 1 <= side["ordinal"] <= len(fields) <= 16
            assert fields[side["ordinal"] - 1].split(" AS ")[0] == text
            if row["group"] == "protection":
                assert side["value"] is None
                assert any(token in line for token in (" FROM ", "?", "shade"))
        assert contexts[0] == contexts[1]
        assert expressions[0] != expressions[1]
        if row["group"] == "regular":
            assert (row["expected"] == "equal") == (row["before"]["value"] == row["after"]["value"])


def test_paint_columns_integer_rules():
    assert _evaluate(-8, "/", 3) == -2
    assert _evaluate(-8, "%", 3) == -2
    assert _evaluate(8, "%", -3) == 2
    for op in "/%":
        assert _evaluate(7, op, 0) is None
    for op in "+-*/%":
        assert _evaluate(None, op, 2) is None
        assert _evaluate(2, op, None) is None


def test_paint_columns_registration():
    initial = registration()
    rows = cases()
    rows[0]["before"]["source"] = ""
    assert cases()[0]["before"]["source"]
    assert initial == registration()
    assert initial["count"] == 64
    for key in ("inputs_sha256", "labels_sha256"):
        assert len(bytes.fromhex(initial[key])) == 32
