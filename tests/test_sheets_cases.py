import hashlib
import json
from collections import Counter

from evaluation.quality import sheets_cases


def test_inventory():
    rows = sheets_cases.cases()
    assert len(rows) == 60
    assert [r["id"] for r in rows] == sorted({r["id"] for r in rows})
    assert len({r["family"] for r in rows}) == 60
    assert len({r["source"] for r in rows}) == 60
    assert Counter((r["language"], r["model"], r["split"], r["group"], r["expected"])
                   for r in rows) == {
        (lang, model, split, group, label): count
        for lang, model in (("java", "holder"), ("go", "go-text"))
        for split in ("calibration", "heldout")
        for group, label, count in (("regular", "fixed", 6), ("regular", "varies", 6),
                                    ("protection", "unknown", 3))
    }


def test_row_shape():
    for row in sheets_cases.cases():
        assert set(row) == set(
            "id family model language file source start end inputs group split expected outputs".split()
        )
        assert row["file"].endswith("." + row["language"])
        raw = row["source"].encode("utf-8")
        assert raw[row["start"]:row["end"]] == b"tone"
        assert row["start"] == raw.rindex(b"tone")
        assert raw[:row["start"]].endswith(b"return ")
        assert 1 <= row["inputs"] <= 4
        params = row["source"].split("paint(", 1)[1].split(")", 1)[0]
        assert len(params.split(",")) == row["inputs"]
        values = row["outputs"]
        if row["group"] == "protection":
            assert values is None
            continue
        assert isinstance(values, list) and len(values) == 2 ** row["inputs"]
        assert all(v is None or isinstance(v, str) for v in values)
        reached = set(values) - {None}
        assert reached
        assert row["expected"] == ("fixed" if len(reached) == 1 else "varies")


def test_registration():
    rows = sheets_cases.cases()
    inputs = [r.copy() for r in rows]
    labels = [dict(id=r["id"], expected=r.pop("expected"), outputs=r.pop("outputs"))
              for r in inputs]
    result = sheets_cases.registration()
    assert set(result) == {"cases", "inputs", "labels"}
    for key, data in (("cases", rows), ("inputs", inputs), ("labels", labels)):
        encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        assert result[key] == hashlib.sha256(encoded.encode("utf-8") + b"\n").hexdigest()
