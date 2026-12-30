"""Frozen, engine-independent value request replay. All example sources are data."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(",", ":"))


def _digest(value):
    return sha256(_json(value).encode()).hexdigest()


def corpus():
    # Brackets mark one selection and disappear before byte indexing.
    body = ("int side = [3];\n  int first = [side];\n  side = [side + 2];"
            "\n  int second = [side];\n  return [first + second] + [offset];")
    fn = "int shape(int offset) {\n  " + body + "\n}"
    labels = ('let side = ["arc"];\n  const first = [side];\n  side = [side + "!"];'
              '\n  const second = [side];\n  return [first + second] + [offset];')
    typed = "function shape(offset: string): string {\n  " + labels + "\n}"
    samples = {
        "Shape.java": "class Shape { static " + fn + " }",
        "shape.js": "function shape(offset) {\n  " + labels + "\n}",
        "shape.ts": typed,
        "shape.tsx": typed + "\nconst badge = <span>arc</span>;",
        "shape.ets": typed.replace("let side =", "let side: string ="),
        "shape.py": ("def shape(offset):\n    side = [3]\n    first = [side]\n"
                     "    side = [side + 2]\n    second = [side]\n"
                     "    return [first + second] + [offset]"),
        "shape.go": ("package shapes\nfunc shape(offset int) int {\n  "
                     + body.replace("int ", "var ") + "\n}"),
        "shape.c": fn,
        "shape.cpp": fn,
        "shape.rs": ("fn shape(offset: i32) -> i32 {\n  "
                     + body.replace("int ", "let ").replace("let side", "let mut side")
                     + "\n}"),
    }
    files, forward = {}, []
    for name, marked in samples.items():
        source = ("#" if name.endswith(".py") else "//") + " 图形 ✦\n"
        for part in marked.split("["):
            if "]" not in part:
                source += part
                continue
            token, tail = part.split("]")
            start = len(source.encode())
            source += token
            forward.append([name, start, len(source.encode())])
            source += tail
        files[name] = source + "\n"
    return {"files": files, "kind": "value", "groups": {
        "forward": forward,
        "reverse": forward[::-1],
        "repeat": forward[1::6] * 2 + [forward[3]] * 2,
        "invalid": [[name, 0, 0] for name in files],
    }}


INPUT_SHA256 = "d9866ba0abca3824eb0872e3f1798fb3b5cc1507ebfb6725ba73390b33805e61"
REASONS = {"solved", "unsupported", "invalid_input", "invalid_source",
           "exhausted", "indeterminate"}


def _error(exc):
    return {"exception": type(exc).__name__, "message": str(exc)}


def collect(Inspector, Request, path):
    data = corpus()
    report = {"input": _digest(data), "groups": {}, "values": {}}

    def record(row):
        value = row.to_dict()
        if not isinstance(value, dict) or value.get("reason") not in REASONS:
            raise TypeError("expected decision with known reason")
        frozen = json.loads(_json(value))
        key = _digest(frozen)
        report["values"][key] = frozen
        return key

    for name, specs in data["groups"].items():
        group = report["groups"][name] = {}
        for mode in ("single", "batch"):
            rows = group[mode] = []
            try:
                view = Inspector(data["files"].copy())
                requests = [Request(*spec, data["kind"]) for spec in specs]
                if mode == "single":
                    for request in requests:
                        try:
                            rows.append(record(view.decide(request)))
                        except Exception as exc:
                            rows.append(_error(exc))
                else:
                    for row in view.decide_many(requests):
                        rows.append(record(row))
            except Exception as exc:
                rows.append(_error(exc))
    Path(path).write_text(_json(report) + "\n", encoding="utf-8")
    return _summary(report)


def _summary(report):
    counts = {}
    for name, group in report["groups"].items():
        for mode, rows in group.items():
            counts[name + "/" + mode] = dict(Counter(
                str(report["values"][key]["reason"])
                if isinstance(key, str) else "<error>" for key in rows))
    return counts


def score(a, b):
    data = corpus()
    reports = [json.loads(Path(p).read_text(encoding="utf-8")) for p in (a, b)]
    for report in reports:
        if (_digest(data) != INPUT_SHA256 or report["input"] != INPUT_SHA256
                or report["groups"].keys() != data["groups"].keys()
                or any(_digest(v) != k or v.get("reason") not in REASONS for k, v in report["values"].items())):
            raise ValueError("input or row digest mismatch")
    failures = []
    for name, specs in data["groups"].items():
        columns = {version + "/" + mode: report["groups"][name][mode]
                   for version, report in zip(("a", "b"), reports)
                   for mode in ("single", "batch")}
        for index in range(max(len(specs), *map(len, columns.values()))):
            keys = {label: rows[index] if index < len(rows) else None
                    for label, rows in columns.items()}
            if (index >= len(specs) or not all(isinstance(k, str) for k in keys.values())
                    or len(set(keys.values())) != 1):
                failures.append({"group": name, "index": index, "rows": keys,
                                 "spec": specs[index] if index < len(specs) else None})
    values = {key: report["values"][key] for failure in failures
              for key in failure["rows"].values() if isinstance(key, str)
              for report in reports if key in report["values"]}
    return {"equal": not failures, "differences": values, "input": INPUT_SHA256, "failures": failures,
            "status": [_summary(report) for report in reports]}
