"""Check the source fixture contract without loading a language analyzer."""

import hashlib
import json
from collections import Counter, defaultdict

from evaluation.quality.sprig_cases import cases, registration


def test_sprig_partitions():
    rows = cases()
    ids = [r["id"] for r in rows]
    assert ids == sorted(set(ids))
    languages = "java python javascript typescript tsx arkts c cpp go rust".split()
    counts = Counter((r["language"], r["split"], r["group"], r["expected"]) for r in rows)
    assert counts == {
        (lang, split, group, label): count
        for lang in languages
        for split in ("calibration", "heldout")
        for group, label, count in (
            ("regular", "parameter-component", 6),
            ("regular", "literal-only", 6),
            ("protection", "unknown", 3),
        )
    }
    families = defaultdict(list)
    for row in rows:
        families[row["family"]].append(row)
    assert len(families) == 30
    for family in families.values():
        assert len({r["split"] for r in family}) == 1
        assert sorted(r["language"] for r in family) == sorted(languages)


def test_sprig_occurrences():
    repeated_value = False
    for row in cases():
        data = row["source"].encode()
        assert not any(mark in row["source"] for mark in ("@", "«", "»"))
        start, end = row["start"], row["end"]
        assert 0 <= start < end <= len(data)
        leaves = row["leaves"]
        if row["group"] == "protection":
            assert leaves is None
            continue
        assert data[:start].endswith(b"draw(") and data[end:].startswith(b")")
        assert leaves and leaves == [list(span) for span in sorted(set(map(tuple, leaves)))]
        numbers = []
        params = []
        for left, right in leaves:
            assert 0 <= left < right <= len(data)
            token = data[left:right]
            if token.isdigit():
                numbers.append(token)
            else:
                assert token in (b"width", b"height")
                assert left == data.index(token, data.index(b"paint("))
                params.append(token)
        assert bool(params) == (row["expected"] == "parameter-component")
        repeated_value |= len(numbers) > len(set(numbers))
    assert repeated_value


def test_sprig_registration():
    rows = cases()
    labels = ("id", "expected", "leaves")
    views = {
        "cases": rows,
        "inputs": [{k: r[k] for k in r.keys() - set(labels[1:])} for r in rows],
        "labels": [{k: r[k] for k in labels} for r in rows],
    }
    expected = {}
    for name, view in views.items():
        content = json.dumps(view, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
        expected[name] = hashlib.sha256(content.encode("utf-8") + b"\n").hexdigest()
    assert registration() == expected
