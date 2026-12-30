"""Fixed queries for the classroom sequence boards. No lesson is executed."""
from __future__ import annotations

from collections import Counter

from jstring import Inspector, Request
from . import palette_anchors as locator, palette_cost as cost, palette_grading as grading
from .replay import _check, _json
from .scaling import HERE, digest, read

ENGINE = "f3d74c5a07103fbd5a60dd32b0bb96b444bfc8903cbe5a35707f22a8d5596809"
PREVIOUS = "8cebeaa0e1fed12667b37687f487f758ccd96621cb38285aa4a1a24a7afadd40"
REGISTRATIONS = {
    "palette_cases": (
        "51f5ad65501aa5bcc49178609732f02ae69cf192579ee1543da2e9033ab3decd",
        "a42df1bbdad9545e85b1378fe89fd6f01cab4bb7a554ab7a68a991e7790cbc31",
    ),
    "palette_rows": (
        "7be1b31f9aa80e8f3d4a7e465f7851b8fe1e3e1956c944aa42147ec7f5eb3e06",
        "8e8d09614829ffb7eef564ffb965c734cc16fda9d020d681cf84bf4fa6c99d0e",
    ),
}
LANGUAGES = frozenset({"java", "javascript", "typescript", "tsx", "arkts",
                       "python", "go", "c", "cpp", "rust", "sql"})
FACT = "sequence_state"
ROOT = HERE / "results" / "palette"
_UNKNOWN = {"unsupported", "indeterminate", "exhausted"}


def boards():
    from . import palette_cases, palette_rows
    items = []
    for module in (palette_cases, palette_rows):
        name = module.__name__.split(".")[-1]
        registration, source = REGISTRATIONS[name]
        entry = HERE / "results" / name / "registration.json"
        _check(digest(entry) == registration and digest(HERE / f"{name}.py") == source
               and _json(read(entry)) == _json(module.registration()), "changed registration")
        items.extend(module.frozen())
    _check(len(items) == len({c["id"] for c in items}) == 407, "changed denominator")
    _check({c["language"] for c in items} == LANGUAGES, "missing language")
    _check(Counter((c["language"] == "sql", c["group"]) for c in items) ==
           {(False, "regular"): 330, (False, "protection"): 33,
            (True, "regular"): 36, (True, "protection"): 8}, "wrong group counts")
    return items


def _selections(cases):
    return [{k: c[k] for k in ("id", "language", "source")} for c in cases]


def _queries(case, *, previous=False):
    where = case["file"], case["start"], case["end"]
    commands = []
    if case["language"] != "sql":
        commands.append(Request(*where, "state"))
    if not previous:
        commands.append(Request(*where, FACT))
        commands.append(Request(*where, FACT, dict(require="length-prefix")))
        if case["language"] != "sql":
            commands.extend(Request(*where, FACT, dict(marker=case["marker"], require=m))
                            for m in ("no-loss", "no-gain", "preserve"))
    return commands


def _execute(case, requests):
    view = Inspector({case["file"]: case["source"]})
    answers = [d.to_dict() for d in view.decide_many(requests)]
    others = [d.to_dict() for d in view.decide_many(reversed(requests))]
    _check(_json(answers) == _json(others[::-1]), "different batch order")
    separate = [Inspector({case["file"]: case["source"]}).decide(r).to_dict() for r in requests]
    _check(_json(answers) == _json(separate), "different individual request")
    return answers


def _hit(c, points):
    return [c["start"], c["end"]] in points[c["id"]]


def capture(binary, grammars, *, previous=False):
    cases = boards()
    points = locator.anchors(_selections(cases), binary, grammars)
    answers = {c["id"]: _execute(c, _queries(c, previous=previous))
               for c in cases if _hit(c, points) and (not previous or c["language"] != "sql")}
    return dict(anchors=points, answers=answers)


def legacy(packet):
    cases = boards()
    points = packet["anchors"]
    answers = {c["id"]: packet["answers"][c["id"]][:1] for c in cases
               if c["language"] != "sql" and _hit(c, points)}
    return dict(anchors=points, answers=answers)


def _fact(c, row, kind):
    reason = row["reason"]
    _check(set(row) == {"reason", "answer", "diagnostics"} and type(row["diagnostics"]) is list
           and reason in _UNKNOWN | {"solved"}, "wrong decision schema")
    if reason in _UNKNOWN and row["answer"] is None:
        _check(row["diagnostics"], "missing diagnostics")
        return None
    answer = row["answer"]
    _check(answer["file"] == c["file"] and answer["language"] == c["language"]
           and _json(answer["byteOffset"]) == _json(dict(start=c["start"], end=c["end"]))
           and set(answer["facts"]) == {kind}, "wrong selection")
    return answer["facts"][kind]


def _span(c, item):
    source = c["source"].encode()
    offset = item["byteOffset"]
    start, end = offset["start"], offset["end"]
    _check(type(start) is type(end) is int and 0 <= start < end <= len(source)
           and item["line"] == source[:start].count(b"\n") + 1, "wrong source location")
    return source[start:end].decode()


def _integer(c, row):
    fact = _fact(c, row, "state")
    if row["reason"] == "solved" and fact["kind"] == "integer" and fact["complete"] is True:
        _check(type(fact["value"]) is int, "wrong scalar shape")
        return fact["value"]
    return None


