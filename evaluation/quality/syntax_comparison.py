"""Offline painting lesson fixtures and paired Inspector comparison."""
import argparse
import hashlib
import json
import statistics
import time
from pathlib import Path

EXT = "java js ts tsx ets py go c cpp rs sql".split()
SIZES = (512, 6144, 18432)
FACTS = "syntax,symbols,value"
ROUNDS = 24


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def lesson(ext, size):
    header = {"go": "package palette\n", "java": "class Palette {\n"}.get(ext, "")
    tail = "}\n" if ext == "java" else ""
    if ext == "tsx":
        header = "const swatch = <span>ink</span>;\n"
    i = 0
    while len(header) < size:
        name = f"shade{i}"
        kind = {"js": "function", "ts": "function", "tsx": "function",
                "ets": "function", "rs": "fn", "go": "func"}.get(ext, "int")
        result = {"ts": ": number", "tsx": ": number", "ets": ": number",
                  "rs": " -> i32", "go": " int"}.get(ext, "")
        decl = {"js": "let", "ts": "let", "tsx": "let", "ets": "let",
                "go": "var", "rs": "let mut"}.get(ext, "int")
        part = (f"{kind} {name}(){result} {{\n    {decl} tone = 17;\n"
                "    tone = tone + 2;\n    return tone;\n}\n")
        if ext == "py":
            part = f"def {name}():\n    tone = 17\n    tone = tone + 2\n    return tone\n"
        if ext == "sql":
            part = f"SELECT tone + 2 AS {name}\n    FROM (SELECT 17 AS tone) AS paint;\n"
        header += part
        i += 1
    return (header + tail).encode()


def locations(data):
    import re
    return [m.start() for m in re.finditer(rb"\b(?:17|28|39|46)\b", data)]


