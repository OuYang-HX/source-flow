"""Independent decision probes for neutral classroom expressions."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


def panel():
    sources, cases = {}, []

    def add(label, file, expr, fact, expected, contract=None, shift=0):
        src = sources.get(file, b"7")
        data = src.encode() if isinstance(src, str) else src
        start = data.rindex(expr.encode())
        args = [file, start + shift, start + len(expr.encode()), fact, contract]
        cases.append(dict(id=label, args=args, reason=expected))

    boolean = "boolean_outcomes"
    plain = dict(inputs=[dict(name="a", nullable=False)])
    nullable = dict(inputs=[dict(name="a", nullable=True)])
    large = dict(inputs=[dict(name=f"a{i}", nullable=False) for i in range(17)])
    for ext, template, neg in [
        ("py", "# 课堂\ndef lesson(a):\n    return {}\n", "not "),
        ("js", "// 课堂\nfunction lesson(a) {{ return {}; }}", "!"),
        ("ts", "// 课堂\nfunction lesson(a: boolean) {{ return {}; }}", "!"),
        ("java", "// 课堂\nclass Lesson {{ boolean lesson(boolean a) {{ return {}; }} }}", "!"),
    ]:
        literal, flag, deep = [f"{name}.{ext}" for name in ("count", "flag", "deep")]
        sources[literal] = template.replace("boolean lesson", "int lesson").format("731")
        sources[flag] = template.format("a")
        expr = neg * 31 + "a"
        sources[deep] = template.format(expr)
        add(ext + "-syntax", literal, "731", "syntax", "solved")
        add(ext + "-slice", literal, "731", "syntax", "invalid_input", shift=1)
        add(ext + "-nullable", flag, "a", boolean, "unsupported", nullable)
        add(ext + "-deep", deep, expr, boolean, "exhausted", plain)
        add(ext + "-identity", flag, "a", boolean, "solved", plain)
        add(ext + "-unknown", flag, "a", "value", "observe")
        add(ext + "-limit", flag, "a", boolean, "invalid_input", large)
        add(ext + "-value", literal, "731", "value", "solved")
    sources["broken.py"] = "def lesson(:\n    return 731\n"
    sources["bytes.py"] = b"# \xff\ncount = 731\n"
    add("parse", "broken.py", "731", "syntax", "invalid_source")
    add("missing", "absent.py", "7", "syntax", "invalid_input")
    add("encoding", "bytes.py", "731", "syntax", "invalid_source")
    add("fact", "count.py", "731", "classroom_unknown", "invalid_input")
    add("malformed", "flag.py", "a", boolean, "invalid_input", {"inputs": 42})
    add("recovery", "count.py", "731", "value", "solved")
    return sources, cases


def orders(n):
    ids = list(range(n))
    return {"single": ids, "mixed": ids, "reverse_repeat": ids[::-1] * 2}


def dump(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, allow_nan=False)


def fingerprint():
    sources, cases = panel()
    content = {k: v.hex() if isinstance(v, bytes) else v for k, v in sources.items()}
    return sha256(dump([content, cases, orders(len(cases))]).encode()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as stream:
        stream.write(dump(obj) + "\n")


def error(exc):
    return dict(exception=type(exc).__name__, message=str(exc)[:400])


def capture(item):
    try:
        row = dict(reason=item.reason.value, answer=item.answer)
        return json.loads(dump(row))
    except Exception as exc:
        return error(exc)


def collect(Inspector, Request, path: Path):
    sources, cases = panel()
    runs = {}
    for mode, order in orders(len(cases)).items():
        rows = [None] * len(order)
        runs[mode] = rows
        pending = []
        try:
            inspector = Inspector(deepcopy(sources))
            for pos, i in enumerate(order):
                try:
                    request = Request(*deepcopy(cases[i]["args"]))
                    if mode == "single":
                        rows[pos] = capture(inspector.decide(request))
                    else:
                        pending.append(request)
                except Exception as exc:
                    rows[pos] = error(exc)
            if mode != "single":
                batch = inspector.decide_many(pending)
                if not isinstance(batch, list):
                    raise TypeError("expected a list")
                answers = iter(batch)
                for pos, row in enumerate(rows):
                    if row is None:
                        rows[pos] = capture(next(answers))
                rows.extend(capture(item) for item in answers)
        except Exception as exc:
            for pos, row in enumerate(rows):
                if row is None:
                    rows[pos] = error(exc)
    write(path / "raw.json", dict(panel=fingerprint(), runs=runs))


def conforms(case, row):
    reason = row.get("reason")
    if case["reason"] == "observe":
        if reason not in {"unsupported", "indeterminate", "exhausted"}:
            return False
    elif reason != case["reason"]:
        return False
    if "answer" not in row:
        return False
    if reason not in {"solved", "indeterminate"} and row["answer"] is None:
        return True
    file, start, end, fact, _ = case["args"]
    answer = row["answer"]
    try:
        complete = answer["facts"][fact]["complete"]
        return (answer["file"] == file and
                answer["byteOffset"] == {"start": start, "end": end} and
                complete is (reason == "solved"))
    except (KeyError, TypeError):
        return False


def rate(matched, total):
    return dict(matched=matched, total=total, rate=matched / total if total else None)


def score(path: Path):
    raw = json.loads((path / "raw.json").read_text())
    if raw["panel"] != fingerprint():
        raise ValueError("panel mismatch")
    _, cases = panel()
    totals, hits, observed = Counter(), Counter(), Counter()
    valid = equal = compared = 0
    baseline, failures = {}, []
    for mode, order in orders(len(cases)).items():
        rows = raw["runs"].get(mode, [])
        if len(rows) != len(order):
            failures.append(dict(mode=mode, expected_length=len(order), actual_length=len(rows)))
        for pos, i in enumerate(order):
            case = cases[i]
            expected = case["reason"]
            row = rows[pos] if pos < len(rows) else {}
            if expected == "observe":
                observed[str(row.get("reason", "missing"))] += 1
            else:
                totals[expected] += 1
                hits[expected] += int(row.get("reason") == expected)
            ok = conforms(case, row)
            valid += int(ok)
            if mode == "single":
                baseline[i] = row
                same = True
            else:
                compared += 1
                same = "reason" in row and dump(row) == dump(baseline[i])
                equal += int(same)
            if not ok or not same:
                failures.append(dict(mode=mode, position=pos, case=case["id"],
                                     expected=expected, observed=row, conforms=ok,
                                     matches_single=same))
    report = dict(panel=fingerprint(), unique=len(cases),
                  reason_retention={k: rate(hits[k], n) for k, n in totals.items()},
                  unknown_observations=dict(observed),
                  conformance=rate(valid, compared + len(cases)),
                  full_row_agreement=rate(equal, compared),
                  passed=not failures, failures=failures)
    write(path / "score.json", report)
    return report

