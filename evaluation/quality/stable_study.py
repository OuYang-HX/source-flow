"""Offline signed integer projections with independent full-domain and transfer checks."""
from __future__ import annotations

from collections import Counter
import gzip
from hashlib import sha256
from itertools import product
import json
import tarfile

from tree_sitter import Parser

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from jstring.languages import grammar
from . import local_predicates as prior, stable_cases as cases, stable_cost as cost
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ENGINE = "1a6a017c8d1314791e15d4b94c7756d10e6b0c53de329c5c2eca9ee4f6668802"
FIRST = "8f23789d5f2b108299ef3d65e62675ed9e5c74d6cb79e6057513a9d95c06f7d2"
PREVIOUS = "86f19da1ab957af32cbf13a2d46e27324928e696b4ad34831b95b4f60a9c736a"
WORK = "abac34c1b449df07945f2631b39382bfc1c28128e9f80f5772bb700ce755eb40"
REGISTRATION = "bc5cba4c942074ccc9c854000c200f0d61f948a4e55e8067ad55570673416766"
ARCHIVE = "04719aa73472bce56de1e3e4632f8c7b6e734f7adf27eb1e0a78e822fb38d944"
ROOT = cases.REGISTRATION.parent.parent / "stable"
SOURCES = [
    "evaluation/quality/local_predicate_audit.py",
    "evaluation/quality/local_predicate_cases.py",
    "evaluation/quality/local_predicates.md",
    "evaluation/quality/local_predicates.py",
    "tests/test_local_predicates.py"
]
OLD, NEW = "inferred_constraints", "stable_constraints"
HOSTS = ("linux-a", "linux-b", "windows")


def history(folder):
    path = folder / "first-arm.tar.gz"
    _check(digest(path) == ARCHIVE, "changed transfer archive")
    with tarfile.open(path, "r:gz") as archive:
        for name in SOURCES:
            _check(archive.extractfile(name).read() == (ROOT.parents[3] / name).read_bytes(),
                   "changed original method " + name)

        def record(name):
            return json.load(archive.extractfile(name + ".json"))

        queries, labels = prior.freeze()
        _check(record("fixed/questions") == queries and record("fixed/labels") == labels and
               record("fixed/manifest") == prior.manifest(), "changed transfer registration")
        replies, backwards = record("baseline/first"), record("baseline/reverse")
        grade = prior._project(queries, labels, replies, backwards)
        receipt = record("first-receipt")
        _check(grade == record("baseline/scores") and not grade["changedAnswers"] and not grade["changedScores"]
               and receipt["scores"] == prior.digest(grade) and receipt["summary"] == grade["report"]["summary"],
               "inconsistent transfer baseline")
    return queries, labels, replies, receipt["summary"]


def inputs():
    _check(digest(cases.REGISTRATION) == REGISTRATION, "changed primary registration")
    items = cases.frozen()
    jobs = [{k: c[k] for k in ("id", "file", "source", "start", "end")} for c in items]
    questions, labels = prior.freeze()
    _check(prior.digest(questions) == prior.Q_HASH and prior.digest(labels) == prior.Y_HASH, "transfer changed")
    for q in questions:
        jobs.append(dict(id=q["id"], file=q["file"], source=q["source"], **q["site"]["byteOffset"]))
    _check(len(jobs) == len({q["id"] for q in jobs}) == 430 and _sha(_json(jobs)) == WORK, "task order changed")
    return jobs


def _load(folder, key, sha):
    data = gzip.decompress((folder / (key + ".json.gz")).read_bytes())
    rows = json.loads(data)
    _check(_sha(data) == sha and data == _json(rows), "changed " + key)
    return rows


def _replay(jobs, answers):
    for reverse in (False, True):
        recent = None
        for q in (reversed(jobs) if reverse else jobs):
            file = q["file"]
            pair = file, q["source"]
            if pair != recent:
                view = Inspector({file: q["source"]})
                recent = pair
            facts = (NEW, OLD) if reverse else (OLD, NEW)
            requests = [Request(file, q["start"], q["end"], name) for name in facts]
            replies = view.decide_many(requests)
            for req, r in zip(requests, replies, strict=True):
                expected = answers[q["id"]][req.fact]
                single = Inspector({file: q["source"]}).decide(req).to_dict()
                _check(_json(single) == _json(r.to_dict()) == _json(expected), "changed reply " + q["id"])
                raw = view.at(file, q["start"], q["end"], facts=req.fact)
                _check(_json(raw) == _json(expected["answer"]), "different public view")


def _expression_type(q):
    """Identify bare integral reads separately from each method's declared return type."""
    source = q["source"].encode()
    tree = Parser(grammar("java")).parse(source)
    term = tree.root_node.descendant_for_byte_range(q["start"], q["end"])
    _check(not tree.root_node.has_error and term.byte_range == (q["start"], q["end"])
           and term.parent.type == "return_statement", "expected one complete value expression")
    # Only bare reads and promoted integral operations occur in this fixed panel.
    if term.type == "binary_expression":
        return q["type"]
    _check(term.type == "identifier", "unregistered value shape")
    types = []
    pending = [tree.root_node]
    while pending:
        node = pending.pop()
        if node.type in {"formal_parameter", "variable_declarator"} and node.child_by_field_name("name").text == term.text:
            owner = node if node.type == "formal_parameter" else node.parent
            types.append(owner.child_by_field_name("type").text.decode())
        pending.extend(node.named_children)
    token, = types
    _check(token in prior.DOMAINS, "expected integral input")
    return token