def edit(data, wide=False):
    points = locations(data)
    if wide:
        return data[:points[0]] + b"39" + data[points[0]+2:points[-1]] + b"46" + data[points[-1]+2:]
    p = points[len(points)//2]
    return data[:p] + b"28" + data[p+2:]


def cases(ext):
    path = "Palette." + ext
    base = lesson(ext, SIZES[1])
    local = edit(base)
    sign = {"py": "#", "sql": "--"}.get(ext, "//")
    ink = (sign + " 水彩 🎨\n").encode() + local
    lines = ink.replace(b"\n", b"\r\n")
    indent = lines.replace(b"    ", b"        ")
    broken = indent + (b"SELECT (" if ext == "sql" else b"(")
    for key, parent, data in [
        ("start", None, base), ("local", "start", local), ("ink", "local", ink),
        ("lines", "ink", lines), ("indent", "lines", indent), ("same", "indent", indent),
        ("broken", "same", broken), ("fixed", "broken", indent),
        ("lf", "fixed", indent.replace(b"\r\n", b"\n")),
        ("wide", "start", edit(base, True)), ("reverse", "local", base),
        ("add", "wide", local), ("drop", "add", ink),
    ]:
        files = {path: data}
        if key == "add":
            files["Brush." + ext] = lesson(ext, 512).replace(b"Palette", b"Brush").replace(b"shade", b"brush")
        yield key, parent, files


def probes(data):
    pts = locations(data)
    mid = pts[len(pts)//2]
    return [(p, p+2) for p in (pts[0], mid, pts[-1])] + [(mid, mid+1)]


def tree(node):
    return (node.type, node.kind_id, node.start_byte, node.end_byte,
            tuple(node.start_point), tuple(node.end_point), node.is_named,
            node.is_missing, node.is_extra, node.is_error, node.has_error,
            node.text.hex() if not node.child_count else None,
            [(node.field_name_for_child(i), tree(n)) for i, n in enumerate(node.children)])


def check(ok, label):
    if not ok:
        raise ValueError(str(label))


def observe(view, files, broken):
    ev = view.evaluator
    check(set(ev.files()) == set(files), "file list")
    result = {}
    for path, data in files.items():
        root = ev.root_of(path)
        check((root.has_error == broken if root is not None else broken and ev.source_error(path)), (path, broken, ev.source_error(path)))
        spans = probes(data)
        exact = [ev.has_exact_node(path, *s) for s in spans]
        check(broken or exact == [True]*3+[False], (path, exact))
        replies = view.at_many(path, spans, facts=FACTS)
        token = data.index(b"tone")
        more = [(token, token+4), spans[0]]
        if path.endswith(".go"):
            start = data.index(b"tone = tone + 2")
            more.append((start, start+15))
        replies += view.at_many(path, more, facts="syntax,symbols,state,assignment_pairs")
        result[path] = [ev.language_of(path), ev.source_error(path), exact, tree(root) if root is not None else None, replies]
    return encode(result)


def fingerprint(blob):
    return hashlib.sha256(blob).hexdigest()


def quality(Inspector, options):
    for ext in EXT:
        saved = {}
        for key, parent, files in cases(ext):
            current = (saved[parent][0].updated(files) if parent else Inspector(files, **options))
            oracle = observe(Inspector(files), files, key == "broken")
            actual = observe(current, files, key == "broken")
            saved[key] = current, files, fingerprint(actual)
            yield [ext, key, digest({k: fingerprint(v) for k, v in files.items()}),
                   fingerprint(oracle), fingerprint(actual)]
            check(oracle == actual, (ext, key))
            if parent:
                old, sources, before = saved[parent]
                check(fingerprint(observe(old, sources, parent == "broken")) == before, (ext, parent))
        for key, (old, sources, before) in saved.items():
            after = fingerprint(observe(old, sources, key == "broken"))
            yield [ext, "retain-" + key, before, before, after]
            check(before == after, (ext, key))


def cells():
    return [(ext, size, wide) for ext in EXT for size in SIZES for wide in (False, True)]


def costs(Inspector, options):
    for idx, (ext, size, wide) in enumerate(cells()):
        path = "Palette." + ext
        data = lesson(ext, size)
        new = {path: edit(data, wide)}
        spans = probes(new[path])
        parents = [Inspector({path: data}), Inspector({path: data}, **options)]
        for old in parents:
            old.at_many(path, probes(data), facts=FACTS)
        reference = Inspector(new)
        check(not reference.evaluator.root_of(path).has_error, path)
        gold = encode(reference.at_many(path, spans, facts=FACTS))
        for r in range(-1, ROUNDS):
            elapsed, answers = [0, 0], [None, None]
            for arm in ((0, 1) if (r+idx)%2 == 0 else (1, 0)):
                start = time.perf_counter_ns()
                view = parents[arm].updated(new)
                ans = view.at_many(path, spans, facts=FACTS)
                elapsed[arm] = time.perf_counter_ns() - start
                answers[arm] = encode(ans)
                del view, ans
            if r >= 0:
                unknown = sum(not f["complete"] for row in json.loads(gold) for f in row["facts"].values())
                yield [ext, size, wide, r, len(data), *elapsed, unknown,
                       fingerprint(gold), *map(fingerprint, answers)]
            check(gold == answers[0] == answers[1], (ext, size, wide, r))


def trace(Inspector, options):
    from unittest.mock import patch
    from jstring import syntax_edits
    original = syntax_edits.reparse
    events = []

    def counted(parser, tree, old, new):
        value = original(parser, tree, old, new)
        events.append(value is not None)
        return value

    with patch.object(syntax_edits, "reparse", counted):
        for ext, size, wide in cells():
            path = "Palette." + ext
            data = lesson(ext, size)
            parent = Inspector({path: data}, **options)
            events.clear()
            parent.updated({path: edit(data, wide)})
            yield [ext, size, wide, len(events), sum(events)]


def summarize(lines):
    rows = iter(map(json.loads, lines))
    mode = next(rows)
    check(mode in ("baseline", "candidate"), mode)
    count = 0
    for ext in EXT:
        for prefix in ("", "retain-"):
            for key, _, files in cases(ext):
                row = next(rows)
                check(len(row) == 5 and row[:2] == [ext, prefix+key] and row[3] == row[4], row)
                if not prefix:
                    check(row[2] == digest({k: fingerprint(v) for k, v in files.items()}), key)
                count += 1
    report = []
    for cell in cells():
        pairs = []
        for r in range(ROUNDS):
            row = next(rows)
            check(len(row) == 11 and row[:4] == [*cell, r] and row[8] == row[9] == row[10]
                  and min(row[5:7]) > 0 and 3 <= row[7] <= 12, row)
            pairs.append(row)
        report.append(dict(cell=cell, bytes=row[4], incomplete=row[7], partial_range_facts=3,
                           median_ns=[statistics.median(p[i] for p in pairs) for i in (5, 6)],
                           ratio=statistics.median(p[5]/p[6] for p in pairs)))
    check(not list(rows), "unexpected records")
    return dict(mode=mode, comparisons=count, pairs=len(report)*ROUNDS, costs=report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["baseline", "candidate", "trace", "summary"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.mode != "summary":
        from jstring import Inspector
        options = {} if args.mode == "baseline" else dict(incremental_syntax=True)
        with args.file.open("x") as out:
            print(json.dumps(args.mode), file=out)
            for run in ([trace] if args.mode == "trace" else [quality, costs]):
                for row in run(Inspector, options):
                    print(json.dumps(row), file=out, flush=True)
    if args.mode != "trace":
        with args.file.open() as stream:
            print(json.dumps(summarize(stream), indent=2))


if __name__ == "__main__":
    main()
