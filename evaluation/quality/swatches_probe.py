"""Check exact changes of finite text values across PRs. Never publish the solver's strings."""
from collections import Counter
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_pages
from . import axis_probe as selector, fact_cost as cost, folio_probe as text, paired_questions as paired
from .replay import _check, _json

HASHES = {
    "generator": "b2ed973b74e29f17467758046370aeb19d49069f0d6b3488344ffe253f99220d",
    "registration": "62d5d651c8aab32ce33737346dd52c4584bbdde22954cd8eda4333671bc9bae8",
    "cases": "5bcb1ec72e6439a27dbf50874e9234ded034552d2db44a165ddf615d9d718348",
    "size": 144
}
LANGUAGES = text.LANGUAGES["return-text"]
SIDES = ("before", "after")
BUCKETS = ("same", "changed", "added", "removed", "excluded")


def boards():
    rows = paired.registered("swatches", HASHES)
    _check(Counter((r["language"], r["split"], r["group"], r["expected"]) for r in rows) ==
           {(lang, phase, group, tag): n for lang in LANGUAGES for phase in paired.SPLITS
            for group, tags, n in (("regular", ("equal", "changed"), 5),
                                   ("protection", ("unknown",), 2)) for tag in tags},
           "different paired examples")
    _check(len({c["family"] for c in rows}) == 24 and
           len({(c["family"], c["language"]) for c in rows}) == 144, "different paired families")
    for row in rows:
        old, new = row["oldValues"], row["newValues"]
        if row["group"] == "regular":
            _check(all(type(group) is list and len(group) == 1 << row["inputs"] and
                       all(x is None or type(x) is str for x in group) for group in (old, new))
                   and row["expected"] == ("equal" if old == new else "changed"), "invalid paired oracle")
        else:
            _check(old is new is None, "unexpected guard answers")
    return rows


def _points(cases, binary=None):
    batch = [dict(id=c["id"] + "/" + side, language=c["language"], source=c[side]["source"])
             for c in cases for side in SIDES]
    groups = selector._points(batch, binary)
    return {c["id"]: {s: groups[c["id"] + "/" + s] for s in SIDES} for c in cases}


def _located(c, anchors):
    return all([c[s]["start"], c[s]["end"]] in anchors[c["id"]][s] for s in SIDES)


def _job(c):
    return {k: c[k] for k in ("id", "file", "before", "after")}


def _arguments(job, arm):
    file = job["file"]
    args = dict(captures="X", facts=text.FACT, contract=text.OLD if arm == "legacy" else text.NEW)
    for side in SIDES:
        selection = job[side]
        raw, start, end = selection["source"].encode(), selection["start"], selection["end"]
        index = dict(text=raw[start:end].decode(), range=dict(byteOffset=dict(start=start, end=end)))
        args[side] = {file: raw}
        args[side + "_records"] = [dict(index, file=file, ruleId="read-" + file.rsplit(".", 1)[-1],
                                        metaVariables=dict(single=dict(X=index)))]
    if arm == "after":
        args["align_text_parameters"] = True
    return args


def _run(options):
    full = review(**options)
    pending = review(**options, pending_only=True)
    _check(pending == dict(full, pendingOnly=True, items=[i for i in full["items"] if i["needsReview"]])
           and list(context_pages(full)) == list(context_pages(pending)), "different pending review")
    return full


def capture(binary, *, baseline=False):
    cases = boards()
    points = _points(cases, binary)
    answers = {}
    for c in cases:
        if _located(c, points):
            job = _job(c)
            old = _run(_arguments(job, "legacy"))
            values = [old]
            if not baseline:
                plain = _run(_arguments(job, "before"))
                aligned = _run(_arguments(job, "after"))
                restored = {key: val for key, val in aligned.items() if key != "textAlignment"}
                restored["items"] = [{k: v for k, v in item.items() if k != "textDelta"}
                                     for item in aligned["items"]]
                _check(_json(plain) == _json(restored), "text comparison altered the ordinary review")
                values.extend((plain, aligned))
            answers[c["id"]] = values
    return dict(anchors=points, answers=answers)


legacy = text.legacy


