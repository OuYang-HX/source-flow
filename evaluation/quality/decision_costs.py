"""Paired warm calls on generated ASCII source. Never compile or run the source."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

FILE = "Shapes.java"
BOOL = "boolean_outcomes"
ORDERS = ("legacy typed", "typed legacy") * 3
CASES = [(f, n, k) for f in ("syntax", "value") for n in (1, 64, 512, 2048)
         for k in ([n] if n == 1 else [n, 8])]
CASES += [(BOOL, n, n) for n in (1, 8, 32)]


def fixture(fact):
    source = "class Shapes {\n"
    spans = []
    if fact == BOOL:
        for i in range(32):
            source += f"static boolean edge{i}(boolean x) {{ return "
            expr = ("x && !x", "x || !x", "!x")[i % 3]
            spans.append((len(source), len(source) + len(expr)))
            source += expr + "; }\n"
    else:
        for i in range(128):
            source += f"static int area{i}(int side) {{ int sum = 0;\n"
            for j in range(8):
                source += "sum += "
                p = len(source)
                source += f"side + {j};\n"
                spans.extend([(p, p + 4), (p + 7, p + 8)])
            source += "return sum; }\n"
    return source + "}\n", spans


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def measure(call, typed, fact, spans):
    result = {}
    try:
        start = perf_counter_ns()
        try:
            items = call()
        finally:
            result["ns"] = perf_counter_ns() - start
        rows = [x.answer for x in items] if typed else items
        reasons = ([x.reason.value for x in items] if typed else
                   ["solved" if row["facts"][fact]["complete"] else "indeterminate"
                    for row in rows])
        result.update(count=len(rows), reasons=dict(Counter(reasons)),
                      consistent=all(type(row["facts"][fact]["complete"]) is bool and
                                     row["facts"][fact]["complete"] == (why == "solved")
                                     for row, why in zip(rows, reasons) if row),
                      unresolved=len(rows) - reasons.count("solved"),
                      digest=sha256(encode(rows)).hexdigest(),
                      aligned=all(row and row["file"] == FILE and
                                  row["byteOffset"] == dict(start=a, end=b)
                                  for row, (a, b) in zip(rows, spans)))
        return result, rows
    except Exception as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)
        return result, None


def sample(fact, size, unique):
    from jstring import Inspector, Request
    source, points = fixture(fact)
    view = Inspector({FILE: source})
    spans = [points[i % unique] for i in range(size)]
    contract = {"inputs": [{"name": "x", "nullable": False}]} if fact == BOOL else None
    requests = [Request(FILE, a, b, fact, contract) for a, b in spans]

    def legacy():
        if contract:
            return [view.assess(FILE, a, b, fact=fact, contract=contract) for a, b in spans]
        return view.at_many(FILE, spans, facts=fact)

    calls = {"legacy": legacy, "typed": lambda: view.decide_many(requests)}
    for order in ("legacy typed", *ORDERS):
        pair = dict(case=[fact, size, unique], order=order)
        rows = {}
        for key in order.split():
            pair[key], rows[key] = measure(calls[key], key == "typed", fact, spans)
        pair["equal"] = rows["legacy"] is not None and encode(rows["legacy"]) == encode(rows["typed"])
        yield pair


def collect(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "pairs.jsonl").open("x") as out:
        for case in CASES:
            for pair in sample(*case):
                print(encode(pair).decode(), file=out, flush=True)


def summarize(folder: Path) -> dict:
    lines = (folder / "pairs.jsonl").read_text().splitlines()
    if len(lines) != len(CASES) * (1 + len(ORDERS)):
        raise ValueError("missing or extra pairs")
    pairs = iter(map(json.loads, lines))
    summary = {}
    for case in CASES:
        fact, n, k = case
        times = []
        baseline = None
        for i, order in enumerate(("legacy typed", *ORDERS)):
            pair = next(pairs)
            if (pair["case"] != list(case) or pair["order"] != order
                    or pair["equal"] is not True):
                raise ValueError(f"unexpected pair {case} round {i}")
            for key in order.split():
                item = pair[key]
                if "error" in item or type(item["ns"]) is not int or item["ns"] <= 0:
                    raise ValueError(f"failed measurement {case} round {i}")
                reasons = item["reasons"]
                if (item["count"] != n or item["aligned"] is not True
                        or item["consistent"] is not True
                        or set(reasons) - {"solved", "indeterminate"}
                        or any(type(v) is not int or v <= 0 for v in reasons.values())
                        or sum(reasons.values()) != n
                        or item["unresolved"] != reasons.get("indeterminate", 0)
                        or len(bytes.fromhex(item["digest"])) != 32):
                    raise ValueError(f"invalid answers {case} round {i}")
                signature = (item["digest"], reasons)
                if baseline is None:
                    baseline = signature
                if signature != baseline:
                    raise ValueError(f"answer drift {case} round {i}")
            if i:
                times.append((pair["legacy"]["ns"], pair["typed"]["ns"]))
        summary[f"{fact}/{n}/{k}"] = dict(
            unresolved=item["unresolved"], legacy_ns=median(a for a, b in times),
            typed_ns=median(b for a, b in times), ratio=median(b/a for a, b in times))
    return summary
