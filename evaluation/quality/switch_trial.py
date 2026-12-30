"""Standalone Java switch transfer regression for two frozen SARD 111 groups.

Only the manifest, its index and the selected members are read from the pinned
ZIP. No source on disk, target execution, or changes to the six-family score.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

from jstring import Inspector
from jstring.structure import enclosing
from evaluation.cwe import juliet, scenarios, scoring, suite
from evaluation.cwe.replay import engine_digest


FRAME = {478: 17, 484: 17}
VERSION = "ast-grep 0.51.4"
RULE = """id: switch
language: Java
rule:
  kind: switch_expression
severity: info
"""
KEYS = {478: "missingDefault", 484: "fallthrough"}
POLICIES = ("direct", "multi", "union", "evidence")


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _digest(value):
    return sha256(encode(value)).hexdigest()


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _frame(cases):
    selected = [case for case in cases if case.cwe in FRAME]
    _require(Counter(c.cwe for c in selected) == FRAME, "changed switch trial denominator")
    for case in selected:
        for member in case.files:
            name = member.path.rsplit("/", 1)[-1]
            _require(name.startswith(f"CWE{case.cwe}_") and name.endswith(".java"),
                     "foreign member in selected case")
    return selected


def _captures(matches, source):
    spans = set()
    for row in matches:
        at = row["range"]["byteOffset"]
        a, b = at["start"], at["end"]
        _require(row["language"] == "Java" and row["ruleId"] == "switch"
                 and type(a) is type(b) is int and 0 <= a < b <= len(source)
                 and source[a:b] == row["text"].encode(), "invalid ast-grep location")
        _require((a, b) not in spans, "duplicate switch capture")
        spans.add((a, b))
    return sorted(spans)


def _scan(executable, source):
    result = subprocess.run([executable, "scan", "--stdin", "--inline-rules", RULE,
                             "--threads", "1", "--json=compact"],
                            input=source, capture_output=True, timeout=30)
    _require(not result.returncode, "ast-grep scan failed")
    return _captures(json.loads(result.stdout), source)


def _nodes(root):
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "switch_expression":
            yield node
        stack.extend(reversed(node.named_children))


def _groups(node):
    """Only ordinary colon groups. A semicolon is a statement, comments are extras."""
    body = node.child_by_field_name("body")
    if node.has_error or body is None:
        return None
    result = []
    for group in body.named_children:
        if group.is_extra:
            continue
        children = [c for c in group.children if not c.is_extra]
        if (group.type != "switch_block_statement_group" or len(children) < 2
                or children[0].type != "switch_label" or children[1].type != ":"):
            return None
        result.append((group, children[0], len(children) == 2))
    return result


def _range(row):
    offsets = row.get("byteOffset", {})
    return offsets.get("start"), offsets.get("end")


def _answer(missing=None, falls=None):
    return {"missingDefault": missing, "fallthrough": falls}


def _old(graph, groups):
    """Two fixed readings of the complete public statement graph.

    'edge' reads explicit fallthrough edges only. 'graph' also accounts for
    ordinary branch outcomes whose edge kind records the branch, e.g. false.
    """
    absent = _answer(), _answer()
    test = graph.get("selectedBlock")
    if (graph.get("complete") is not True or type(test) is not int
            or graph.get("selectedBlocks") != [test] or groups is None):
        return absent
    blocks = {row["id"]: row for row in graph["blocks"]}
    if blocks.get(test, {}).get("kind") != "switch":
        return absent
    links = defaultdict(list)
    for e in graph["edges"]:
        links[e["from"]].append((e["to"], e["kind"]))
    dispatch = links[test]
    miss = [kind for _, kind in dispatch if kind in {"default", "no-match"}]
    if len(miss) != 1:
        return absent
    missing = miss[0] == "no-match"
    ids = {_range(blocks[i]): i for i, kind in dispatch if kind in {"case", "default"}}
    if len(ids) != len(groups) or any(label.byte_range not in ids for _, label, _ in groups):
        return _answer(missing), _answer(missing)
    named = structural = False
    for (arm, label, empty), (_, successor, _) in zip(groups, groups[1:]):
        if empty:
            continue
        target = ids[successor.byte_range]
        pending, seen = [ids[label.byte_range]], set()
        while pending:
            here = pending.pop()
            if here in seen:
                continue
            seen.add(here)
            for there, kind in links[here]:
                if there == target:
                    structural = True
                    named |= kind == "fallthrough"
                else:
                    a, b = _range(blocks[there])
                    if arm.start_byte <= a < b <= arm.end_byte:
                        pending.append(there)
    return _answer(missing, named), _answer(missing, structural)


def _routes(report, node, groups):
    if (report.get("kind") != "switch-routes" or _range(report) != node.byte_range
            or report.get("line") != node.start_point.row + 1):
        return _answer()
    default = report.get("hasDefault")
    missing = (not default if report.get("defaultComplete") is True
               and type(default) is bool else None)
    rows = report.get("groups")
    if (report.get("complete") is not True or not isinstance(rows, list)
            or groups is None or len(groups) != len(rows)):
        return _answer(missing)
    through = False
    for i, (row, (_, label, empty)) in enumerate(zip(rows, groups, strict=True)):
        if not isinstance(row, dict) or row.get("empty") is not empty:
            return _answer(missing)
        labels = row.get("labels")
        if (not isinstance(labels, list) or len(labels) != 1 or not isinstance(labels[0], dict)
                or _range(labels[0]) != label.byte_range
                or labels[0].get("line") != label.start_point.row + 1):
            return _answer(missing)
        falls = row.get("fallsThrough")
        if empty and i < len(rows) - 1:
            if falls is not None:
                return _answer(missing)
            continue
        if type(falls) is not bool or (i == len(rows) - 1 and falls):
            return _answer(missing)
        through |= not empty and falls
    return _answer(missing, through)


def _observe(view, file, span, node, groups, candidate):
    answers = {"edge": _answer(), "graph": _answer()}
    if candidate:
        answers["routes"] = _answer()
    facts = {}
    if node is not None:
        for name in (("dominance", "switch_routes") if candidate else ("dominance",)):
            result = view.at(file, *span, facts=name)
            _require(_range(result) == span, "mismatched Inspector location")
            part = result["facts"][name]
            if name == "dominance":
                answers["edge"], answers["graph"] = _old(part, groups)
            else:
                answers["routes"] = _routes(part, node, groups)
            facts[name] = dict(complete=part.get("complete") is True, sha256=_digest(part),
                               reasons=part.get("reasons", []))
    return answers, facts


def _inspect(sources, spans, *, candidate, reverse):
    view = Inspector(sources)
    roots, files, sites = [], [], []
    for index, (file, raw) in enumerate(sources.items()):
        root = view.evaluator.root_of(file)
        _require(root is not None, "missing source tree")
        roots.append(root)
        nodes = {n.byte_range: n for n in _nodes(root)}
        anchors = spans[file]
        files.append(dict(sourceSha256=sha256(raw).hexdigest(), lines=len(raw.splitlines()),
                          parseError=root.has_error, treeOnly=sorted(nodes.keys() - set(anchors))))
        for a, b in (reversed(anchors) if reverse else anchors):
            node = nodes.get((a, b))
            holder = node or root.descendant_for_byte_range(a, b)
            owner = enclosing(holder) if holder is not None else None
            groups = _groups(node) if node is not None else None
            answers, facts = _observe(view, file, (a, b), node, groups, candidate)
            sites.append(dict(file=index, start=a, end=b, line=raw.count(b"\n", 0, a) + 1,
                              last=raw.count(b"\n", 0, b - 1) + 1, exact=node is not None,
                              method=owner.start_byte if owner is not None else None,
                              empty=None if groups is None else [e for _, _, e in groups],
                              answers=answers, facts=facts))
    sites.sort(key=lambda s: (s["file"], s["start"], s["end"]))
    return tuple(roots), files, sites


def _record(case, roots, files, sites):
    # Resolve names and annotations only after both projections are committed.
    groups = scenarios.scenario_groups(case, roots)
    owners = {loc: key for key, locs in groups.items() for loc in locs}
    _require(len(owners) == sum(map(len, groups.values())), "ambiguous scenario ownership")
    counts = Counter((s["file"], s["method"]) for s in sites)
    for site in sites:
        key = site["file"], site["method"]
        site.update(entry=owners.get(key), multi=counts[key] > 1)
    lines = [(i, line) for i, f in enumerate(case.files) for line in f.lines]
    return dict(number=case.number, cwe=case.cwe, variant=scenarios.variant(case),
                family=scenarios.family(case), annotations=lines, entries=groups,
                files=files, sites=sites)


def _keep(site, cwe, arm, policy):
    pair = site["answers"][arm]
    selected = pair[KEYS[cwe]]
    if policy == "evidence":
        return selected is True
    if policy == "union":
        return any(v is not False for v in pair.values())
    if policy == "multi":
        return selected is not False or site["multi"]
    _require(policy == "direct", "unregistered policy")
    return selected is not False


def _lines(sites, marked, span):
    """A unique annotation gets one credit, even when covered by nested switches."""
    hits = Counter()
    extra = 0
    for s in sites:
        points = {(f, n) for f, n in marked if s["entry"] == "bad" and s["file"] == f
                  and s["line"] <= n <= (s["last"] if span else s["line"])}
        hits.update(points)
        extra += not points
    return hits, extra


def _score(records, arm, policy):
    samples, missed, locations = [], [], []
    total, by_cwe = Counter(), defaultdict(Counter)
    for row in records:
        number, cwe = row["number"], row["cwe"]
        assigned = [s for s in row["sites"] if s["entry"] is not None]
        kept = [s for s in assigned if _keep(s, cwe, arm, policy)]
        raw_counts = Counter(s["entry"] for s in assigned)
        kept_counts = Counter(s["entry"] for s in kept)
        for name in sorted(row["entries"]):
            key = f"{number}/{name}"
            samples.append(scoring.Sample(key, cwe, row["family"] or "unclassified",
                                          row["variant"], name == "bad", raw_counts[name], kept_counts[name]))
            if name == "bad" and not kept_counts[name]:
                missed.append(dict(key=key, reason="removed" if raw_counts[name] else "no-anchor"))
        counts = Counter(unassignedKept=sum(s["entry"] is None and _keep(s, cwe, arm, policy)
                                            for s in row["sites"]),
                         retainedExtraInEntry=sum(n - 1 for n in kept_counts.values()),
                         rawExtraInEntry=sum(n - 1 for n in raw_counts.values()))
        marked = set(map(tuple, row["annotations"]))
        for mode in ("start", "extent"):
            raw, raw_extra = _lines(assigned, marked, mode == "extent")
            after, extra = _lines(kept, marked, mode == "extent")
            for k, value in dict(rawHits=len(raw), hits=len(after), rawExtraSites=raw_extra,
                                 extraSites=extra, multiHits=sum(n > 1 for n in after.values()),
                                 rawMiss=len(marked - raw.keys()), miss=len(marked - after.keys()),
                                 lost=len(raw.keys() - after.keys()),
                                 rawCasesWithHit=bool(raw), casesWithHit=bool(after),
                                 missedMarkedCases=bool(marked and not after)).items():
                counts[mode + k[0].upper() + k[1:]] += value
            for file, line in sorted(marked - after.keys()):
                locations.append(dict(case=number, file=file, line=line, mode=mode,
                                      reason="removed" if (file, line) in raw else "no-anchor"))
        total.update(counts)
        by_cwe[str(cwe)].update(counts)
    return dict(metrics=scoring.score(samples), counts=dict(total), countsByCwe=dict(by_cwe),
                missedPositives=missed, missedLines=locations)


def _inventory(records, arm):
    counts, unknowns, extras = Counter(), [], []
    for row in records:
        entries, sites, files = row["entries"], row["sites"], row["files"]
        lines = set(map(tuple, row["annotations"]))
        paired = "bad" in entries and len(entries) > 1
        outcomes = {key: [s["answers"][arm][KEYS[row["cwe"]]] for s in sites if s["entry"] == key]
                    for key in entries}
        counts.update(cases=1, files=len(files), entries=len(entries), paired=int(paired),
                      isolated=int(len(entries) == 1), unmapped=int(not entries), unmarked=int(not lines),
                      markedLines=len(lines), repeats=len(row["annotations"]) - len(lines),
                      invalidLines=sum(not 1 <= n <= files[i]["lines"] for i, n in lines),
                      parseErrors=sum(f["parseError"] for f in files),
                      treeOnly=sum(len(f["treeOnly"]) for f in files),
                      scannerOnly=sum(not s["exact"] for s in sites),
                      rawSites=len(sites), noAnchor=int(not sites),
                      noSyntax=int(not any(s["exact"] for s in sites) and not any(f["treeOnly"] for f in files)),
                      multiSite=sum(s["multi"] for s in sites),
                      unassigned=sum(s["entry"] is None for s in sites),
                      positiveNoAnchor=sum(k == "bad" and not values for k, values in outcomes.items()),
                      negativeNoAnchor=sum(k != "bad" and not values for k, values in outcomes.items()),
                      unknownEntries=sum(None in values for values in outcomes.values()),
                      positiveByUnknown=sum(k == "bad" and None in values and True not in values
                                            for k, values in outcomes.items()),
                      negativeByUnknown=sum(k != "bad" and None in values and True not in values
                                            for k, values in outcomes.items()))
        if not paired or not sites or not lines:
            extras.append(dict(case=row["number"], unpaired=not paired, unmarked=not lines,
                               noAnchor=not sites))
        for s in sites:
            values = s["answers"][arm]
            v = values[KEYS[row["cwe"]]]
            empty = s["empty"]
            counts.update(yes=int(v is True), no=int(v is False), unknown=int(v is None),
                          assignedUnknown=int(v is None and s["entry"] is not None),
                          bothYes=int(all(x is True for x in values.values())),
                          bothKept=int(all(x is not False for x in values.values())),
                          anyKept=int(any(x is not False for x in values.values())),
                          missingDefaultYes=int(values["missingDefault"] is True),
                          fallthroughYes=int(values["fallthrough"] is True),
                          noGroups=int(empty == []), unsupported=int(empty is None),
                          groups=len(empty or []), emptyGroups=sum(empty or []),
                          nonemptyBeforeNext=sum(not e for e in (empty or [])[:-1]),
                          emptyBeforeNext=sum((empty or [])[:-1]),
                          emptyLast=int(bool(empty and empty[-1])),
                          withEmpty=int(bool(empty and any(empty))))
            if v is None:
                unknowns.append([row["number"], s["file"], s["start"], s["end"]])
    return dict(counts=dict(counts), unknownSites=unknowns, exceptionalCases=extras)


def _summary(records, arms):
    result = {}
    for arm in arms:
        inventory = {"overall": _inventory(records, arm)}
        for cwe in FRAME:
            inventory[str(cwe)] = _inventory([r for r in records if r["cwe"] == cwe], arm)
        result[arm] = dict(inventory=inventory, **{p: _score(records, arm, p) for p in POLICIES})
    return result


def run(archive, executable, *, candidate=False, reverse=False):
    version = subprocess.check_output([executable, "--version"], timeout=10).decode().strip()
    _require(version == VERSION, "unexpected ast-grep version")
    engine, records = engine_digest(), []
    arms = ("edge", "graph", "routes") if candidate else ("edge", "graph")
    with Path(archive).open("rb") as stream:
        _require(file_digest(stream, "sha256").hexdigest() == juliet.SHA256, "unexpected ZIP")
        stream.seek(0)
        with ZipFile(stream) as z:
            # open_suite would also read unselected source to validate line numbers.
            cases = _frame(suite._index(z)[0])
            for case in (reversed(cases) if reverse else cases):
                sources = {f"Unit{i}.java": z.read(m.path) for i, m in enumerate(case.files)}
                spans = {file: _scan(executable, data) for file, data in sources.items()}
                observed = _inspect(sources, spans, candidate=candidate, reverse=reverse)
                records.append(_record(case, *observed))
    records.sort(key=lambda r: r["number"])
    _require(engine == engine_digest(), "engine changed during replay")
    panel = [[r["number"], r["cwe"], r["entries"], r["annotations"], r["files"],
              [{k: v for k, v in s.items() if k not in ("answers", "facts")} for s in r["sites"]]]
             for r in records]
    return dict(protocol="switch-trial-v1", engine=engine, version=version, archive=juliet.SHA256,
                rule=sha256(RULE.encode()).hexdigest(), panel=_digest(panel),
                records=records, summary=_summary(records, arms))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--ast-grep", default="ast-grep")
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.archive, args.ast_grep, candidate=args.candidate, reverse=args.reverse)
    with args.output.open("xb") as out:
        out.write(encode(report))


if __name__ == "__main__":
    main()
