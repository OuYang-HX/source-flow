"""Audit all mapping positions and witnesses against the paper tables."""

from __future__ import annotations

from collections import Counter, defaultdict

from .mapping_cases import (
    LANG,
    NAMES,
    OPEN,
    SELECTORS,
    digest,
    encoded,
    freeze,
    population,
    require,
    source_id,
)


def _match(result, expected):
    for name, value in expected.items():
        require(name in result and encoded(result[name]) == encoded(value), "different " + name)


def _texts(lines):
    return type(lines) is list and bool(lines) and all(type(s) is str and s.strip() for s in lines)


def _check(q, y, result):
    ext = q["file"].rsplit(".", 1)[1]
    _match(result, dict(file=q["file"], language=LANG[ext], **q["site"]))
    require(list(result["facts"]) == [q["fact"]], "expected one selected fact")
    fact = result["facts"][q["fact"]]
    _match(fact, dict(kind="field-mapping", **q["site"]))
    require(type(fact["work"]) is int and 0 <= fact["work"] <= 8192, "invalid work counter")
    if fact["complete"] is False:
        _match(
            fact,
            dict(
                comparison="unknown",
                shape=None,
                parameter=None,
                expression=None,
                fields=[],
                missing=[],
                assumptions=[],
                witness=None,
            ),
        )
        require(_texts(fact["reasons"]), "missing abstention reason")
        return ("abstained" if y["role"] == "unsupported" else "unknown"), None
    if y["expect"] is None:
        return "overclaim", None
    require(_texts(fact["assumptions"]), "missing premises")
    terms = " ".join(fact["assumptions"]).lower()
    required = ["closed", "independent", "python" if ext == "py" else "ecmascript"]
    if ext in ("ts", "tsx"):
        required.append("typescript")
    require(all(t in terms for t in required), "incomplete language or domain premises")
    if (
        fact["comparison"] in ("equivalent", "different")
        and fact["comparison"] != y["expect"]["comparison"]
    ):
        return "wrong-direction", fact["comparison"] == "different"
    _match(fact, y["expect"])
    return ("conditional" if y["role"] == "value" else "shape"), fact["comparison"] == "different"


def grade(q, y, result, anchored=True):
    try:
        category, direct = _check(q, y, result)
        reasons = []
    except (ValueError, TypeError, IndexError, KeyError, AttributeError) as exc:
        category, direct, reasons = "wrong-proof", None, [str(exc)]
    if not anchored and category not in ("wrong-proof", "wrong-direction", "overclaim"):
        category = "missing-position"
    return dict(
        id=q["id"],
        cwe=y["cwe"],
        language=LANG[q["file"].rsplit(".", 1)[1]],
        family=y["family"],
        role=y["role"],
        expected=y["changed"],
        anchored=anchored,
        category=category,
        direct=direct,
        actual=direct if anchored else None,
        reasons=reasons,
    )


def tally(answers, hits):
    from . import contextual_evidence, finite_positions

    qs, ys = freeze()
    transport, reached = finite_positions.account(population(qs), SELECTORS, hits)
    require(answers.keys() == {q["id"] for q in qs}, "incomplete mapping stream")
    counts, rows = defaultdict(Counter), []
    for q, y in zip(qs, ys, strict=True):
        key = q["id"]
        require(key == y["id"], "different ordering")
        row = grade(q, y, answers[key], source_id(q) in reached)
        rows.append(row)
        group = counts[1474, row["language"]]
        label = row["category"]
        group.update(
            items=1,
            anchored=int(row["anchored"]),
            badProof=int(label in ("wrong-proof", "wrong-direction", "overclaim")),
        )
        if row["role"] == "value":
            contextual_evidence._record(
                counts, y["cwe"], q["file"], row["expected"], row["actual"], conditional=True
            )
            group.update(points=y["points"], checkedPoints=y["points"] if label == "conditional" else 0)
        elif row["role"] == "shape":
            group.update(structural=1, checkedStructural=int(label == "shape"))
        else:
            group.update(unsupported=1, abstained=int(label == "abstained"))
    additions, stats = [], {}
    for (code, lang), g in sorted(counts.items()):
        stats.setdefault(str(code), {})[lang] = g
        if (
            (code, lang) in OPEN
            and g["positive"] == g["correctPositive"] > 0
            and g["negative"] == g["correctNegative"] > 0
            and not g["unknown"]
            and not g["wrong"]
            and not g["badProof"]
            and g["structural"] == g["checkedStructural"]
            and g["abstained"] == g["unsupported"]
            and g["anchored"] == g["items"]
        ):
            additions.append(
                dict(
                    cwe=code,
                    language=lang,
                    contract=NAMES[code],
                    **{
                        k: g[k]
                        for k in ("positive", "negative", "positiveMissed", "negativeRetained", "unknown")
                    },
                )
            )
    return additions, dict(
        transport=transport,
        grades=Counter(r["category"] for r in rows),
        stats=stats,
        rows=rows,
        raw=digest(answers),
    )
