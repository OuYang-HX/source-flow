"""Strict auditing of one-input paper comparisons, including the control lanes."""

from __future__ import annotations

from collections import Counter, defaultdict

from .type_cases import (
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


def _same(row, fields):
    for key, value in fields.items():
        require(key in row and encoded(row[key]) == encoded(value), "invalid " + key)


def _messages(items):
    return type(items) is list and bool(items) and all(type(t) is str and t.strip() for t in items)


def _audit(q, y, reply):
    role = y["role"]
    if "rejected" in reply:
        require(
            role == "invalid"
            and reply["rejected"] == "ValueError"
            and _messages([reply["reason"]])
            and set(reply) == {"rejected", "reason"},
            "unexpected request rejection",
        )
        return "rejected", None
    require(role != "invalid", "malformed contract accepted")
    _same(reply, dict(file=q["file"], **q["site"]))
    require(list(reply["facts"]) == [q["fact"]], "unrequested or missing fact")
    fact = reply["facts"][q["fact"]]
    _same(fact, dict(kind="type-partitions", **q["site"]))
    require(type(fact["work"]) is int and 0 <= fact["work"] <= 8192, "invalid work")
    if fact["complete"] is False:
        _same(
            fact,
            dict(
                status="unknown",
                verdict="unknown",
                assumptions=[],
                parameters=[],
                probes=[],
                inputs=None,
                counts=None,
                trueBits=None,
                falseBits=None,
                trueWitness=None,
                falseWitness=None,
                acceptance=None,
            ),
        )
        require(_messages(fact["reasons"]), "no reason for abstention")
        return ("abstained" if role in ("depth", "value") else "unknown"), None
    if role in ("value", "depth"):
        return "overclaim", None
    require(_messages(fact["assumptions"]), "missing domain assumptions")
    premise = " ".join(fact["assumptions"]).lower()
    lang = "python" if q["file"].endswith(".py") else "ecmascript"
    require(
        "closed" in premise and lang in premise and (not q["file"].endswith(".ets") or "arkts" in premise),
        "unqualified result",
    )
    _same(fact, y["expect"])
    comparison = fact["acceptance"]
    if comparison is None:
        require("accepted" not in q["contract"], "missing comparison")
        return "no-policy", None
    if comparison["missingCount"]:
        return ("two-sided" if comparison["extraCount"] else "only-missing"), None
    return "conditional", comparison["extraCount"] > 0


def grade(q, y, reply, anchored=True):
    try:
        category, direct = _audit(q, y, reply)
        reasons = []
    except (ValueError, IndexError, TypeError, KeyError, AttributeError) as exc:
        category, direct, reasons = "wrong-proof", None, [str(exc)]
    expected = y["changed"]
    if direct is not None and direct is not expected:
        category = "overclaim" if expected is None else "wrong-direction"
    if not anchored and category not in ("wrong-proof", "wrong-direction", "overclaim"):
        category = "missing-position"
    return dict(
        id=q["id"],
        family=y["family"],
        role=y["role"],
        language=LANG[q["file"].rsplit(".", 1)[1]],
        cwe=y["cwe"],
        anchored=anchored,
        category=category,
        expected=expected,
        direct=direct,
        actual=direct if anchored else None,
        reasons=reasons,
    )


def tally(answers, hits):
    from . import contextual_evidence, finite_positions

    qs, ys = freeze()
    transport, reached = finite_positions.account(population(qs), SELECTORS, hits)
    require(answers.keys() == {q["id"] for q in qs}, "incomplete answers")
    counts, rows = defaultdict(Counter), []
    for q, y in zip(qs, ys, strict=True):
        key = q["id"]
        require(key == y["id"], "out-of-order labels")
        row = grade(q, y, answers[key], source_id(q) in reached)
        rows.append(row)
        # Control lanes are associated with the language panel but never enter its target counts.
        group = counts[1287, row["language"]]
        category = row["category"]
        group.update(
            items=1,
            anchored=int(row["anchored"]),
            badProof=int(category in ("wrong-proof", "overclaim", "wrong-direction")),
        )
        if row["expected"] is None:
            group.update(
                controls=1,
                failedControls=int(
                    category not in {"abstained", "no-policy", "two-sided", "only-missing", "rejected"}
                ),
            )
        else:
            contextual_evidence._record(
                counts, y["cwe"], q["file"], row["expected"], row["actual"], conditional=True
            )

    stats, additions = {}, []
    for (code, lang), group in sorted(counts.items()):
        stats.setdefault(str(code), {})[lang] = group
        if (
            (code, lang) in OPEN
            and group["correctPositive"]
            and group["correctNegative"]
            and not group["wrong"]
            and not group["badProof"]
            and not group["failedControls"]
            and group["anchored"] == group["items"]
        ):
            additions.append(
                dict(
                    cwe=code,
                    language=lang,
                    contract=NAMES[code],
                    **{
                        k: group[k]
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