def _primary():
    """Reconstruct every member, including holes not recorded as short lists."""
    items, labels = [], []
    for q, spec in zip(cases.frozen(), cases._plans(), strict=True):
        group, domain, _, _, _, oracle, protection, _ = spec
        _check((q["group"], q["protection"]) == (group, protection), "changed construction")
        axes = {"byte": (cases.BYTE,), "short": (cases.SHORT,), "pair": (cases.BYTE, cases.BYTE)}[domain]
        values = set()
        matched = 0
        seal = sha256()
        for n, arguments in enumerate(product(*axes), 1):
            v = oracle(*arguments)
            if v is not None:
                matched += 1
                values.add(v)
                seal.update(f"{n}:{v}\n".encode())
        _check(len(values) == q["distinct"] and seal.hexdigest() == q["digest"]
               and matched == q["matched"] and n == q["samples"], "inconsistent domain")
        token = _expression_type(q)
        runs = prior.points(*values)
        mode = "empty" if not runs else "full" if runs == [list(prior.DOMAINS[token])] else "narrow"
        line = q["source"].encode()[:q["start"]].count(b"\n") + 1
        items.append(dict(id=q["id"], source=q["source"], file=q["file"],
                          site=dict(line=line, byteOffset=dict(start=q["start"], end=q["end"]))))
        labels.append(dict(id=q["id"], family=group, inputType=domain, mode=mode,
                           track="protection" if protection else "core", storage=token,
                           transport=False, runs=runs))
    return items, labels


def _adapt(row, fact):
    """The original external grader accepts exactly one named fact."""
    if "exception" in row or row.get("answer") is None:
        return {}
    result = row["answer"]
    _check(set(result["facts"]) == {fact}, "changed fact name")
    value = result["facts"][fact]
    _check(value["complete"] == (row["reason"] == "solved")
           and value["reasons"] == row["diagnostics"], "decision and fact disagree")
    return dict(result, facts={OLD: value})


def _change(lhs, rhs):
    """Absolute quality and pairwise containment are independent measurements."""
    a, b = lhs["intersection"], rhs["intersection"]
    if a is None or b is None:
        return "bothAbsent" if a is b else "newAnswer" if a is None else "newAbstention"
    if a == b:
        return "same"
    if prior._contains(a, b):
        return "narrower"
    if prior._contains(b, a):
        return "wider"
    return "incomparable"

def _evaluate(qs, ys, answers):
    by_fact, all_rows = {}, {}
    for name in (OLD, NEW):
        replies = [dict(id=q["id"], reply=_adapt(answers[q["id"]][name], name)) for q in qs]
        grade = prior.grade(qs, ys, replies)
        all_rows[name] = grade.pop("rows")
        by_fact[name] = grade
    changes = Counter()
    transitions = Counter()
    details = {}
    for a, b in zip(all_rows[OLD], all_rows[NEW], strict=True):
        _check(a["id"] == b["id"], "different selections")
        change = _change(a, b)
        changes[change] += 1
        transitions[a["metric"] + "/" + b["metric"]] += 1
        details[a["id"]] = dict(before=a["metric"], after=b["metric"], relation=change, track=a["track"],
                               lostStrict=a["strictSuccess"] and not b["strictSuccess"],
                               lostTight=a["extremaTight"] and not b["extremaTight"],
                               lostSupport=a["soundSupport"] and not b["soundSupport"])
    return dict(scores=by_fact, changes=changes, transitions=transitions, details=details)


def evidence(folder=ROOT, *, live=False):
    jobs = inputs()
    first = _load(folder, "first", FIRST)
    backwards = _load(folder, "reverse", FIRST)
    previous = _load(folder, "previous", PREVIOUS)
    _check(len(first) == len(jobs) and first == backwards and
           _json({k: both[OLD] for k, both in first.items()}) == _json(previous), "direct baseline changed")
    q, y, original, summary = history(folder)
    _check(all(previous[row["id"]]["answer"] == row["reply"] for row in original), "older baseline changed")
    if live:
        _replay(jobs, first)
    exercise = _evaluate(*_primary(), first)
    transfer = _evaluate(q, y, first)
    _check(transfer["scores"][OLD]["summary"] == summary, "earlier scores changed")
    return dict(questions=len(jobs), primary=exercise, transfer=transfer,
                outcomes={n: Counter(x[n].get("reason", "exception") for x in first.values()) for n in (OLD, NEW)})


def timings(folder=ROOT):
    jobs, first = inputs(), _load(folder, "first", FIRST)
    return {h: cost.summarize(folder / (h + ".json"), jobs, first, ENGINE) for h in HOSTS}


def build(out):
    start = engine_digest()
    observations = evidence(live=True)
    _check(start == engine_digest(), "changed engine")
    out.mkdir(parents=True)
    _write(out, "observations", observations)
    _write(out, "summary", dict(schema=1, engineSha256=start,
                                evidence={"observations.json": digest(out / "observations.json")},
                                panels={key: observations[key]["changes"] for key in ("primary", "transfer")}))
    return observations
