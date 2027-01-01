"""Static PostgreSQL drawing ratios with independently enumerated divisors."""

from collections import Counter
import json
import operator

from . import ink_ratio_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "ink_ratio"
MODELS = dict(ratio=369)
RULES = {"site-sql": "binary_expression"}
FIELDS = ("reached", "zero", "minimum", "maximum")
COMPARE = {"=": operator.eq, "<>": operator.ne, "<": operator.lt, "<=": operator.le,
           ">": operator.gt, ">=": operator.ge}
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul}


def admitted(test, x):
    op, *args = test
    if op == "IN":
        return x in args
    if op == "BETWEEN":
        return args[0] <= x <= args[1]
    if op == "NOT":
        return not admitted(args[0], x)
    if op in ("AND", "OR"):
        return (all if op == "AND" else any)(admitted(t, x) for t in args)
    return COMPARE[op](x, args[0])


def value(term, x):
    if term == "x":
        return x
    if type(term) is int:
        return term
    op, left, right = term
    return OPS[op](value(left, x), value(right, x))


def enumerate_divisors(test, divisor):
    values = [value(divisor, x) for x in range(-12, 16) if admitted(test, x)]
    _check(bool(values), "empty drawing filter")
    return len(values), values.count(0), min(values), max(values)


def predicate(test):
    op, *args = test
    if op == "IN":
        return "x IN (" + ", ".join(map(str, args)) + ")"
    if op == "BETWEEN":
        return f"x BETWEEN {args[0]} AND {args[1]}"
    if op == "NOT":
        return "NOT (" + predicate(args[0]) + ")"
    if op in ("AND", "OR"):
        return f"{predicate(args[0])} {op} {predicate(args[1])}"
    return f"x {op} {args[0]}"


def expression(term):
    if not isinstance(term, tuple):
        return str(term)
    if len(term) == 1:
        return term[0] + "(x)"
    op, left, right = term
    return f"({expression(left)} {op} {expression(right)})"


def render(op, test, divisor):
    prefix = "SELECT "
    selected = f"36 {op} {expression(divisor)}"
    source = prefix + selected + " FROM inks WHERE " + predicate(test) + ";\n"
    return source, len(prefix.encode()), len((prefix + selected).encode())


def tasks():
    rows, counts = {}, Counter()
    for split, cards in ink_ratio_cards.cards().items():
        for name, op, test, divisor, summary in cards:
            label = "unknown"
            if summary is not None:
                _check(summary == enumerate_divisors(test, divisor), "wrong ratio counts for " + name)
                label = "present" if summary[1] else "absent"
            counts[split, label] += 1
            source, start, end = render(op, test, divisor)
            key = f"{split}-{name}-sql"
            rows[key] = dict(id=key, file="Ink.sql", language="sql", source=source,
                             start=start, end=end, model="ratio", split=split, fact="guarded_range",
                             options=dict(selection="divisor", column="x", minParameter=-12, maxParameter=15),
                             expected=label, summary=summary,
                             group="protection" if summary is None else "regular")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed ink ratio inventory")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 20, "duplicate drawing ratio")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and tuple(f[key] for key in FIELDS) == tuple(c["summary"]))


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(ink_ratio_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="guarded-range", tasks=tasks,
              witness=witness, root=ROOT, include=lambda row: row["language"] == "sql")
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
