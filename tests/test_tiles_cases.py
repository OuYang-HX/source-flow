"""Data checks only. No classroom source is run."""
from collections import defaultdict
import json
from pathlib import Path
from evaluation.quality.tiles_cases import frozen, registration, drawing, pattern


def test_tiles_cases():
    cases = frozen()
    assert cases == frozen()
    assert len(cases) == len({c["id"] for c in cases}) == len({c["file"] for c in cases}) == 324
    suites = defaultdict(list)
    for c in cases:
        assert set(c) == set("id language file source start end group layout truth".split())
        suites[c["id"].rsplit("-", 1)[0]].append(c)
        assert 0 <= c["start"] < c["end"] <= len(c["source"].encode())
        layout = c["layout"]
        assert set(layout) == {"width", "rows", "equal"}
        w, h, pairs = layout["width"], layout["rows"], layout["equal"]
        assert 2 <= w <= 6 and 1 <= h <= 5
        assert 1 <= len(pairs) <= 3 and pairs == sorted(pairs)
        assert len(set(map(tuple, pairs))) == len(pairs)
        assert all(0 <= i < j < w for i, j in pairs)
        t = c["truth"]
        if c["group"] == "protection":
            assert t is None
            continue
        assert c["group"] == "regular"
        v = t["values"]
        assert 1 <= len(v) <= 32 and all(type(x) is int and x >= 0 for x in v)
        chunks = [v[i:i+w] for i in range(0, len(v), w)]
        tail = chunks.pop() if len(chunks[-1]) < w else []
        bad = []
        for r, chunk in enumerate(chunks):
            for i, j in pairs:
                if chunk[i] != chunk[j]:
                    bad.append([r, i, j])
        assert t == dict(values=v, shortfall=len(range(len(v), w*h)),
                         surplus=len(range(w*h, len(v))), completeRows=len(chunks),
                         trailing=len(tail), misses=bad)
        if c["language"] == "sql":
            assert list(map(int, c["source"][7:-1].split(","))) == v
    assert len(suites) == 12
    for cases in suites.values():
        labels = [c["truth"] for c in cases if c["truth"] is not None]
        assert len(cases) == 27 and len(labels) == 24
        flags = {tuple(bool(t[x]) for x in ("shortfall", "surplus", "trailing", "misses"))
                 for t in labels}
        assert {(0,0,0,0), (1,0,0,0), (0,1,0,0), (0,0,0,1),
                (1,0,1,1), (0,1,1,1)} <= flags


def test_edit_history():
    # Independent state replay on abstract data, never rendered text.
    for k in range(24):
        for mode in ("value", "shared"):
            ops, (name, index), expected = drawing(k, mode, pattern(k)[1])
            rows = {}
            for dest, src in ops:
                if isinstance(dest, str):
                    if isinstance(src, str):
                        rows[dest] = rows[src][:] if mode == "value" else rows[src]
                    else:
                        rows[dest] = list(src)
                else:
                    rows[dest[0]][dest[1]] = (src if type(src) is int
                                               else rows[src[0]][src[1]])
            assert rows[name] == expected and 0 <= index < len(expected)


def test_registration():
    path = Path(__file__).resolve().parents[1] / "evaluation/quality/results/tiles_cases/registration.json"
    assert json.loads(path.read_text()) == registration()
