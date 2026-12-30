"""Recheck public local-write facts on two independently labeled classroom sources.

Only the registered SARD 111 local-write family is eligible for the syntax
inventory. No teaching source is executed, compiled, imported or exported.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns
from zipfile import ZipFile

from tree_sitter import Parser
from jstring import Inspector
from jstring.languages import grammar
from evaluation.cwe import juliet, scenarios, store_trial, suite, syntax_trial
from evaluation.cwe.replay import engine_digest
from . import local_uses as events, public_java_writes as lint


VERSION = "ast-grep 0.51.4"
RULES = "9f73813e91b4675649c97dc5fc9d0e79c497b45b3885b88d2c2c2ded578f8863"
FACTS = (*lint.FACTS, "local_uses")
QUEUES = ("raw", "retain", "multi", "never")
FILE = lint.FILE
encode, digest = lint.encode, lint.digest


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _selected(archive):
    cases = [c for c in suite._index(archive)[0] if c.cwe == 563]
    members = [m for c in cases for m in c.files]
    _check((len(cases), len(members), sum(len(m.lines) for m in members)) == (218, 250, 426)
           and all(m.path.rsplit("/", 1)[-1].startswith("CWE563_") and m.path.endswith(".java")
                   for m in members), "unexpected local-write population")
    return cases


def _scan(executable, raw):
    """Old syntax and package checks, streamed via stdin without extraction."""
    rules = store_trial.RULES + b"---\n" + syntax_trial._MARKER.encode()
    command = [executable, "scan", "--stdin", "--inline-rules", rules.decode(),
               "--threads", "1", "--json=stream"]
    result = subprocess.run(command, input=raw, capture_output=True, timeout=30)
    _check(not result.returncode, "ast-grep scan failed")
    roots, spans = syntax_trial._read(result.stdout, {"STDIN": raw}, store_trial.TAGS)
    return roots["STDIN"], spans["STDIN"]


def _scope(parser, method):
    """A complete primitive method body, with no dependency on its original class."""
    if method is None or method.parent.type != "class_body" or method.has_error:
        return "outside-method"
    body = method.child_by_field_name("body")
    ret = method.child_by_field_name("type")
    params = method.child_by_field_name("parameters")
    if not body or not ret or ret.type not in {"void_type", "integral_type", "boolean_type"}:
        return "signature"
    if method.descendant_count > 1024 or len(method.text) > 2048:
        return "budget"
    nodes = [n for root in (body, params) for n in lint._walk(root) if not n.is_extra]
    if any(n.type in {"method_invocation", "object_creation_expression"} for n in nodes):
        return "call-or-construction"
    if any(n.type not in lint._JAVA for n in nodes):
        return "outside-local-grammar"
    if any(c.type in {"/", "%", "/=", "%="} for n in nodes for c in n.children):
        return "possible-abrupt-evaluation"
    # Preserve every parameter and body byte. Neither a prefix nor a suffix
    # of a method that fails a gate can become an independent exercise.
    prefix = b"class Grid { " + ret.text + b" draw" + params.text + b" "
    code = prefix + body.text + b" }"
    root = parser.parse(code).root_node
    if root.has_error:
        return "reparse"
    clean = [n for n in lint._walk(root) if not n.is_extra]
    declaration, = (n for n in clean if n.type == "method_declaration")
    sites = lint._sites(clean, declaration)
    if isinstance(sites, str):
        return sites
    return lint._masked(parser, code, root), len(prefix) - body.start_byte, sites


def _sard_case(parser, case, parts, requests):
    roots, hits = zip(*parts, strict=True)
    old, counts = syntax_trial._grade(case, roots, hits, store_trial.TAGS)
    groups = scenarios.scenario_groups(case, roots)
    owners = {pos: key for key, positions in groups.items() for pos in positions}
    paired = bool(old["pairedCases"])
    screened, sites = {}, []
    for file, (root, anchors) in enumerate(parts):
        for start, end, tag in anchors:
            node = root.descendant_for_byte_range(start, end)
            method = node
            while method and method.type != "method_declaration":
                method = method.parent
            loc = file, method.start_byte if method else None
            entry = owners.get(loc)
            site = dict(file=file, start=start, end=end, tag=tag, line=node.start_point.row + 1, entry=entry)
            sites.append(site)
            if not paired or entry is None:
                site["excluded"] = "unpaired" if not paired else "unassigned"
                continue
            if node.type != "identifier" or node.byte_range != (start, end):
                site["excluded"] = "syntax-mismatch"
                continue
            if loc not in screened:
                screened[loc] = _scope(parser, method)
            result = screened[loc]
            if isinstance(result, str):
                site["excluded"] = result
                continue
            code, delta, writes = result
            span = [start + delta, end + delta]
            match = [w for w in writes if w["span"] == span and w["form"] == tag]
            if len(match) != 1 or code[slice(*span)] != node.text:
                site["excluded"] = "unmatched-write"
                continue
            site["query"] = _add(requests, code.decode(), match[0])
    _check(all(sum(s["entry"] == key for s in sites) == n for key, n in counts.items()),
           "changed scenario ownership")
    return dict(case=case.number, paired=paired, entries=sorted(groups), sites=sites,
                annotated=[[i, line] for i, f in enumerate(case.files) for line in f.lines]), old


def _add(requests, source, site):
    item = dict(source=source, **site)
    key = digest(item)
    requests[key] = item
    return key


def _sard(path, executable, requests):
    _check(sha256(store_trial.RULES).hexdigest() == RULES, "changed write selectors")
    version = subprocess.check_output([executable, "--version"], timeout=10).decode().strip()
    _check(version == VERSION, "unexpected ast-grep version")
    parser = Parser(grammar("java"))
    rows, counts = [], Counter()
    with Path(path).open("rb") as stream:
        _check(file_digest(stream, "sha256").hexdigest() == juliet.SHA256, "changed ZIP")
        stream.seek(0)
        with ZipFile(stream) as archive:
            for case in _selected(archive):
                parts = [_scan(executable, archive.read(m.path)) for m in case.files]
                record, old = _sard_case(parser, case, parts, requests)
                rows.append(record)
                counts.update(old)
    return rows, counts


def _needs_lint(rows):
    # A local-write comparison needs both a uniquely located, eligible
    # positive write and an eligible write in a negative entry.
    positive = negative = False
    for row in rows:
        marks = Counter(map(tuple, row["annotated"]))
        anchors = Counter((s["file"], s["line"]) for s in row["sites"])
        for s in row["sites"]:
            if "query" not in s:
                continue
            point = s["file"], s["line"]
            if s["entry"] == "bad":
                positive |= marks[point] == anchors[point] == 1
            else:
                negative = True
    return not (positive and negative)


def _point(line, start):
    return dict(line=line, byteOffset=dict(start=start, end=start + 1))


# Independent manual event labels for the fixed, digest-sorted, masked PMD
# inputs. Each selected identifier here is one ASCII byte. A pair denotes the
# first read, a negative offset an overwrite, and None a plain method exit.
# Positions can be checked in the private normalized sources without PMD.
_EVENTS = {
    3: ((3, 48), ((3, 48, (4, 61)), (4, 61, (5, 74)), (5, 74, None))),
    5: ((3, 48), ((3, 48, (4, 63)), (4, 63, (5, 76)), (5, 76, None))),
    6: ((3, 48), ((3, 48, (4, -61)), (4, 61, (5, 78)))),
    7: ((3, 56), ((3, 56, (4, 71)), (4, 71, None))),
    8: ((2, 31), ((3, 44, (4, 66)),)),
    9: ((3, 48), ((3, 48, None),)),
}


def _kind(root, site):
    node = root.descendant_for_byte_range(*site["span"])
    _check(node.type == "identifier" and list(node.byte_range) == site["span"], "write is not one name")
    parent = node.parent
    compound = parent.type == "assignment_expression" and parent.child_by_field_name("operator").type != "="
    return "update" if parent.type == "update_expression" or compound else "assignment"


def _pmd(path, requests):
    inputs, labels = lint.freeze(Path(path))
    _check(digest(inputs) == lint.INPUTS and digest(labels) == lint.LABELS, "different PMD inventory")
    by_key, truth = {}, {}
    parser = Parser(grammar("java"))
    for i, item in enumerate(inputs, 1):
        root = parser.parse(item["source"].encode()).root_node
        declaration, table = _EVENTS.get(i, (None, ()))
        ids = by_key[item["key"]] = []
        for site, (line, start, end) in zip(item["sites"], table, strict=True):
            _check(site["line"] == line and site["span"] == [start, start + 1], "changed write position")
            key = _add(requests, item["source"], site)
            ids.append(key)
            reads, stops = [], []
            if end is None:
                stops.append(dict(kind="exit"))
            elif end[1] < 0:
                stops.append(dict(kind="overwrite", **_point(end[0], -end[1])))
            else:
                reads.append(_point(*end))
            truth[key] = dict(status="must" if reads else "never", declaration=_point(*declaration),
                              definition=_point(line, start), firstUses=reads, stops=stops,
                              definitionKind=_kind(root, site))
    rows = []
    for label in labels:
        if "key" in label:
            ids = by_key[label["key"]]
            sites = [dict(site, query=q) for site, q in zip(label["sites"], ids, strict=True)]
            rows.append(dict(label, sites=sites))
    return rows, truth, lint.summary(inputs, labels)


def register(archive, executable, fixtures):
    requests = {}
    rows, old = _sard(archive, executable, requests)
    sites = [s for row in rows for s in row["sites"]]
    tally = dict(syntax=old, annotations=sum(len(row["annotated"]) for row in rows),
                 screened=Counter(s.get("excluded", "eligible") for s in sites), unique=len(requests))
    fallback = _needs_lint(rows)
    pmd, truth, summary = _pmd(fixtures, requests) if fallback else ([], {}, None)
    lock = dict(protocol="uses-trial-v1", script=sha256(Path(__file__).read_bytes()).hexdigest(),
                archive=juliet.SHA256, version=VERSION, selectors=RULES,
                sard=digest(rows), scope=tally, lintRequired=fallback, lint=summary,
                events=digest(truth), queries=digest(requests), unique=len(requests))
    return lock, requests, rows, pmd, truth


def _ask(view, query, fact):
    try:
        row = view.at(FILE, *query["span"], facts=fact)
        return dict(byteOffset=row["byteOffset"], facts=row["facts"])
    except Exception as exc:
        return dict(error=type(exc).__name__)


def predict(requests, reverse=False):
    """No fixture identifiers, labels, options or manifest records enter here."""
    before = engine_digest()
    results, timings = {}, {}
    methods = (*FACTS, "ir,reaching")
    for name in (reversed(methods) if reverse else methods):
        elapsed = Counter()
        results[name] = {}
        for key in sorted(requests, reverse=reverse):
            q = requests[key]
            t0 = perf_counter_ns()
            view = Inspector({FILE: q["source"]})
            t1 = perf_counter_ns()
            first = _ask(view, q, name)
            t2 = perf_counter_ns()
            repeat = _ask(view, q, name)
            t3 = perf_counter_ns()
            elapsed.update(buildNs=t1 - t0, firstNs=t2 - t1, repeatNs=t3 - t2,
                           firstBytes=len(encode(first)))
            results[name][key] = dict(first=first, repeat=repeat)
        timings[name] = dict(elapsed)
    _check(engine_digest() == before, "engine changed during replay")
    return dict(engine=before, queries=digest(requests), results=results), timings


def _grade(name, query, observed, prior, truth=None):
    """Check exact selected definition first. Independent events are a separate axis."""
    first = observed["first"]
    if encode(first) != encode(observed["repeat"]):
        return dict(status="unstable")
    if "error" in first:
        return dict(status="exception")
    offset = dict(zip(("start", "end"), query["span"], strict=True))
    if encode(first.get("byteOffset")) != encode(offset):
        return dict(status="wrong-anchor")
    part = first["facts"][name]
    status = part.get("status")
    if part.get("complete") is False:
        if status != "unknown" or not part.get("reasons"):
            return dict(status="invalid")
        if name == "local_uses" and (part.get("declaration") is not None or part.get("definition") is not None
                                     or part.get("firstUses") != [] or part.get("stops") != []):
            return dict(status="invalid")
        return dict(status="unknown")
    if part.get("complete") is not True or status not in {"must", "may", "never"} or part.get("reasons"):
        return dict(status="invalid")
    if name == "obligations":
        definition, = part["definitions"]
        if definition.get("status") != status:
            return dict(status="invalid")
    else:
        definition = part["definition"]
        if definition.get("file") != FILE:
            return dict(status="wrong-anchor")
    expected = dict(line=query["line"], byteOffset=offset)
    if encode(events._site(definition)) != encode(expected):
        return dict(status="wrong-anchor")
    if encode(prior["first"]) != encode(prior["repeat"]) or prior["first"].get("byteOffset") != offset:
        return dict(status="unstable")
    support = prior["first"]["facts"]
    normalized = events._legacy(dict(support, **{name: part}), name)
    reads, stops = events._events(normalized)
    if bool(reads) != (status != "never") or bool(stops) != (status != "must"):
        return dict(status="invalid")
    out = dict(status=status)
    if truth is not None:
        out.update(direction=status == truth["status"],
                   events=status == truth["status"] and (reads, stops) == events._events(truth))
    if name == "local_uses":
        # This joins public graph IDs. It cannot independently establish readings.
        reach = dict(support["reaching"], slots=support["ir"]["slots"])
        evidence = dict(definition=expected, definitionKind=definition["kind"],
                        declaration=events._site(part["declaration"]), firstUses=reads, stops=stops)
        if (part.get("kind") != "local-write-uses" or not part.get("assumptions")
                or not events._proof(part, {"file": FILE}, evidence, reach)):
            return dict(status="invalid")
        if truth is not None:
            out["proof"] = out["events"] and events._proof(part, {"file": FILE}, truth, reach)
    return out


def _matrix(rows):
    counts = Counter(tp=0, fp=0, tn=0, fn=0, sites=0)
    for positive, count in rows:
        cell = ("tp" if count else "fn") if positive else ("fp" if count else "tn")
        counts[cell] += 1
        counts["sites"] += count
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    counts["reviews"] = tp + fp
    return dict(counts, precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None)


def _keep(queue, status, total):
    if queue == "raw":
        return True
    if queue == "never":
        return status == "never"
    if queue == "multi" and total > 1:
        return True
    _check(queue in ("multi", "retain"), "unexpected queue")
    return status != "must"


def _outcome(site, grades):
    return grades[site["query"]]["status"] if "query" in site else "out-of-scope"


def _queues(rows, grades, *, lint_panel=False):
    review = {}
    for queue in QUEUES:
        pairs, lost, absent = [], [], []
        for row in rows:
            if lint_panel:
                groups = [(bool(row["expected"]), row["sites"])]
            elif row["paired"]:
                groups = [(key == "bad", [s for s in row["sites"] if s["entry"] == key])
                          for key in row["entries"]]
            else:
                continue
            for positive, sites in groups:
                retained = sum(_keep(queue, _outcome(s, grades), len(sites)) for s in sites)
                pairs.append((positive, retained))
                if positive and not retained:
                    (lost if sites else absent).append(row["case"])
        review[queue] = dict(matrix=_matrix(pairs), lost=lost, unanchored=absent)
    return review


def _lines(rows, grades):
    outcomes, gaps = Counter(), []
    extra = Counter()
    for row in rows:
        marked = Counter(map(tuple, row["annotated"]))
        for (file, line), repeats in marked.items():
            matches = [s for s in row["sites"] if s["file"] == file and s["line"] == line]
            if not matches:
                status = "no-anchor"
            elif len(matches) != 1 or repeats != 1:
                status = "ambiguous"
            elif matches[0]["entry"] != "bad" or not row["paired"]:
                status = "outside-positive"
            else:
                status = _outcome(matches[0], grades)
            outcomes[status] += repeats
            if status != "never":
                gaps.append([row["case"], file, line, repeats, status])
        for site in row["sites"]:
            if site["entry"] != "bad" or (site["file"], site["line"]) not in marked:
                extra[_outcome(site, grades)] += 1
    return dict(annotations=outcomes, missedOrUnresolved=gaps, extraSites=extra)


def score(panel, answers):
    lock, requests, rows, pmd, truth = panel
    _check(answers["queries"] == lock["queries"] == digest(requests), "changed requests")
    raw = answers["results"]
    _check(set(raw) == {*FACTS, "ir,reaching"} and all(v.keys() == requests.keys() for v in raw.values()),
           "changed prediction coverage")
    arm, graded = {}, {}
    for name in FACTS:
        grades = {}
        for key in sorted(requests):
            try:
                grades[key] = _grade(name, requests[key], raw[name][key], raw["ir,reaching"][key],
                                     truth.get(key))
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                grades[key] = dict(status="invalid")
        graded[name] = grades
        marks = [_outcome(s, grades) for row in rows for s in row["sites"]]
        result = dict(sard=dict(status=Counter(marks), queues=_queues(rows, grades), lines=_lines(rows, grades)))
        if pmd:
            observations = [lint._observe(label, [_outcome(s, grades) for s in label["sites"]])
                            for label in pmd]
            result["lint"] = dict(expectations=lint._totals(observations), observations=observations,
                                  queues=_queues(pmd, grades, lint_panel=True),
                                  status=Counter(grades[key]["status"] for key in truth),
                                  matchingDirections=sum(bool(grades[key].get("direction")) for key in truth),
                                  matchingEvents=sum(bool(grades[key].get("events")) for key in truth),
                                  wrongDirections=[key for key in truth if grades[key].get("direction") is False],
                                  mismatchedEvents=[key for key in truth if grades[key].get("direction")
                                                    and not grades[key]["events"]])
        arm[name] = result
    previous = {key for key in truth if any(graded[n][key].get("events") for n in lint.FACTS)}
    current = {key for key in truth if graded["local_uses"][key].get("proof")}
    return dict(engine=answers["engine"], registration=digest(lock), answers=digest(answers), byFact=arm,
                grades=graded, manualEvents=dict(total=len(truth), oldUnion=len(previous), fullProof=len(current),
                                                gained=sorted(current - previous), lost=sorted(previous - current),
                                                unresolved=sorted(truth.keys() - current)))


def _write(path, data):
    with path.open("xb") as stream:
        stream.write(encode(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "run"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("--ast-grep", default="ast-grep")
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    panel = register(args.archive, args.ast_grep, args.fixtures)
    if args.mode == "freeze":
        _write(args.lock, panel[0])
        return
    _check(args.lock.read_bytes() == encode(panel[0]), "changed inputs or labels")
    if not args.output:
        parser.error("--output is required for run")
    args.output.mkdir()
    answers, timings = predict(panel[1], reverse=args.reverse)
    _write(args.output / "answers.json", answers)
    _write(args.output / "timings.json", timings)
    _write(args.output / "score.json", score(panel, answers))


if __name__ == "__main__":
    main()
