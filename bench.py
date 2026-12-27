"""Small in-memory benchmark, excluding Python startup, I/O and ast-grep."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

from jstring import Evaluator


def fixture():
    sources = {"Text.java": b'''class Text {
        static final String PREFIX = "Page ";
        static String frame(String s) { return "[" + s + "]"; }
    }'''}
    queries = {}
    for i in range(200):
        path = f"Page{i}.java"
        src = bytearray(f'class Page{i} {{ void show(String s) {{}} void draw() {{'.encode())
        src.extend(f'String label = Text.PREFIX + "{i}";'.encode())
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linked", action="store_true", help="use the linked non-Java examples")
    parser.add_argument("--updated", action="store_true",
                        help="alternate a trailing newline in one file and reuse unchanged trees")
    args = parser.parse_args()
    linked = args.linked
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
