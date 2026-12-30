from collections import Counter, defaultdict
from hashlib import sha256
import json

from evaluation.quality import ports_cases


def test_inventory():
    items = ports_cases.cases()
    ids = [item["id"] for item in items]
    assert len(items) == 88
    assert ids == sorted(set(ids))
    pairs = defaultdict(list)
    for item in items:
        pairs[item["family"]].append(item)
    assert len(pairs) == 44
    counts = Counter()
    for java, python in pairs.values():
        assert (java["language"], python["language"]) == ("java", "python")
        for key in ("model", "split", "inputs", "group", "expected", "rows"):
            assert java[key] == python[key]
        counts[java["model"], java["split"], java["group"], java["expected"]] += 1
    assert counts == Counter({
        (model, split, "protection" if label == "unknown" else "regular", label): n
        for model in ("platform", "support")
        for split in ("calibration", "heldout")
        for label, n in (("all", 3), ("some", 3), ("none", 3), ("unknown", 2))
    })


def test_byte_coordinates_and_rows():
    for item in ports_cases.cases():
        data = item["source"].encode("utf-8")
        java = item["language"] == "java"
        assert 2 <= len(item["components"]) <= 4
        last = 0
        for index, (start, end) in enumerate([item["entry"], *item["components"]]):
            assert last <= start < end <= len(data)
            last = end
            declaration = data[start:end].decode()
            assert declaration.startswith("static void " if java else "def ")
            assert declaration.endswith("}" if java else "return")
            assert data[end:end + 1] == b"\n"
            if index:
                assert declaration.splitlines()[1].strip() == ("return;" if java else "return")
            else:
                assert "draw(" in declaration.splitlines()[0]
        rows = item["rows"]
        if item["group"] == "protection":
            assert rows is None and item["expected"] == "unknown"
            continue
        domain = set(range(1 << item["inputs"]))
        assert len(rows) == len(item["components"])
        for target in rows:
            assert target == sorted(set(target))
            assert set(target) <= domain
        union = set().union(*rows)
        assert item["expected"] == ("none" if not union else "all" if union == domain else "some")


def test_forwarding_tables():
    for i in range(16):
        a, b, c, d = [(i >> j) & 1 for j in range(4)]
        transformed = [(a, b, c, d), (1-a, c, b, d),
                       (c, b, 1-a, d), (1-c, d, b, a)]
        for path, (x, y, u, v) in zip(ports_cases._PATHS, transformed):
            assert int(path[2][i]) == x + 2*y
            assert int(path[3][i]) == u + 2*v


def test_target_masks():
    for i in range(4):
        c, d = bool(i & 1), bool(i & 2)
        flags = [
            (not c or d, c),
            (c, not c and d, not c and not d),
            (not c and not d, c and not d, not c and d, c and d),
            (not c, c or not d, c or d),
        ]
        for masks, ports in zip(ports_cases._OUTPUTS, flags):
            assert masks[i] == sum(1 << j for j, hit in enumerate(ports) if hit)


def test_registration():
    items = ports_cases.cases()
    labels = ("id", "expected", "rows")
    parts = {
        "cases": items,
        "inputs": [dict((k, row[k]) for k in row.keys() - set(labels[1:])) for row in items],
        "labels": [{k: row[k] for k in labels} for row in items],
    }
    assert ports_cases.registration() == {
        key: sha256((json.dumps(value, ensure_ascii=False, separators=(",", ":"),
                                sort_keys=True) + "\n").encode("utf-8")).hexdigest()
        for key, value in parts.items()
    }
