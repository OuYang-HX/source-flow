"""Replay exact Boolean outcomes separately from SARD Java 617 method labels."""
from __future__ import annotations

from collections import Counter, defaultdict
import re

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import batches, condition_cases, contextual_evidence, lesson_probe as probe, transfer_study as prior
from .lesson_probe import AFTER, BEFORE
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ROOT = prior.ROOT.parent / "assertions"
ENGINE = "55ffcc53cbc5cc112b12929a21665465f2ceb022ca90d7a170e3d99e1af348d8"
BOARD = probe.HERE / "results/condition_cases/registration.json"
BOARD_SHA = "ec768b5bc71319dac667028fe723cf94cf6164d4fad3969d2a919c8361f02efc"
RULES = {"java": "bba687979e92638ac52d9a76cd49c5e276761684900d5884a7c428de977a35ba",
         "python": "ae4b053a5abd4f64e5db83d6fa6fe1e7d1dfbdf74deed8d92b889efd02dc86a6"}
FIRST = {
    "demo-java.json": "4a952da1d5cd40da91464804356532d664ebcab107446060b1c9d5e1b85f4372",
    "demo-python.json": "7f8f6f1179e2aa4483717273c852f6068907bb66b4c8b83f986346cb9ee10db3",
    "independent-java.json": "f44fdadd4cb0bd0be2a86de0d405ede9efb117b622828bba98dbe5dd32aed690",
    "independent-python.json": "1d107ee02b0d1e0696e540813edc14162bff10efc5e467c4e4c9bdf95a2d29b5",
    "prior.json": "e5c6b6585a304fbb49468770dc0c7a0b5d31614581ddefd138741cd9da4593cc",
    "public-assertion_paths.json": "809456707f299379a83f9f782d8b5d385ece11c67dba52ddc207bfb5890c74ee",
    "public-local_assertions.json": "ba6d6c35669ec32978a239b052ebc0c072852da41e06f150ad3f7fa7362ba918",
    "public.json": "59b10dbdc65d6b3fff62b27fd258f18829f0325aef8ef417281af016cbc35db6"
}
OUTCOMES = {"pass": "passed", "fail": "stopped", "prior": "earlierStop", "return": "returned",
            "skip": "skipped", "bypass": "bypassed"}


def rule_docs(language):
    path = probe.HERE / "assertions" / (language + ".yml")
    _check(digest(path) == RULES[language], "changed teaching rule")
    documents = []
    for source in path.read_text(encoding="utf-8").strip().split("\n---\n"):
        tag, = re.findall(r"(?m)^id: (\S+)$", source)
        documents.append(dict(id=tag, yaml=source + "\n"))
    return path.relative_to(probe.HERE.parents[1]).as_posix(), documents


def _public(folder):
    _check(digest(folder / "public.json") == FIRST["public.json"], "changed method observations")
    packet = read(folder / "public.json")
    scores = {}
    for name in (BEFORE, AFTER):
        filename = "public-" + name + ".json"
        scores[name] = probe.score(packet, name)
        _check(digest(folder / filename) == FIRST[filename] and
               (folder / filename).read_bytes() == _json(scores[name]), "changed method grade")
    return packet, scores


def public_entry(folder=ROOT):
    packet, scores = _public(folder)
    grade = scores[AFTER]
    direct = grade["direct"]
    totals = direct["overall"]
    _check(direct["unmatched"] == 0 and totals["positives"] and totals["negatives"]
           and len(packet["anchors"]) == 34, "incomplete public score")
    rule_docs("java")
    return dict(cwe=617, language="java", suite="SARD 111", fact=AFTER, model="assertions enabled",
                registrationSha256=probe.REGISTERED, ruleSha256=RULES["java"], results=totals,
                unknownSites=grade["sites"]["unknown"], methodsWithUnknown=grade["methodsWithUnknown"],
                report="evaluation/quality/results/assertions/public-local_assertions.json",
                reportSha256=FIRST["public-local_assertions.json"])


