"""A narrow ECMAScript argument grammar check on inert teaching fragments."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from . import argument_slots, arity
from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9"
ORIGINAL = "525f6dd5587312fb226e35446ae63f3d0ab05e5863e7f04f2160b85b808d514b"
PREDICTIONS = "ab11ed064d3253f92e9715baea7c7a46b9355cd2328572bfe053c30cd5bde37e"
FROZEN = "7cecb452898f063ad5d190a53b8eb0cb1b08cb975097a29743ccb9919ed3bcf1"
# Integers count direct arguments only. A comma belongs to its immediate list.
_VALID = (
    ("", 0), ("/*no steps*/", 0), ("3", 1), ("3,", 1), ("3, 4,", 2),
    ("3 /*width*/, /*height*/ 4, /*end*/", 2), ("3, // note\n 4", 2),
    ("'a,,b', 4", 2), ("(3,4), 5", 2), ("[1,,3], 4", 2), ("[,], [,,]", 2),
    ("[/*x*/,1,/*y*/,], 2", 2), ("[1, ...[2,,4]], 8", 2),
    ("{ink: 5,}, 3", 2), ("mark(1, 2,), 3", 2), ("mark( /* empty */ ), 3", 2),
    ("(mark(4,5)), [,,7]", 2), ("0, 0n", 2), ("1_000, 2_1_3", 2),
    ("0b1_0, 0B0_1n", 2), ("0o7_2, 0O0_2n", 2), ("0xF_E, 0X0_1n", 2),
    ("1_0.2_5, .1_2", 2), ("0.0_9, 0e0_1", 2), ("1_2e+0_5, 1_2e-0_5", 2),
    ("2.e1_2, 1.", 2), ("1_2n, 5_678_902n", 2),
    ("1e123456, " + "9" * 256, 2), ("-0b1_0, +0xA_B", 2), ("0.0, 9007199254740993", 2),
    ("\x60tone,,\x24{3}\x60, 5", 2), ("undefined, void 0", 2),
)
_INVALID = (
    (",", "comma"), (",3", "comma"), ("3,,4", "comma"), ("3,,", "comma"),
    ("/*blank*/, /*paint*/4", "comma"), ("3, // note\n , 4", "comma"),
    ("3, /*skip*/ ,", "comma"), ("mark(,7), 5", "comma"), ("mark(5,,7), 2", "comma"),
    ("[mark(,,)], 3", "comma"),
    ("0_1", "number"), ("0_0", "number"), ("0_1n", "number"), ("00n", "number"),
    ("01n", "number"), ("09n", "number"), ("0_123", "number"), ("1__2", "number"),
    ("1_", "number"), ("1._0", "number"), ("1_.0", "number"), ("1e_1", "number"),
    ("1e1__2", "number"), ("1e+_2", "number"), ("0x_F", "number"),
    ("0b_1", "number"), ("0o_7", "number"), ("0xF__F", "number"), ("0b1_0_", "number"),
    ("(4 + 0_2), 5", "number"), ("[1,,0_8]", "number"),
)


def _cases(ext):
    hint = "" if ext == "js" else ": number"
    x, y = "x" + hint, "y" + hint
    fixed = x + ", " + y

    def make(label, phrase, count, params=fixed, setup=""):
        header = "// 色卡\nfunction mark(" + fixed + ") {return 1;}\n"
        header += "function paint(" + params + ") {return 2;}\n"
        prefix = header + "function draw() {" + setup + "return "
        call = "paint(" + phrase + ")"
        at = len(prefix.encode())
        return dict(file="Plate." + ext, source=prefix + call + ";}\n", group=label,
                    span=dict(start=at, end=at + len(call.encode())), expected=count)

    for actual, count in _VALID:
        yield make("valid-call", actual, count)
    for actual, label in _INVALID:
        yield make(label, actual, None)
    for sig in ("", "/* none */", x + ",", fixed + ",", x + " /*left*/, /*right*/ " + y + ",",
                x + " = 1_000", x + " = 1.2_5e1_0", x + " = 0b1_0"):
        yield make("valid-parameter", "2, 4", 2, sig)
    for sig in (",", "," + x, x + ",," + y, x + ",,", x + " = 0_7"):
        yield make("parameter-error", "2, 4", None, sig)
    for op in ("let", "const"):
        yield make("lexical-error", "let", None, setup=op + " let = 3;")
        yield make("valid-binding", "letter", 1, setup=op + " letter = 3;")
    yield make("valid-binding", "_3, _5", 2, setup="const _3 = 3, _5 = 5;")
    yield make("number", "width", None, setup="const width = 0_1;")
    if ext == "js":
        # Context-sensitive script spellings do not warrant a blanket rejection.
        yield make("valid-binding", "let", 1, setup="var let = 3;")
        yield make("valid-binding", "implements", 1, setup="const implements = 3;")
        yield make("valid-binding", "arguments", 1, setup="const arguments = 3;")
        yield make("valid-call", "010, 09", 2)


def _data():
    rows = [r for ext in ("js", "ts") for r in _cases(ext)]
    if len({(r["file"], r["source"]) for r in rows}) != len(rows):
        raise ValueError("duplicate argument shape probes")
    return rows


def inventory():
    rows = _data()
    if _digest(rows) != FROZEN or arity._digest(list(arity.cases())) != ORIGINAL:
        raise ValueError("frozen probes changed")
    return dict(inputs=FROZEN, original=ORIGINAL, slots=argument_slots.INPUTS, rows=rows)


def _query(view, file, span):
    report = view.at(file, **span, facts="arity")
    if report.get("byteOffset") != span:
        raise ValueError("unexpected selection")
    return report["facts"]["arity"]


def _grade(expected, fact):
    if fact.get("complete") is True:
        if expected is None:
            return "overclaim"
        return "known" if fact.get("arguments") == expected and fact.get("reasons") == [] else "wrong-count"
    if fact.get("complete") is not False or fact.get("contract") != "unknown" or not fact.get("reasons"):
        return "invalid-unknown"
    if fact.get("issues") != [] or fact.get("evidence") != [] or fact.get("comparison") != "unknown":
        return "invalid-unknown"
    return "withheld" if expected is None else "missed"


def _observe(file, source, span, expected):
    from jstring import Inspector
    result = dict(file=file, span=span)
    start = perf_counter_ns()
    try:
        view = Inspector({file: source})
        if view.evaluator.source_error(file):
            result["grade"] = "loader-rejected" if expected is None else "valid-rejected"
            return result, 0, 0
        answer = _query(view, file, span)
        elapsed = perf_counter_ns() - start
        result["answer"] = answer
        start = perf_counter_ns()
        again = _query(view, file, span)
        repeat = perf_counter_ns() - start
        result["grade"] = _grade(expected, answer) if again == answer else "unstable"
        return result, elapsed, repeat
    except Exception as exc:
        result.update(grade="error", reason=type(exc).__name__)
        return result, 0, 0


def _fixed():
    from jstring import Inspector
    rows = list(arity.cases())
    outcome = arity.run("arity", rows)
    facts = []
    for item in rows:
        file, source, start, end = item["query"]
        facts.append(_query(Inspector({file: source}), file, dict(start=start, end=end)))
    slots = argument_slots.inventory()
    # These are position-preserving replays only. The old slot controls
    # express a stricter scope and are not new arity labels.
    responses = [_query(Inspector({q["file"]: q["source"]}), q["file"], q["selection"])
                 for q in slots["rows"]]
    return dict(originalPrediction=outcome["predictionSha256"], expectedPrediction=PREDICTIONS,
                originalPublic=_digest(facts), original=facts, slotsPublic=_digest(responses), slots=responses)


def measure(*, baseline=False, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    engine = engine_digest(root)
    if baseline and engine != BASELINE:
        raise ValueError("unexpected baseline")
    index = inventory()
    records, costs, fixed = [], Counter(), _fixed()
    order = range(len(index["rows"]))
    for i in reversed(order) if reverse else order:
        row = index["rows"][i]
        entry, cold, repeat = _observe(row["file"], row["source"], row["span"], row["expected"])
        records.append(dict(index=i, group=row["group"], **entry))
        costs["new"] += cold
        costs["repeat"] += repeat
    records.sort(key=lambda row: row["index"])
    if engine_digest(root) != engine:
        raise ValueError("engine changed")
    return dict(inputs=FROZEN, engine=engine, baseline=baseline, reverse=reverse, response=_digest(records),
                grades=Counter(r["grade"] for r in records),
                groups={k: Counter(r["grade"] for r in records if r["group"] == k)
                        for k in sorted({r["group"] for r in records})}, rows=records, **fixed,
                timesMs={k: round(v / 1e6, 3) for k, v in costs.items()})


def compare(old, trial):
    if old.get("engine") != BASELINE or old["inputs"] != trial["inputs"] or old["inputs"] != FROZEN:
        raise ValueError("incomparable reports")
    rows = inventory()["rows"]
    delta = Counter()
    for row, before, after in zip(rows, old["rows"], trial["rows"], strict=True):
        if row["expected"] is not None:
            delta["unchangedValid" if before == after else "changedValid"] += 1
        elif before["grade"] == "overclaim" and after["grade"] == "withheld":
            delta["corrected"] += 1
        elif before["grade"] == "loader-rejected" and before == after:
            delta["loaderRejected"] += 1
        elif before == after:
            delta["unchangedInvalid"] += 1
        else:
            delta["otherChanges"] += 1
    return dict(delta=delta, fixed=old["originalPrediction"] == trial["originalPrediction"] == PREDICTIONS,
                original=old["original"] == trial["original"], slots=old["slots"] == trial["slots"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    result = inventory() if args.mode == "freeze" else measure(baseline=args.mode == "baseline", reverse=args.reverse)
    if args.reference:
        result["comparison"] = compare(json.loads(args.reference.read_text(encoding="utf-8")), result)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "original", "slots"}}, sort_keys=True))


if __name__ == "__main__":
    main()
