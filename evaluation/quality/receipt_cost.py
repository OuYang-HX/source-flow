"""Isolate parsing and input consistency checks from Git I/O and fact evaluation."""
import io
from statistics import median
from time import perf_counter_ns

from jstring.git_snapshot import GitPair
from jstring.records import _records
from jstring.review_receipt import completed_side, validate
from .branch_cost import _digest, _compact
from .replay import _check

PROFILES = {"small": (4, 1024, 1), "many": (256, 16384, 4)}


def fixture(profile):
    count, length, marks = PROFILES[profile]
    files, raw, refs = [], [], []
    for i, commit in enumerate(("1" * 40, "2" * 40)):
        sources, hits = {}, []
        for n in range(count):
            key = f"sheet{n}.py"
            body = bytearray()
            for j in range(marks):
                text = str(10 + j + i)
                pos = len(body) + 5
                body.extend(f"draw({text})\n".encode())
                hits.append(dict(file=key, ruleId="draw", text=text,
                                 range=dict(byteOffset=dict(start=pos, end=pos+len(text)))))
            body.extend(b"#")
            sources[key] = bytes(body).ljust(length, b".")
        files.append(sources)
        data = b"".join(map(_compact, hits))
        raw.append(data)
        refs.append(completed_side(commit, sources, data, "a" * 64))
    pair = GitPair(refs[0]["commit"], refs[1]["commit"], *files)
    token = _compact(dict(schemaVersion=1, before=refs[0], after=refs[1]))
    info = dict(sourceBytes=2 * count * length, records=2 * count * marks, files=count,
                receiptBytes=len(token), receiptSha256=_digest(refs), recordBytes=sum(map(len, raw)))
    return info, pair, raw, token


def _trial(pair, raw, token, checked):
    start = perf_counter_ns()
    a, b = (list(_records(io.StringIO(data.decode("utf-8")))) for data in raw)
    if checked:
        result = validate(token, pair, before=raw[0], after=raw[1], before_rows=a, after_rows=b)
    elapsed = perf_counter_ns() - start
    if checked:
        _check(result == dict(schemaVersion=1, status="consistent", sides=2), "incomplete receipt")
    return elapsed, len(a) + len(b)


def _order(i):
    return ["checked", "plain"] if i % 2 else ["plain", "checked"]


def measure(engine):
    groups = {}
    for profile in PROFILES:
        info, pair, raw, token = fixture(profile)
        rows = []
        for i in range(24):
            order = _order(i)
            item = dict(order=order)
            for key in order:
                item[key], n = _trial(pair, raw, token, key == "checked")
                _check(n == info["records"], "wrong record count")
            rows.append(item)
        groups[profile] = dict(info=info, rows=rows)
    return dict(engine=engine, groups=groups)


def summary(data, engine):
    _check(set(data) == {"engine", "groups"} and data["engine"] == engine
           and set(data["groups"]) == set(PROFILES), "invalid receipt run")
    result = {}
    for key, group in data["groups"].items():
        rows = group["rows"]
        _check(set(group) == {"info", "rows"} and group["info"] == fixture(key)[0] and len(rows) == 24,
               "invalid receipt workload")
        for i, item in enumerate(rows):
            _check(item["order"] == _order(i) and set(item) == {"plain", "checked", "order"} and
                   all(type(item[name]) is int and item[name] > 0 for name in item["order"]), "invalid timing")
        result[key] = dict(**group["info"], pairs=len(rows), medianPlainNs=median(r["plain"] for r in rows),
                           medianCheckedNs=median(r["checked"] for r in rows),
                           medianAddedNs=median(r["checked"]-r["plain"] for r in rows))
    return dict(rawSha256=_digest(data), groups=result)
