"""Synthetic painting worksheets. No database access."""
import hashlib
import json
import operator

OPS = {"=": operator.eq, "!=": operator.ne, "<>": operator.ne,
       "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
LABELS = ("expected", "ranges", "unknownRanges", "rows")


def negate(v):
    return None if v is None else not v


def combine(op, a, b):
    decisive = op == "OR"
    if a is decisive or b is decisive:
        return decisive
    return None if None in (a, b) else not decisive


def compare(op, a, b):
    return None if None in (a, b) else OPS[op](a, b)


def expression(col, low, high, index):
    """Pair each printed expression with a scalar evaluator."""
    def lit(x):
        return "NULL" if x is None else str(x)

    def cmp(op, x, rev=False):
        if rev:
            return f"{lit(x)} {op} {col}", lambda k: compare(op, x, k)
        return f"{col} {op} {lit(x)}", lambda k: compare(op, k, x)

    def between(a, b):
        return (f"{col} BETWEEN {lit(a)} AND {lit(b)}",
                lambda k: combine("AND", compare(">=", k, a), compare("<=", k, b)))

    def member(*xs):
        def evaluate(k):
            v = False
            for x in xs:
                v = combine("OR", v, compare("=", k, x))
            return v
        return f"{col} IN ({', '.join(map(lit, xs))})", evaluate

    def inverse(p):
        return f"NOT ({p[0]})", lambda k: negate(p[1](k))

    def join(op, p, q):
        return (f"({p[0]}) {op} ({q[0]})",
                lambda k: combine(op, p[1](k), q[1](k)))

    def both(p, q):
        return join("AND", p, q)

    def either(p, q):
        return join("OR", p, q)

    a, b = low // 2, high // 2
    empty = (f"{col} IS NULL", lambda k: k is None)
    full = (f"{col} IS NOT NULL", lambda k: k is not None)
    span = between(a, b)
    spots = member(a, 0, b, None)
    tail = cmp("<", b, True)
    left = cmp("<=", a)
    void = cmp("=", None)
    return [
        cmp("=", low), cmp("!=", b), cmp("<>", a, True), cmp("<", 0),
        cmp("<=", high, True), cmp(">", low), cmp(">=", b, True), span,
        member(low, a, a, high), spots, inverse(span), full,
        both(left, span), either(left, tail), inverse(either(left, tail)),
        either(void, tail), both(spots, left), either(empty, span),
        both(full, inverse(cmp("=", 0))), either(between(None, a), tail),
        inverse(both(cmp(">", a), cmp("<=", b))),
        both(either(left, tail), inverse(member(low, high))),
        either(both(left, void), both(span, cmp("<>", 0))),
        inverse(either(both(left, void), both(tail, full))),
        empty, void, between(b, a), inverse(spots),
        both(span, tail), either(cmp(">", high), cmp("<", low)),
        both(between(a, None), inverse(left)), inverse(either(span, inverse(span)))
    ][index]


def runs(keys):
    result = []
    for k in keys:
        if result and result[-1][1] + 1 == k:
            result[-1][1] = k
        else:
            result.append([k, k])
    return result


def frozen():
    cases = []
    for split, size in (("calibration", 64), ("holdout", 32)):
        for i in range(size + 8):
            n = len(cases)
            low, high = -20 - n * 71 % 161, 21 + n * 43 % 179
            rate = 30000 + (n * 197 % 171) * 1000
            col = ("hue", "HUE", "Hue")[n % 3]
            table = ("paints", "Paints")[n % 2]
            ident = f"mica-{n+1:03d}"
            regular = i < size
            if regular:
                j = i * 13 % 32
                pred, evaluate = expression(col, low, high, j)
                values = [(k, evaluate(k)) for k in range(low, high + 1)]
                yes = [k for k, v in values if v is True]
                ranges = runs(yes)
                unknown = runs(k for k, v in values if v is None)
                rows = len(yes) * rate
                if (j + 8 * (i // 32 if size == 64 else 2)) % 24 < 16 and j < 24:
                    limit = rows - (1 if n % 2 else rate // 2)
                else:
                    limit = rows + (0 if rows and n % 3 else rate)
                expected = "over" if rows > limit else "within"
            else:
                pred = (
                    ("abs(hue) < 7", "hue + 1 >= 5", "hue < 2.5", "hue = $1",
                     "hue * 3 <> 9", "hue = hue", "hue % 7 = 1", "round(hue::numeric) > 3")
                    if split == "calibration" else
                    ("abs(HUE) >= 12", "1 - hue < 0", "hue >= -0.25", "$1 <= hue",
                     "hue / 2 = 4", "hue <= hue", "hue % 3 <> 0", "sign(hue) = 1")
                )[i - size]
                ranges = unknown = rows = None
                expected, limit = "unknown", 4 * rate
            prefix = ("-- 色彩\n" if n % 3 == 1 else "") + f"SELECT {col} FROM {table} "
            source = prefix + "WHERE " + pred + ";"
            cases.append(dict(id=ident, file=ident + ".sql", source=source,
                              start=len(prefix.encode()), end=len(source.encode()) - 1,
                              group="regular" if regular else "protection", split=split,
                              expected=expected, ranges=ranges, unknownRanges=unknown, rows=rows,
                              contract=dict(column="hue", minKey=low, maxKey=high,
                                            rowsPerKey=rate, maximumRows=limit)))
    return cases


def registration():
    cases = frozen()

    def digest(labels):
        data = [{k: v for k, v in c.items() if k == "id" or (k in LABELS) == labels}
                for c in cases]
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()

    return dict(inputs=digest(False), labels=digest(True),
                denominators={s: {g: sum(c["group"] == g and c["split"] == s for c in cases)
                                  for g in ("regular", "protection")}
                              for s in ("calibration", "holdout")})
