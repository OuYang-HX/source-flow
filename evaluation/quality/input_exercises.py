"""Observe exact AST positions and audit each conditional answer, including misses."""
from __future__ import annotations

from collections import Counter, defaultdict

from . import finite_positions as positions, contextual_evidence
from .input_cases import LANG, NAMES, PRIOR, SELECTORS, digest, freeze, population
from .replay import _check, _json
from .structural import _sha


def manifest():
    qs,ys = freeze()
    return dict(questions=digest(qs),labels=digest(ys),positive=sum(r["changed"] for r in ys),
                count=len(qs),facts=Counter(q["fact"] for q in qs),
                **positions.inventory(population(qs),SELECTORS))


def collect(inputs):
    return positions.collect(inputs,SELECTORS)


def observe(questions,reverse=False):
    from jstring import Inspector

    result,views = {},{}
    for q in reversed(questions) if reverse else questions:
        identity = digest([q["file"],q["source"]])
        if identity not in views:
            views[identity] = Inspector({q["file"]:q["source"]})

        def ask():
            return views[identity].assess(q["file"],**q["site"]["byteOffset"],
                                          fact=q["fact"],contract=q["contract"])

        reply = ask()
        _check(reply==ask(),"unstable finite assessment")
        result[q["id"]] = reply
    return result


def grade(q,y,reply):
    name = q["fact"]
    if (reply.get("file")!=q["file"] or list(reply.get("facts",{}))!=[name] or
            any(reply.get(k)!=v for k,v in q["site"].items())):
        return "wrong-location",None
    fact = reply["facts"][name]
    if fact.get("complete") is False and fact.get("reasons"):
        return ("wrong-partial" if fact.get("acceptance") or fact.get("witness") or
                fact.get("comparison") not in (None,"unknown") else "unknown"),None
    if (fact.get("complete") is not True or fact.get("reasons")!=[] or not fact.get("assumptions")
            or any(fact.get(k)!=v for k,v in q["site"].items())
            or any(k not in fact or _json(fact[k])!=_json(v) for k,v in y["expect"].items())):
        return "wrong-proof",None
    if name=="byte_order":
        observed = fact["comparison"]=="different"
    else:
        observed = not fact["acceptance"]["matches"]
    return ("conditional" if observed is y["changed"] else "wrong-direction"), observed


def tally(replies,hits):
    qs,ys = freeze()
    transport,reached = positions.account(population(qs),SELECTORS,hits)
    _check(replies.keys()=={q["id"] for q in qs},"missing finite assessment")
    stats,counts,grades,rows = {},defaultdict(Counter),Counter(),{}
    for q,y in zip(qs,ys,strict=True):
        key,code = q["id"],y["code"]
        _check(key==y["id"],"different finite question order")
        category,actual = grade(q,y,replies[key])
        delivered = digest([q["file"],q["source"]]) in reached
        if not delivered:
            actual = None
            if not category.startswith("wrong"):
                category = "unreached"
        grades[category] += 1
        rows[key] = dict(delivered=delivered,grade=category,observed=actual,expected=y["changed"])
        contextual_evidence._record(counts,code,q["file"],y["changed"],actual,conditional=True)
        lang = LANG.get(q["file"].split(".")[-1],"sql")
        if category.startswith("wrong"):
            counts[code,lang]["badProof"] += 1
    additions = []
    original = {(code,LANG[ext]) for code,ext in PRIOR}
    for (code,lang),group in sorted(counts.items()):
        stats.setdefault(str(code),{})[lang] = group
        if ((code,lang) not in original and group["correctPositive"] and group["correctNegative"]
                and not group["wrong"] and not group["badProof"]):
            additions.append(dict(cwe=code,language=lang,contract=NAMES[code],
                                  **{k:group[k] for k in ("positive","negative","positiveMissed",
                                                          "negativeRetained","unknown")}))
    return additions,dict(transport=transport,grades=grades,stats=stats,rows=rows,
                          equivalence=_sha(_json(replies)))