def _observe(c, rows):
    language = c["language"]
    sql = language == "sql"
    contracts = _queries(c)[0 if sql else 1:]
    reason = rows[0]["reason"]
    baseline, comparisons, observation = None, {}, None
    for req, row in zip(contracts, rows, strict=True):
        _check(row["reason"] == reason, "contract changed solver status")
        fact = _fact(c, row, FACT)
        if fact is None:
            continue
        _check(fact["kind"] == "sequence-state" and fact["status"] == reason
               and fact["complete"] is (reason == "solved") and fact["reasons"] == row["diagnostics"],
               "bad fact")
        if reason in _UNKNOWN:
            _check(fact["reasons"] and fact["comparison"] == "unknown" and
                   not {"initial", "final", "value", "index", "length"}.intersection(fact),
                   "incomplete result with values")
            continue
        _check(fact["assumptions"] and not fact["reasons"] and type(fact["length"]) is int and
               fact["length"] == len(fact["final"]), "wrong length")
        if not req.contract:
            _check(fact["comparison"] == "unrequested" and "metric" not in fact, "implicit metric")
            baseline = fact
            if sql:
                _check(fact["storage"] == "projection" and
                       fact["projection"]["byteOffset"] == row["answer"]["byteOffset"] and
                       fact["projection"]["file"] == c["file"], "bad projection")
                observation = fact["final"]
            else:
                _check(fact["allocation"]["file"] == c["file"] and len(fact["origin"]) >= 2,
                       "bad origin")
                for position in [fact["allocation"], *fact["origin"], *fact["writes"]]:
                    _span(c, position)
                observation = {k: fact[k] for k in ("initial", "final", "index", "value")}
                observation["aliases"] = [_span(c, p) for p in fact["aliasDeclarations"]]
            continue
        key = req.contract["require"]
        extra = dict(metric=key, comparison=fact["comparison"])
        _check(fact["comparison"] in {"matches", "differs"}, "invalid comparison")
        if key != "length-prefix":
            extra.update(initialCount=baseline["initial"].count(c["marker"]),
                         finalCount=baseline["final"].count(c["marker"]))
        _check(_json(fact) == _json(dict(baseline, **extra)), "contract changed evidence")
        if key == "preserve":
            _check((fact["comparison"] == "matches") ==
                   (comparisons["no-loss"] and comparisons["no-gain"]), "inconsistent preservation")
        else:
            comparisons[key] = fact["comparison"] == "matches"
    if reason != "solved":
        return dict(reason=reason)
    return dict(reason=reason, observed=observation, comparisons=comparisons)


def _compare(cases, raw, results):
    table, differences, storage, guards = {}, [], [], []
    for c in cases:
        key, lang = c["id"], c["language"]
        if lang == "sql":
            continue
        data = results.get(key)
        old = _integer(c, raw[key][0]) if data else None
        value = data["observed"]["value"] if data and data["reason"] == "solved" else None
        if c["group"] == "protection":
            guards.append(dict(id=key, legacyInteger=old, sequenceInteger=value))
            continue

        def status(n):
            if not data:
                return "misses"
            if n is None:
                return "unknown"
            return "exact" if n == c["truth"]["value"] else "wrong"

        before, after = status(old), status(value)
        for name in ("all", lang, c["mode"]):
            summary = table.setdefault(name, dict(state=Counter(), sequence_state=Counter(),
                                                  transitions=Counter()))
            summary["state"][before] += 1
            summary[FACT][after] += 1
            summary["transitions"][before + "-" + after] += 1
        if before != after or before == "wrong":
            differences.append(dict(id=key, state=before, sequence_state=after,
                                    old=old, new=value, truth=c["truth"]["value"]))
        if value is not None:
            expected = "native" if lang in {"c", "cpp"} else c["mode"]
            obtained = raw[key][1]["answer"]["facts"][FACT]["storage"]
            if obtained != expected:
                storage.append(dict(id=key, expected=expected, obtained=obtained))
    return dict(summary=table, changes=differences, storageErrors=storage, controls=guards)


def score(packet):
    cases = boards()
    points, raw = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and
           _json(points) == _json(locator.positions(_selections(cases))), "different site inventory")
    _check(raw.keys() == {c["id"] for c in cases if _hit(c, points)}, "different hit set")
    results = {}
    for c in cases:
        name = c["id"]
        if name in raw:
            off = 0 if c["language"] == "sql" else 1
            results[name] = _observe(c, raw[name][off:])
    result = grading.grade(cases, points, results)
    result.update(sites=sum(map(len, points.values())), targets=len(results),
                  scalar=_compare(cases, raw, results))
    return result


def workload(packet):
    jobs, expected, groups = [], {}, {"both-exact": []}
    for c in boards():
        name = c["id"]
        if c["language"] == "sql" or name not in packet["answers"]:
            continue
        jobs.append({k: c[k] for k in ("id", "file", "source", "start", "end")})
        old, new = packet["answers"][name][:2]
        expected[name] = {"state": old, FACT: new}
        for key in ("lang-" + c["language"], c["mode"], c["group"]):
            groups.setdefault(key, []).append(name)
        if (c["group"] == "regular" and _integer(c, old) == c["truth"]["value"] and
                new["reason"] == "solved" and new["answer"]["facts"][FACT]["value"] ==
                c["truth"]["value"]):
            groups["both-exact"].append(name)
    return jobs, expected, groups
