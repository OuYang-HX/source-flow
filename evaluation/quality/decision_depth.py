"""Independent source-depth register. Fixture text is data only."""
from collections import Counter
import json
from pathlib import Path

DEPTHS = (0, 1, 23, 24, 25, 31, 63, 64, 65, 66, 100, 101)
SHAPES = {
    "py": ("def draw_grid(visible):\n    return ", "\n"),
    "js": ("function drawGrid(visible) {\n  return ", ";\n}\n"),
    "ts": ("function drawGrid(visible: boolean): boolean {\n  return ", ";\n}\n"),
    "java": ("class Drawing {\n  static boolean drawGrid(boolean visible) {\n    return ", ";\n  }\n}\n"),
}


def register():
    for ext, (prefix, suffix) in SHAPES.items():
        for method in (("static", "instance") if ext == "java" else ("function",)):
            guard = method == "instance"
            head = prefix.replace("static ", "") if guard else prefix
            for depth in DEPTHS:
                if guard and depth > 64:
                    continue  # keep scope and depth failures separate
                expression = ("not " if ext == "py" else "!") * depth + "visible"
                start = len(head.encode())
                reason = "unsupported" if guard else "exhausted" if depth > 64 else "solved"
                yield {
                    "id": f"{ext}-{method}-{depth}",
                    "file": f"Drawing.{ext}",
                    "source": head + expression + suffix,
                    "start": start, "end": start + len(expression.encode()),
                    "inputs": [{"name": "visible", "nullable": False}],
                    "depth": depth, "over_limit": depth > 64,
                    "expected": {"reason": reason, "facts": expected(depth) if reason == "solved" else None},
                }


def lines(rows):
    return "".join(json.dumps(row, sort_keys=True, allow_nan=False) + "\n" for row in rows)


def generate(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    with (path / "register.jsonl").open("x", encoding="utf8", newline="") as stream:
        stream.write(lines(register()))


def checked(path):
    rows = list(register())
    if (Path(path) / "register.jsonl").read_bytes() != lines(rows).encode():
        raise ValueError("register differs from specification")
    return rows


def expected(depth):
    odd = bool(depth % 2)
    return {
        "complete": True, "verdict": "mixed",
        "counts": {"true": 1, "false": 1, "null": 0},
        "witnesses": {"true": [not odd], "false": [odd], "null": None},
        "essential": [0],
    }


def collect(Inspector, Request, path):
    path = Path(path)
    if not (path / "register.jsonl").exists():
        generate(path)
    rows = checked(path)
    with (path / "observed.jsonl").open("x", encoding="utf8", newline="") as stream:
        for row in rows:
            item = {"id": row["id"]}
            try:
                inspector = Inspector({row["file"]: row["source"]})
                request = Request(row["file"], row["start"], row["end"],
                                  "boolean_outcomes", {"inputs": row["inputs"]})
                decision = inspector.decide(request)
                item["reason"] = decision.reason.value
                item["facts"] = ((decision.answer or {}).get("facts") or {}).get("boolean_outcomes")
                record = lines([item])
            except Exception as error:
                record = lines([{"id": row["id"], "error": type(error).__name__}])
            stream.write(record)
    return score(path)


def score(path):
    rows = checked(path)
    observations = [json.loads(line) for line in
                    (Path(path) / "observed.jsonl").read_text(encoding="utf8").splitlines()]
    if [r["id"] for r in observations] != [r["id"] for r in rows]:
        raise ValueError("missing, duplicate or reordered observations")
    failures = []
    for row, actual in zip(rows, observations):
        target = row["expected"]
        facts = actual.get("facts")
        if target["facts"] and isinstance(facts, dict):
            facts = {k: facts[k] for k in target["facts"] if k in facts}
        if actual.get("reason") != target["reason"] or lines([facts]) != lines([target["facts"]]):
            failures.append({"id": row["id"], "expected": target, "observed": actual})
    return {"total": len(rows), "passed": len(rows) - len(failures),
            "expected": dict(Counter(r["expected"]["reason"] for r in rows)),
            "differences": failures}
