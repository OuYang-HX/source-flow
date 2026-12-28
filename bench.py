"""Small in-memory benchmark, excluding Python startup, I/O and ast-grep."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from jstring import Evaluator


def fixture(*, home_page=False):
    sources = {"Text.java": b'''class Text {
        static final String PREFIX = "Page ";
        static String frame(String s) { return "[" + s + "]"; }
    }'''}
    if home_page:
        sources["Home.java"] = b'class Home { static final String PREFIX = "Home "; }'
    queries = {}
    for i in range(200):
        path = f"Page{i}.java"
        src = bytearray(f'class Page{i} {{ void show(String s) {{}} void draw() {{'.encode())
        owner = "Home" if home_page and i == 0 else "Text"
        src.extend(f'String label = {owner}.PREFIX + "{i}";'.encode())
        queries[path] = []
        for k in range(10):
            src.extend(b"\nshow(")
            expr = f'Text.frame(label + "/{k}")'
            queries[path].append((len(src), len(src) + len(expr), expr))
            src.extend(expr.encode() + b");")
        sources[path] = bytes(src + b"\n}}")
    return sources, queries


def linked_fixture():
    folder = Path(__file__).resolve().parent / "examples" / "linked"
    rows = [json.loads(line) for line in (folder / "matches.ndjson").read_text(encoding="utf-8").splitlines()]
    files = {"examples/linked/" + p.relative_to(folder).as_posix(): p.read_bytes()
             for p in folder.glob("*/*") if p.is_file()}
    sources = {}
    queries = defaultdict(list)
    for i in range(50):
        prefix = f"copy{i}/"
        sources.update({prefix + path: data for path, data in files.items()})
        for row in rows:
            expr = row["metaVariables"]["single"]["TITLE"]
            span = expr["range"]["byteOffset"]
            queries[prefix + row["file"]].append((span["start"], span["end"], expr["text"]))
    return sources, queries


def review_fixture(linked):
    """Only a dependency changes. The selected expressions stay byte-identical."""
    if linked:
        before, queries = linked_fixture()
        path = "copy0/examples/linked/py/labels.py"
        old, new = "今日".encode(), "明日".encode()
    else:
        before, queries = fixture(home_page=True)
        path = "Home.java"
        old, new = b'"Home "', b'"Welcome "'
    after = {**before, path: before[path].replace(old, new)}
    records = []
    for file, batch in queries.items():
        for start, end, text in batch:
            # Model an expression-only match with one exact TITLE capture.
            expr = {"text": text, "range": {"byteOffset": {"start": start, "end": end}}}
            records.append(dict(expr, file=file, ruleId="label",
                                metaVariables={"single": {"TITLE": expr}}))
    return before, after, records


def bench_review(linked):
    from jstring.review import review
    from jstring.review_context import context_json

    before, after, records = review_fixture(linked)
    runs = []
    for _ in range(8):
        start = perf_counter()
        report = review(before, after, records, captures="TITLE")
        compared = perf_counter()
        packet = context_json(report, max_bytes=65536)
        end = perf_counter()
        summary = report["summary"]
        assert summary["total"] == len(records)
        assert len(report["changedFiles"]) == 1 and not report["sourceErrors"]
        expected = ({"impacted": 1, "unchanged": 549, "unresolved": 250} if linked
                    else {"impacted": 10, "unchanged": 1990})
        assert summary["byStatus"] == expected
        assert expected["unchanged"] == len(records) - summary["needsReview"]
        assert len(packet) <= 65536
        runs.append((compared - start, end - compared, end - start))
        del report
    context = json.loads(packet)
    included, omitted = len(context["items"]), context["omitted"]
    assert included + omitted == summary["needsReview"]
    print(f"{len(after)} files, {sum(map(len, after.values()))} head bytes, "
          f"one dependency changed, {len(records)} queries, median of 7 after warmup")
    print(f"{summary['byStatus']}, {summary['needsReview']} need review")
    print(f"{len(packet)} context bytes, {included} included, {omitted} omitted")
    for label, times in zip(("review incl. snapshots", "context JSON", "total"), zip(*runs[1:])):
        print(f"{label}: {1000 * median(times):.1f} ms")


def unit_fixture():
    templates = {
        "java": """class Panel{id} {{
    int label{id}(int width) {{ return width; }}
    int draw{id}(boolean compact) {{
        int pad = 4;
        int width = pad * 2;
        if (compact) {{ return width; }}
        return label{id}(width);
    }}
}}
""",
        "js": """function label{id}(width) {{ return width; }}
function draw{id}(compact) {{
    const pad = 4;
    const width = pad * 2;
    if (compact) {{ return width; }}
    return label{id}(width);
}}
""",
        "py": """def label{id}(width):
    return width

