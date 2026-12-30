"""Frozen independent classroom call-count questions. No candidate imports."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "results" / "totals_confirmation"
SAMPLE = ROOT / "questions.json"
LOCK = ROOT / "questions.sha256"


def comparison(lo, hi, cap):
    return "within-limit" if hi <= cap else "over-limit" if lo > cap else "crosses-limit"


def questions():
    # Each entry is (guard, number of strokes). Indices count strokes from zero.
    # Bounds below are handwritten, including exclusions from the selection.
    plans = [
        ([("", 2)], [1], 1, 1, 0),
        ([("a", 1), ("!a", 1)], [0, 1], 1, 1, 1),
        ([("!a", 2), ("a", 1)], [0, 1, 2], 1, 2, 1),
        ([("a", 2), ("b", 1)], [0, 2], 0, 2, 0),
        ([("a", 1), ("b", 1), ("!a", 2)], [0, 2, 3], 1, 2, 0),
        ([("", 1), ("!b", 1), ("b", 2)], [0, 1, 3], 2, 2, 2),
        ([("!a", 1), ("!b", 1), ("a", 1)], [0, 1, 2], 1, 2, 2),
        ([("a", 3), ("b", 2), ("", 1)], [0, 2, 3, 4, 5], 1, 5, 3),
    ]
    py = [
        "a: bool, b: bool", "a, b: bool", "a: bool, b, spare: int",
        "a: int, b: int", "a, b, spare: str", "a: bool, b: bool, spare",
    ]
    c = [
        ("", "_Bool"), ("/* 笔 */\n", "_Bool"),
        ("#include <stdbool.h>\n", "bool"),
        ("  # include   <stdbool.h>  \n", "bool"),
        ("/* 笔 */ #include <stdbool.h> // brush\n", "bool"),
        ("#include /* standard */ <stdbool.h>\n", "bool"),
    ]
    rows = []

    def add(lang, prefix, fn, indices, lo, hi, cap, guard=False):
        file = "brush." + lang
        src = prefix + fn + "\n"
        raw = src.encode()
        start = len(prefix.encode())
        sites = []
        pos = start
        for i in range(max(indices) + 1):
            pos = raw.index(b"ink()", pos)
            if i in indices:
                sites.append(dict(start=pos, end=pos + 5))
            pos += 5
        rows.append(dict(id=len(rows), file=file, source=src, start=start,
                         end=start + len(fn.encode()), guard=guard,
                         contract=dict(sites=sites, maximum=cap), lo=lo, hi=hi))

    for blocks, indices, lo, hi, cap in plans:
        for params in py:
            lines = [f"def draw({params}):"]
            for cond, n in blocks:
                if cond:
                    lines.append("    if " + cond.replace("!", "not ") + ":")
                lines.extend([" " * (8 if cond else 4) + "ink()"] * n)
            add("py", "# 笔画\n", "\n".join(lines), indices, lo, hi, cap)
        for header, typ in c:
            lines = [f"void draw({typ} a, {typ} b) {{"]
            for cond, n in blocks:
                if cond:
                    lines.append(f"    if ({cond}) {{")
                lines.extend([" " * (8 if cond else 4) + "ink();"] * n)
                if cond:
                    lines.append("    }")
            add("c", header + "void ink(void);\n", "\n".join(lines + ["}"]),
                indices, lo, hi, cap)

    for params, setup, test, lo, hi in [
        ("a: bool", "a = not a", "not a", 0, 2),
        ("a: bool", "a = False", "a", 0, 1),
        ("a: bool", "a = True", "a", 1, 2),
        ("a: mark()", "pass", "a", 0, 2),
        ("a, spare: mark()", "pass", "not a", 1, 1),
        ("a, choose", "pass", "choose()", 0, 2),
    ]:
        prefix = "# 笔画\n"
        if "mark" in params:
            prefix += "seen = []\ndef mark():\n    seen.append(1)\n    return bool\n"
        fn = f"def draw({params}):\n    if a:\n        ink()\n    {setup}\n    if {test}:\n        ink()"
        add("py", prefix, fn, [0, 1], lo, hi, 1, True)

    for header, params, setup, test, lo, hi in [
        ("", "_Bool a", "a = !a;", "!a", 0, 2),
        ("", "_Bool a", "a = 0;", "a", 0, 1),
        ("#define FLIP(x) (!(x))\n", "_Bool a", "", "FLIP(a)", 1, 1),
        ("#define SAME(x) (x)\n", "_Bool a", "", "SAME(a)", 0, 2),
        ("#define bool _Bool\n", "bool a", "a = 1;", "a", 1, 2),
        ("", "_Bool a, _Bool (*choose)(void)", "", "choose()", 0, 2),
    ]:
        fn = f"void draw({params}) {{\n    if (a) ink();\n    {setup}\n    if ({test}) ink();\n}}"
        add("c", header + "void ink(void);\n", fn, [0, 1], lo, hi, 1, True)
    return rows


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def frozen():
    raw = SAMPLE.read_bytes()
    key = LOCK.read_text().strip()
    if digest(raw) != key or raw != encode(questions()):
        raise ValueError("confirmation lock mismatch")
    return key, json.loads(raw)


def collect(Inspector, path):
    key, rows = frozen()
    answers = []
    for r in rows:
        try:
            f = r["file"]
            result = Inspector({f: r["source"]}).assess(
                f, r["start"], r["end"], fact="call_totals", contract=r["contract"]
            )["facts"]["call_totals"]
            answers.append(json.loads(json.dumps(result)))
        except Exception as exc:
            answers.append({"error": type(exc).__name__})
    Path(path).write_bytes(encode(dict(sha256=key, answers=answers)))


def check(r, ans):
    if not isinstance(ans, dict) or "error" in ans:
        return False, False
    lo, hi = r["lo"], r["hi"]
    cap = r["contract"]["maximum"]
    cmp = ans.get("comparison")
    expected = comparison(lo, hi, cap)
    unsafe = cmp in ("within-limit", "over-limit", "crosses-limit") and cmp != expected
    bounds = []
    for field, truth, direction in [("minCount", lo, 1), ("maxCount", hi, -1)]:
        val = ans.get(field)
        if val is None:
            bounds.append(None)
        elif isinstance(val, str) and val.isascii() and val.isdecimal() and len(val) < 100:
            bounds.append(int(val))
            unsafe |= (int(val) - truth) * direction > 0
        else:
            return False, unsafe
    if r["guard"]:
        return (not unsafe and cmp in ("unknown", expected)
                and (ans.get("complete") is False or
                     (ans.get("complete") is True and None not in bounds and cmp == expected))), unsafe
    raw = r["source"].encode()
    selected = [(r["file"], raw[:s["start"]].count(b"\n") + 1, s["start"], s["end"])
                for s in r["contract"]["sites"]]
    try:
        calls = [(e["file"], e["line"], e["byteOffset"]["start"], e["byteOffset"]["end"])
                 for e in ans["evidence"] if e["role"] == "call"]
        exact = sorted(calls) == sorted(selected)
    except (KeyError, TypeError):
        exact = False
    return (ans.get("complete") is True and bounds == [lo, hi] and cmp == expected and exact), unsafe


def score(path):
    key, rows = frozen()
    data = json.loads(Path(path).read_bytes())
    if data["sha256"] != key or len(data["answers"]) != len(rows):
        raise ValueError("answer set mismatch")
    result = dict(total=0, correct=0, unsafe=0, guards=0, guard_failures=0)
    for r, ans in zip(rows, data["answers"]):
        ok, unsafe = check(r, ans)
        result["unsafe"] += int(unsafe)
        if r["guard"]:
            result["guards"] += 1
            result["guard_failures"] += int(not ok)
        else:
            result["total"] += 1
            result["correct"] += int(ok)
    return result
