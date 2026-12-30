"""Offline Java drawing exercises. The observer only receives source and selection."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).with_name("results") / "java_field_exercises"
FACTS = "state,inferred_constraints"


def encode(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def check(test, message):
    if not test:
        raise ValueError(message)


# Each answer pair is handwritten (two declarations, one declaration).
# Numbers are last writes to the selected object and declaration.
PLANS = [
    ("base", "", "edge.x", (4, 9)),
    ("child", "", "dot.x", (9, 9)),
    ("up", "", "((Point) dot).x", (4, 9)),
    ("down", "edge.x = 6;", "((Mark) edge).x", (9, 6)),
    ("cast-write", "((Point) dot).x = 7;", "dot.x", (9, 7)),
    ("copy", "Point pen = dot; pen.x = 2;", "dot.x", (9, 2)),
    ("rebind", "Mark next = new Mark(); next.x = 3; Point pen = next; pen = dot; pen.x = 8;", "dot.x", (9, 8)),
    ("saved", "Point pen = edge; edge = new Mark(); edge.x = 5;", "pen.x", (4, 9)),
    ("parameter", "", "along(dot)", (4, 9)),
    ("two", "dot.y = 3; edge.y = 7;", "edge.x + dot.y", (7, 16)),
    ("separate", "Mark next = new Mark(); next.x = 2; Point pen = next; pen.x = 6;", "dot.x", (9, 9)),
    ("plain", "edge.y = 5;", "dot.y", (5, 5)),
]


def freeze():
    questions, keys = [], {}
    for plan, hide, split in product(PLANS, (True, False), (False, True)):
        name, extra, expr, pair = plan
        key = f"d{len(keys)+1:02}"
        point = "class Point { int x; int y; }\n"
        fields = "int x;" if hide else ""
        if name == "two" and hide:
            fields += " int y;"
        mark = "class Mark extends Point { " + fields + " }\n"
        helper = "    private static int along(Point p) { return p.x; }\n" if name == "parameter" else ""
        steps = "Mark dot = new Mark(); Point edge = dot; edge.x = 4; dot.x = 9;"
        body = "\n".join("        " + s for s in (steps + " " + extra).strip().replace("; ", ";\n").splitlines())
        source = ("class Sketch {\n" + helper + "    static int draw() {\n" + body +
                  "\n        int width = " + expr + ";\n        return width;\n    }\n}\n")
        files = {"Point.java": point, "Mark.java": mark} if split else {}
        files["Sketch.java"] = source if split else point + mark + source
        start = files["Sketch.java"].encode().rindex(b"width")
        questions.append(dict(id=key, sources=files, file="Sketch.java", start=start, end=start+5))
        group = "control" if name in {"plain", "separate", "child"} else ("hidden" if hide else "inherited")
        keys[key] = dict(plan=name, split=split, hide=hide, group=group, expected=pair[0 if hide else 1])
    return dict(questions=questions, keys=keys, facts=FACTS,
                protocol=sha256(Path(__file__).with_suffix(".md").read_text().encode()).hexdigest(),
                script=sha256(Path(__file__).read_text().encode()).hexdigest())


def engine():
    import jstring
    root = Path(jstring.__file__).resolve().parent
    return dict(version=jstring.__version__, source=digest({
        p.relative_to(root).as_posix(): sha256(p.read_text(encoding="utf8").encode()).hexdigest()
        for p in root.rglob("*.py")}))


def observe(questions):
    from jstring import Inspector
    before = engine()
    rows, timing = {}, {}
    for reverse in (False, True):
        for q in reversed(questions) if reverse else questions:
            files = dict(sorted(q["sources"].items(), reverse=reverse))
            view = None
            for label in (["reverse"] if reverse else ["first", "repeat"]):
                start = perf_counter_ns()
                try:
                    if view is None:
                        view = Inspector(files)
                    item = view.at(q["file"], q["start"], q["end"], facts=FACTS)
                except Exception as exc:
                    item = {"error": type(exc).__name__}
                timing.setdefault(label, []).append(perf_counter_ns()-start)
                rows.setdefault(q["id"], {})[label] = json.loads(encode(item))
    check(engine() == before, "engine changed")
    return dict(engine=before, rows=rows, elapsedNs=timing)


def classify(fact, truth):
    if fact.get("complete") is not True or fact.get("kind") != "integer":
        return "unknown"
    spans = []
    for key in ("value", "values"):
        if key in fact:
            values = [fact[key]] if key == "value" else fact[key]
            check(isinstance(values, list) and values and all(type(v) is int for v in values), "invalid values")
            spans.append((min(values), max(values), truth in values))
    if "interval" in fact:
        lo, hi = (fact["interval"][k] for k in ("lower", "upper"))
        check(type(lo) is type(hi) is int and lo <= hi, "invalid interval")
        spans.append((lo, hi, lo <= truth <= hi))
    if not spans:
        return "unknown"
    if not all(s[2] for s in spans):
        return "wrong"
    return "exact" if any(lo == hi for lo, hi, _ in spans) else "broad"


def score(suite, run):
    check(set(run["rows"]) == set(suite["keys"]), "case coverage")
    labels = {"first", "repeat", "reverse"}
    check(set(run["elapsedNs"]) == labels and all(
        len(times) == len(suite["keys"]) and all(type(t) is int and t >= 0 for t in times)
        for times in run["elapsedNs"].values()), "clock")
    counts, grades = {}, {}
    for q in suite["questions"]:
        k = q["id"]
        answer = suite["keys"][k]
        records = run["rows"][k]
        check(set(records) == labels and len({digest(v) for v in records.values()}) == 1, "unstable " + k)
        row = records["first"]
        check(row["file"] == q["file"] and row["byteOffset"] == dict(start=q["start"], end=q["end"])
              and row["language"] == "java" and row["scope"] == ["Sketch", "draw"]
              and row["line"] == q["sources"][q["file"]][:q["start"]].count("\n")+1, "selection")
        check(set(row["facts"]) == set(FACTS.split(",")), "fact coverage")
        grades[k] = {}
        for name, fact in row["facts"].items():
            grade = classify(fact, answer["expected"])
            evidence = fact.get("evidence", [])
            check(grade == "unknown" or evidence, "unsupported assertion")
            for item in evidence:
                src = q["sources"][item["file"]].encode()
                a, b = (item["byteOffset"][v] for v in ("start", "end"))
                check(0 <= a < b <= len(src) and item["line"] == src[:a].count(b"\n")+1 and item["role"], "evidence")
            grades[k][name] = grade
            counts.setdefault(answer["group"], {}).setdefault(name, Counter())[grade] += 1
    return dict(counts=counts, grades=grades)


def write(path, data):
    with path.open("xb") as f:
        f.write(encode(data))


def read(path):
    data = path.read_bytes()
    result = json.loads(data)
    check(data == encode(result), "noncanonical file")
    return result


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["freeze", "run", "verify"])
    cli.add_argument("record", nargs="?", type=Path, default=ROOT / "baseline.json")
    args = cli.parse_args()
    suite = freeze()
    archive = ROOT / "suite.json"
    if args.action == "freeze":
        ROOT.mkdir(parents=True, exist_ok=True)
        write(archive, suite)
        print(digest(suite))
        return
    check(read(archive) == suite, "suite changed")
    if args.action == "run":
        run = observe(suite["questions"])
        write(args.record, dict(suite=digest(suite), run=run, sha256=digest(run)))
    saved = read(args.record)
    check(saved["suite"] == digest(suite) and saved["sha256"] == digest(saved["run"]), "record changed")
    result = score(suite, saved["run"])
    report = dict(record=digest(saved), **result)
    summary = args.record.with_suffix(".scores.json")
    if args.action == "run":
        write(summary, report)
    check(read(summary) == report, "score changed")
    print(saved["run"]["engine"], digest(suite), digest(saved), result["counts"])


if __name__ == "__main__":
    main()