def draw{id}(compact):
    pad = 4
    width = pad * 2
    if compact:
        return width
    return label{id}(width)
""",
    }
    before = {f"Panel{i}.{ext}": template.format(id=i).encode()
              for i in range(50) for ext, template in templates.items()}
    after = {f: data.replace(b"pad = 4", b"pad = 6") if f.startswith("Panel0.") else data
             for f, data in before.items()}
    queries = {}
    for file, data in after.items():
        start, last = data.index(b"pad * 2"), data.rindex(b"width")
        queries[file] = [(start, start + 7), (last, last + 5)]
    return before, after, queries


def bench_units():
    """Time structure review and an independent set of local expression queries."""
    from jstring import Inspector
    from jstring.review import review

    before, after, queries = unit_fixture()
    runs = []
    for _ in range(8):
        start = perf_counter()
        report = review(before, after)
        compared = perf_counter()
        inspector = Inspector(after)
        results = {file: inspector.at_many(file, batch, facts="value")
                   for file, batch in queries.items()}
        end = perf_counter()
        summary = report["summary"]
        assert not report["sourceErrors"] and len(report["changedFiles"]) == 3
        assert summary == {"total": 300, "needsReview": 3, "byStatus": {"changed": 3, "unchanged": 297}}
        assert {item["file"] for item in report["items"] if item["needsReview"]} == set(report["changedFiles"])
        for file, rows in results.items():
            expected = 12 if file in report["changedFiles"] else 8
            assert len(rows) == 2
            for row in rows:
                fact = row["facts"]["value"]
                assert fact["complete"] and fact["kind"] == "integer" and fact["value"] == expected
        runs.append((compared - start, end - compared))
        del inspector, results, report
    print(f"{len(after)} Java, JS and Python files, 3 changed, median of 7 after warmup")
    print(f"{summary['byStatus']}, {summary['needsReview']} need review")
    for label, times in zip(("unit review incl. snapshots", "300 local values incl. head snapshot"),
                            zip(*runs[1:])):
        print(f"{label}: {1000 * median(times):.1f} ms")


def interproc_fixture():
    """Two numeric expressions and one independent row update per file."""
    templates = {
        "py": ("""def scale(n):
    return n * 2

def pad(n):
    return scale(n) + 1

def width():
    return ({first}) + ({second})

def identity(x):
    return x

""", """def apply():
    row = {}
    mirror = identity(row)
    mirror["width"] = 3
    return row""", "\n"),
        "ts": ("""type Row = {{ width?: number }};
function scale(n: number): number {{ return n * 2; }}
function pad(n: number): number {{ return scale(n) + 1; }}
export function width() {{ return ({first}) + ({second}); }}
function identity(x: Row): Row {{ return x; }}
""", """function apply() {
    const row: Row = {};
    const mirror = identity(row);
    mirror.width = 3;
    return row;
}""", "\n"),
        "java": ("""package ui{id};