def validate(reply, name, point, file):
    """A complete result must have one internally consistent partition in each mode."""
    state = probe.classify(reply, name, point)
    if state == "unknown":
        if name == AFTER:
            f = reply["answer"]["facts"][name]
            _check(not f["complete"] and f["reasons"] == reply["diagnostics"]
                   and f["status"] == reply["reason"] and f["inputs"] is None
                   and all(not f[m]["rows"] and f[m]["verdict"] == "unknown" for m in ("enabled", "disabled")),
                   "partial answer passed as unknown")
        return state
    answer = reply["answer"]
    f = answer["facts"][name]
    _check(not reply["diagnostics"] and answer["file"] == file and f["kind"] == name.replace("_", "-")
           and type(f["inputs"]) is int and f["inputs"] == 1 << len(f["parameters"]), "wrong scope or arity")
    for mode in ("enabled", "disabled"):
        m = f[mode]
        row = m["rows"]
        n = m["counts"]
        _check(all(type(x) is int for v in row.values() for x in v)
               and all(r == sorted(r) for r in row.values()) and all(type(a) is int for a in n.values()),
               "invalid row indices or counts")
        checked = n["passed"] + n["stopped"]
        reached = checked + n["skipped"]
        verdict = ("unreachable" if not reached else "skipped" if mode == "disabled" else
                   "mixed" if n["passed"] and n["stopped"] else "always-stop" if n["stopped"] else "always-pass")
        _check((checked, reached, verdict) == (m["checked"], m["reached"], m["verdict"]), "inconsistent verdict")
    return state


def grade(case, reply, name, file):
    point = [case["start"], case["end"]]
    state = validate(reply, name, point, file)
    if state == "unknown":
        return state, 0
    fact = reply["answer"]["facts"][name]
    expected = case["outcomes"]
    _check([r["bits"] for r in expected] == list(range(1 << case["arity"])), "missing expected assignment")
    correct = sum(r["bits"] in fact[m]["rows"][OUTCOMES[r[m]]] for m in ("enabled", "disabled")
                  for r in expected)
    if fact["inputs"] != len(expected) or correct != 2 * len(expected):
        return "wrong", correct
    return "exact", correct


def _replay(binary, lang, texts, packet):
    anchors = probe.locate(binary, lang, texts)
    _check(anchors == packet["anchors"], "changed ast-grep output")
    for name in (AFTER, BEFORE):
        for group in (texts, dict(reversed(list(texts.items())))):
            _check(probe.decide(group, anchors, name) == packet[name], "changed batch reply")
        for key, text in texts.items():
            file = anchors[key]["file"]
            view = Inspector({file: text})
            requests = [Request(file, *pos, name) for pos in anchors[key]["assertions"]]
            reverse = view.decide_many(requests[::-1])
            _check([r.to_dict() for r in reversed(reverse)] == packet[name][key] ==
                   [view.decide(q).to_dict() for q in requests], "different single or reversed reply")


def _board(rows, packet, ledger):
    keys = {c["id"] for c in rows}
    _check(keys == packet["anchors"].keys() == packet[BEFORE].keys() == packet[AFTER].keys(), "missing item")
    syntax, stats, outcomes = Counter(), defaultdict(Counter), {}
    for c in rows:
        key = c["id"]
        loc = packet["anchors"][key]
        _check(loc["sha256"] == _sha(c["source"].encode()) and len(loc["declarations"]) == 1,
               "changed source or declaration")
        point = [c["start"], c["end"]]
        sites = loc["assertions"]
        hit = point in sites
        syntax.update(positions=len(sites), selected=int(hit), missed=int(not hit), other=len(sites)-int(hit))
        outcomes[key] = dict(group=c["group"], selected=hit)
        for name in (BEFORE, AFTER):
            answers = packet[name][key]
            _check(len(answers) == len(sites), "partial scan")
            status, correct = ("missing", 0) if not hit else grade(c, answers[sites.index(point)], name, loc["file"])
            stats[name][status] += 1
            stats[name].update(inputs=len(c["outcomes"]), correctModes=correct, modes=2*len(c["outcomes"]))
            outcomes[key][name] = status
            if name == AFTER and ledger is not None:
                expected = any(v["enabled"] == "fail" for v in c["outcomes"])
                _check(expected == (c["group"] == "fails"), "inconsistent failure label")
                observed = None
                if hit and status == "exact":
                    observed = probe.classify(answers[sites.index(point)], name, point) == "retain"
                contextual_evidence._record(ledger, 617, c["file"], expected, observed, conditional=True)
    return dict(syntax=syntax, stats=stats, outcomes=outcomes)