def _oracle(c):
    groups = {k: [] for k in BUCKETS}
    for i, (left, right) in enumerate(zip(c["oldValues"], c["newValues"], strict=True)):
        if left is None:
            kind = "excluded" if right is None else "added"
        elif right is None:
            kind = "removed"
        else:
            kind = "same" if left == right else "changed"
        groups[kind].append(i)
    return dict(groups, inputs=1 << c["inputs"], comparison=c["expected"], status="solved", complete=True)


def _observe(c, report, arm, anchors):
    # The normal PR queue does not assert that an unresolved pair changed.
    items = report["items"]
    sent = report["summary"]["needsReview"] > 0
    if len(items) != 1 or not all(side in items[0] for side in SIDES):
        return dict(outcome="unpaired", sent=sent)
    row = items[0]
    for side in SIDES:
        _check(row[side]["byteOffset"] == {k: c[side][k] for k in ("start", "end")},
               "misplaced paired text read")
    left, right = (row[s]["facts"][text.FACT] for s in SIDES)
    if arm == "before":
        # A diagnostic only. The prior engine supplies two partitions and
        # does not claim the private values have cross-revision identities.
        if not left["complete"] or not right["complete"] or left["inputs"] != right["inputs"]:
            return dict(outcome="refused" if c["group"] == "protection" else "unknown", sent=True)
        if c["group"] == "protection":
            return dict(outcome="failed", sent=True)
        different = any(left[k] != right[k] for k in ("groups", "excluded"))
        matched = different == (c["expected"] == "changed")
        return dict(outcome="exact" if matched else "wrong", sent=different)
    _check(report["textAlignment"] == "position", "missing alignment")
    delta = row["textDelta"]
    if not delta["complete"]:
        _check(delta["comparison"] == "unknown" and delta["reasons"] and
               not set(delta).intersection(BUCKETS), "unexpected partial comparison")
        return dict(outcome="refused" if c["group"] == "protection" else "unknown", sent=True)
    if c["group"] == "protection":
        return dict(outcome="failed", sent=delta["comparison"] != "equal")
    return dict(outcome="exact" if _json(_oracle(c)) == _json(delta) else "wrong",
                sent=delta["comparison"] != "equal")


def score(packet):
    cases = boards()
    points, answers = packet["anchors"], packet["answers"]
    _check(set(packet) == {"anchors", "answers"} and _json(points) == _json(_points(cases))
           and set(answers) == {c["id"] for c in cases if _located(c, points)}, "different paired positions")
    current = {}
    queue = dict(legacy=0, plain=0, aligned=0)
    for key, (prior, plain, aligned) in answers.items():
        for name, report in zip(queue, (prior, plain, aligned), strict=True):
            queue[name] += report["summary"]["needsReview"]
        current[key] = [prior, aligned]
    results = paired.report(cases, points, current, _observe, lambda c: c["expected"] == "changed")
    results.update(queue=queue, positions=sum(len(p[s]) for p in points.values() for s in SIDES))
    return results


def workload(packet):
    jobs, expected, groups = paired.workload(boards(), packet["answers"], _job, first=1, last=2)
    for arm in expected.values():
        for key, report in arm.items():
            arm[key] = dict(sha256=cost._digest(report))
    return jobs, expected, groups


class _Timer(cost.Comparison):
    def header(self, jobs, engine):
        projected = [dict(id=j["id"], file=j["file"], **j["after"]) for j in jobs]
        return dict(super().header(projected, engine), jobsSha256=cost._digest(jobs),
                    protocol="positional-text-alignment-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            args = _arguments(job, arm)
            start = perf_counter_ns()
            full = review(**args)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            brief = review(**args, pending_only=True)
            repeat.append(perf_counter_ns() - start)
            _check(brief == dict(full, pendingOnly=True, items=[i for i in full["items"] if i["needsReview"]]),
                   "inconsistent paired results")
            values.append([job["id"], dict(sha256=cost._digest(full))])
        return dict(cold=cold, repeat=repeat, answersSha256=cost._digest(values), engineSha256=engine), values


TIMER = _Timer(text.FACT, text.NEW, dict(text.NEW, alignTextParameters=True))
