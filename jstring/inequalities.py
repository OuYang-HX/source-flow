"""Bounded conjunctions of affine questions on one complete argument tuple."""
from .argument_bounds import _MAX

MAX_TERMS, MAX_FORMS = 8, 8


def valid(rows):
    """Last column is a constant. A comparison may ignore some arguments."""
    if type(rows) is not list or not 1 <= len(rows) <= MAX_FORMS:
        return False
    width = len(rows[0]) if type(rows[0]) is list else 0
    return (2 <= width <= MAX_TERMS+1 and all(
        type(row) is list and len(row) == width and
        all(type(w) is int and -_MAX <= w <= _MAX for w in row) and any(row[:-1])
        for row in rows))


def labels(size):
    return [f"condition{i+1}" for i in range(size)]


def _box(row, ranges):
    return row[-1] + sum(min(w*a, w*b) for w, (a, b) in zip(row[:-1], ranges, strict=True))


def _margin(projection, row, terms):
    # The predicate is evaluated in mathematical integers. Source expressions
    # have already passed the smaller signed intermediate checks in _Projection.
    offset = row[-1]
    coeff = {}
    projection.spend(len(terms))
    for w, form in zip(row[:-1], terms, strict=True):
        if w:
            projection.spend(len(form.coefficients))
            offset += w * form.origin
            for k, value in form.coefficients.items():
                coeff[k] = coeff.get(k, 0) + w * value
    a, b = projection.parameter
    return offset + sum(min(w*a, w*b) for w in coeff.values())


def measure(projection, roots, rows, *, margin=_margin):
    ranges = [[_MAX, -_MAX] for _ in roots]
    minima = None
    tests = []
    for terms in projection.vectors(roots):
        for span, form in zip(ranges, terms, strict=True):
            projection.spend(1 + len(form.coefficients))
            a, b = form.endpoints(projection.parameter)
            span[0], span[1] = min(span[0], a), max(span[1], b)
        values = [margin(projection, row, terms) for row in rows]
        tests.append([v >= 0 for v in values])
        minima = values if minima is None else [min(x, y) for x, y in zip(minima, values, strict=True)]
    separate = [_box(row, ranges) for row in rows]
    info = dict(parameter=list(projection.parameter), ranges=ranges, forms=[r.copy() for r in rows],
                margins=minima, minimumMargin=min(minima), independent=separate, independentMinimum=min(separate))
    return dict(comparison="absent" if min(minima) >= 0 else "present", callerCases=len(tests),
                tests=tests, axes=labels(len(rows)), independentTests=[n >= 0 for n in separate],
                dimensions=[len(roots), len(rows)], numeric=info)


def verify(f):
    """Check redacted dimensions, and recompute the independent bound when numbers are present."""
    from .review_queue import _clear

    shape, separate = f.get("dimensions"), f.get("independentTests")
    if (type(shape) is not list or len(shape) != 2 or not all(type(n) is int for n in shape)
            or not 1 <= shape[0] <= MAX_TERMS or not 1 <= shape[1] <= MAX_FORMS
            or f.get("axes") != labels(shape[1]) or type(separate) is not list or len(separate) != shape[1]
            or not all(type(item) is bool for item in separate)):
        return False
    if "numeric" not in f:
        return True

    def pair(box):
        return (type(box) is list and len(box) == 2 and all(type(x) is int for x in box)
                and -_MAX <= box[0] <= box[1] <= _MAX)

    info = f["numeric"]
    if not _clear(info) or not pair(info.get("parameter")) or not valid(info.get("forms")):
        return False
    rows, ranges = info["forms"], info.get("ranges")
    if (len(rows) != shape[1] or len(rows[0])-1 != shape[0] or type(ranges) is not list
            or len(ranges) != shape[0] or not all(map(pair, ranges))
            or any(type(info.get(k)) is not int for k in ("minimumMargin", "independentMinimum"))
            or any(type(info.get(k)) is not list or len(info[k]) != len(rows)
                   or not all(type(v) is int for v in info[k]) for k in ("margins", "independent"))):
        return False
    minima = info["margins"]
    lower = [_box(row, ranges) for row in rows]
    upper = [-_box([-w for w in row], ranges) for row in rows]
    return (lower == info["independent"] and separate == [n >= 0 for n in lower]
            and info["independentMinimum"] == min(lower) and info["minimumMargin"] == min(minima) >= 0
            and all(a <= m <= b for a, m, b in zip(lower, minima, upper, strict=True)))