def evidence(folder=ROOT, *, live=False, binary=None, archive=None):
    _check(digest(BOARD) == BOARD_SHA and read(BOARD) == condition_cases.frozen(), "changed board")
    _check(digest(probe.HERE / "lesson_probe.py") ==
           "9046e5513067315ad128f4d801443e5002f69ce93c0464f8888fa42ffbba4b28", "protocol changed")
    for name, sha in FIRST.items():
        _check(digest(folder / name) == sha, "changed first answer " + name)
    public, scores = _public(folder)
    prior_answers = dict(public[BEFORE])
    if live:
        _check(probe.lesson_groups.register(archive) == read(probe.REGISTER), "changed official labels")
        _replay(binary, "java", probe.sources(archive), public)
    diagnostics = Counter()
    for key, loc in public["anchors"].items():
        for point, reply in zip(loc["assertions"], public[AFTER][key], strict=True):
            if validate(reply, AFTER, point, loc["file"]) == "unknown":
                diagnostics.update(reply["diagnostics"])
    boards, ledger = {}, defaultdict(Counter)
    for group, make in (("independent", condition_cases.frozen), ("demo", condition_cases.fixtures)):
        boards[group] = {}
        for lang in RULES:
            rule_docs(lang)
            rows = [c for c in make() if c["language"] == lang]
            packet = read(folder / (group + "-" + lang + ".json"))
            if live:
                _replay(binary, lang, {c["id"]: c["source"].encode() for c in rows}, packet)
            _check(not prior_answers.keys() & packet[BEFORE].keys(), "repeated example")
            prior_answers.update(packet[BEFORE])
            boards[group][lang] = _board(rows, packet, ledger if group == "independent" else None)
    _check(_json(prior_answers) == (folder / "prior.json").read_bytes(), "different old interface")
    cells = []
    for (code, lang), counts in sorted(ledger.items()):
        _check(counts["correctPositive"] and counts["correctNegative"] and not counts["wrong"]
               and not counts["unknown"], "insufficient two-sided conditional evidence")
        if lang != "java":  # Java has a separate public score. Count this cell only once.
            cells.append(dict(cwe=code, language=lang, contract="assertion-enabled-boolean-domain",
                              **{k: counts[k] for k in prior.previous.FIELDS}))
    _check(len(ledger) == len(RULES), "missing language")
    metrics = dict(boards=boards, public=public_entry(folder), diagnostics=diagnostics,
                   oldScores=scores[BEFORE]["direct"]["overall"], previousIdenticalFiles=len(prior_answers),
                   conditionalCounts={lang: count for (_, lang), count in ledger.items()})
    return cells, metrics


def build(previous, out, *, binary, archive):
    engine = engine_digest()
    cells, metrics = evidence(live=True, binary=binary, archive=archive)
    _check(engine_digest() == engine, "engine changed")
    out.mkdir(parents=True)
    _write(out, "observations", metrics)
    _write(out, "summary", dict(schema=1, engineSha256=engine, panels=metrics,
                                evidence={"observations.json": digest(out / "observations.json")}))
    return batches.assemble(previous, out, prior.ROOT, cells, metrics, public_scores=[metrics["public"]])