class Row {{ int width; }}
class Panel{id} {{
    static int scale(int n) {{ return n * 2; }}
    static int pad(int n) {{ return scale(n) + 1; }}
    static int width() {{ return ({first}) + ({second}); }}
    static Row identity(Row x) {{ return x; }}
    """, """static Row apply() {
        Row row = new Row();
        Row mirror = identity(row);
        mirror.width = 3;
        return row;
    }""", "\n}\n"),
    }
    sources, queries, expected = {}, {"interproc": {}, "aliases": {}, "parameters": {}}, {}
    for i in range(50):
        expressions = (f"pad({i}) + 1", f"pad({i + 1}) + 1")
        for ext, (template, unit, suffix) in templates.items():
            file = f"Panel{i}.{ext}"
            prefix = template.format(id=i, first=expressions[0], second=expressions[1])
            sources[file] = (prefix + unit + suffix).encode()
            queries["interproc"][file] = [(prefix.index(expr), prefix.index(expr) + len(expr))
                                           for expr in expressions]
            queries["aliases"][file] = [(len(prefix), len(prefix) + len(unit))]
            start = prefix.rindex("scale(n)")
            queries["parameters"][file] = [(start, start + len("scale(n)"))]
            expected[file] = [2 * i + 2, 2 * i + 4]
    return sources, queries, expected


def bench_interproc():
    """Each analysis gets a fresh snapshot, then repeats the exact same batch."""
    from jstring import Inspector
    from jstring.review import review

    sources, queries, expected = interproc_fixture()
    print(f"{len(sources)} Java, TypeScript and Python files, {sum(map(len, sources.values()))} bytes, "
          "median of 7 after warmup")
    for name, batches in queries.items():
        runs = []
        for _ in range(8):
            start = perf_counter()
            inspector = Inspector(sources)
            parsed = perf_counter()
            cold = {f: inspector.at_many(f, batch, facts=name) for f, batch in batches.items()}
            queried = perf_counter()
            warm = {f: inspector.at_many(f, batch, facts=name) for f, batch in batches.items()}
            end = perf_counter()
            assert warm == cold
            for file, rows in cold.items():
                facts = [r["facts"][name] for r in rows]
                assert len(facts) == len(batches[file]) and all(f["complete"] for f in facts), (file, facts)
                if name == "interproc":
                    assert [f["value"] for f in facts] == expected[file]
                    assert all(f["kind"] == "integer" and len(f["calls"]) == 2 for f in facts)
                elif name == "parameters":
                    assert facts[0]["valueParameters"] == [0] and len(facts[0]["calls"]) == 1
                    assert not facts[0]["unusedParameters"] and not facts[0]["conditionParameters"]
                else:
                    assert any(pair["relation"] == "must" for pair in facts[0]["pairs"])
                    assert len(facts[0]["mutations"]) == 1
            runs.append((parsed - start, queried - parsed, queried - start, end - queried))
            del inspector, cold, warm
        print(f"{name}, {sum(map(len, batches.values()))} queries")
        labels = ("snapshot", "cold queries", "cold incl. snapshot", "warm queries")
        for label, times in zip(labels, zip(*runs[1:])):
            print(f"{label}: {1000 * median(times):.1f} ms")


    # The selected functions do not change. Only their helpers switch from
    # returning a supplied object to returning a new object.
    head, records = dict(sources), []
    for file, [(start, end)] in queries["aliases"].items():
        if file.startswith("Panel0."):
            new = b"new Row()" if file.endswith(".java") else b"{}"
            head[file] = sources[file].replace(b"return x", b"return " + new)
        text = sources[file][start:end]
        offset = head[file].index(text)
        selected = dict(text=text.decode(), range={"byteOffset": {"start": offset, "end": offset + len(text)}})
        records.append(dict(selected, file=file, ruleId="preview",
                            metaVariables={"single": {"UNIT": selected}}))
    times = []
    for _ in range(8):
        start = perf_counter()
        result = review(sources, head, records, captures="UNIT", facts="aliases")
        times.append(perf_counter() - start)
        assert result["summary"]["byStatus"] == {"unchanged": 147, "impacted": 3}, result["summary"]
        assert {i["file"] for i in result["items"] if i["needsReview"]} == set(result["changedFiles"])
        del result
    print("alias review, 150 function captures, 3 changed dependencies")
    print(f"review incl. snapshots: {1000 * median(times[1:]):.1f} ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linked", action="store_true", help="use the linked non-Java examples")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--updated", action="store_true",
                      help="alternate a trailing newline in one file and reuse unchanged trees")
    mode.add_argument("--review", action="store_true",
                      help="compare two snapshots and encode review context, excluding Git")
    mode.add_argument("--units", action="store_true",
                      help="compare selected functions and separately time local value queries")
    mode.add_argument("--interproc", action="store_true",
                      help="time calls, parameter roles and object aliases on fresh and reused snapshots")
    args = parser.parse_args()
    linked = args.linked
    if args.interproc:
        if linked:
            parser.error("--interproc uses its own fixtures and cannot be combined with --linked")
        return bench_interproc()
    if args.units:
        if linked:
            parser.error("--units uses its own fixtures and cannot be combined with --linked")
        return bench_units()
    if args.review:
        return bench_review(linked)
    sources, queries = linked_fixture() if linked else fixture()
    current = Evaluator(sources) if args.updated else None
    changed = next(iter(sources))
    original = sources[changed]
    runs = []
    for iteration in range(8):
        if args.updated:
            sources[changed] = original if iteration % 2 else original + b"\n"
        start = perf_counter()
        evaluator = current.updated(sources) if current is not None else Evaluator(sources)
        indexed = perf_counter()
        values = [evaluator.at_many(file, batch) for file, batch in queries.items()]
        end = perf_counter()
        if linked:
            assert Counter(v.kind for batch in values for v in batch) == {
                "constant": 450, "finite": 100, "unknown": 250}
        else:
            for i, batch in enumerate(values):
                assert [v.values for v in batch] == [(f"[Page {i}/{k}]",) for k in range(10)]
        runs.append((indexed - start, end - indexed, end - start))
        if args.updated:
            current = evaluator
        del evaluator
    if args.updated:
        print("Updated snapshot: one file changed, all queries re-evaluated")
    print(f"{len(sources)} files, {sum(map(len, sources.values()))} bytes, "
          f"{sum(map(len, queries.values()))} queries, median of 7 after warmup")
    for label, times in zip(("snapshot", "index lookup + evaluate", "total"), zip(*runs[1:])):
        print(f"{label}: {1000 * median(times):.1f} ms")


if __name__ == "__main__":
    main()
