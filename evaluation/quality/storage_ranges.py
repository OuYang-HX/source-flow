"""Recount the immutable SQL transport trial and a disjoint interval trial.

The first score remains a failure. Only the second trial supplies a catalog
cell. The original INSERT locator is used without modification.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory

from evaluation.cwe import grammars
from . import (contextual_evidence, sql_contract_transfer as trial, sql_range_exercises as ranges,
               storage_values_exercises as module)
from .replay import _check
from .scaling import digest, read

FIRST = ranges.ROOT.parent / "sql_contract_transfer"
RANGE_HITS = ranges.ROOT.parent / "joins" / "sql-ranges.json"
BANK = "4df87027999abaeec4413cb00f7ba3fbb069f189879735d6ee5747847a216476"
RANGES = "aeabdd8d7fbbb5adac2a702a873e32ab68d2d78111b0179a846df16f331aa559"


def interval_audit(case, answer):
    """Post hoc diagnostic on the original replies. Never substitute its grade."""
    truth = case["truth"]
    if truth is None:
        return trial.score(case, answer)
    fact = answer["facts"]["storage_values"]
    start, end = case["start"], case["end"]
    source = case["source"].encode()
    column = truth["column"].encode()
    offset = truth["columnOffset"]
    table = case["contract"]["table"].encode()
    table_start = source.lower().index(table)
    expected = {"sql-table": (table_start, table_start+len(table)),
                "sql-column": (offset, offset+len(column)), "sql-value": (start, end)}
    if (not ranges.equal(dict(start=start, end=end), answer.get("byteOffset")) or
            answer.get("file") != "dots.sql" or answer.get("language") != "sql" or
            source[offset:offset+len(column)].lower() != column or fact.get("complete") is not True or
            any(fact.get(k) != truth[k] for k in ("column", "inputClass", "storageClass", "comparison"))):
        return "value-or-selection"
    for role, (lo, hi) in expected.items():
        matches = [r for r in fact.get("evidence", []) if r.get("role") == role]
        if (len(matches) != 1 or matches[0].get("file") != "dots.sql" or
                not ranges.equal(matches[0].get("byteOffset"), dict(start=lo, end=hi)) or
                not ranges.equal(matches[0].get("line"), source[:lo].count(b"\n")+1)):
            return role
    return "aligned"


def history():
    _check(digest(Path(trial.__file__)) == "d5d4bb6f233d94c6b8f114a90ee3d5be902d7b2a900618b8968242918c2bef84",
           "different original SQL scorer")
    raw = trial.verify(FIRST)
    _check(raw["bank"] == BANK and raw["passed"] is False and raw["stable"]
           and all(raw[k]["counts"] == {"sql-column": 48, "guarded": 5}
                   for k in ("first", "repeat", "reverse")), "unexpected initial SQL score")
    cases = read(FIRST/"bank.json")
    answers = read(FIRST/"first.json")
    followup = Counter(interval_audit(cases[i], answer) for i, answer in answers)
    _check(followup == {"aligned": 48, "guarded": 5}, "original interval discrepancy")
    return dict(first=raw["first"]["counts"], originalPass=raw["passed"], diagnostic=followup)


def locate(binary, cases):
    rule = module.ROOT/"locator.yml"
    sources = {row["oracle"]["file"]: row["source"] for row in cases}
    hits = {}
    with TemporaryDirectory(dir=".") as folder:
        args = grammars.arguments("sql", Path(folder))
        for file, source in sources.items():
            cmd = [binary, "scan", *args, "--rule", str(rule), "--stdin", "--json=compact"]
            data = json.loads(check_output(cmd, input=source.encode(), timeout=10))
            hits[file] = []
            for row in data:
                span = row["range"]["byteOffset"]
                _check(source.encode()[span["start"]:span["end"]].decode() == row["text"], "locator drift")
                hits[file].append(span)
            hits[file].sort(key=lambda a: a["start"])
    return dict(version=check_output([binary, "--version"], text=True).strip(),
                rule=digest(rule), hits=hits)


def verify_ranges(cases, replies, hits):
    _check(ranges.equal(cases, list(ranges.exercises())), "changed SQL range questions")
    _check(hits["rule"] == digest(module.ROOT/"locator.yml") and hits["version"] == "ast-grep 0.51.4",
           "changed SQL locator")
    source = {q["oracle"]["file"]: q["source"].encode() for q in cases}
    spans = hits["hits"]
    _check(source.keys() == spans.keys() and len(source) == 21, "changed input files")
    for file, records in spans.items():
        end = 0
        for span in records:
            _check(type(span["start"]) is type(span["end"]) is int and
                   end <= span["start"] < span["end"] <= len(source[file]), "invalid SQL locator span")
            end = span["end"]
    score = ranges.score(cases, replies)
    _check(score["stable"] == 48 and all(not row["errors"] for row in score["rows"]), "range check failed")
    counts, reached = defaultdict(Counter), Counter()
    for case, pair in zip(cases, replies, strict=True):
        doc = case["oracle"]
        want = doc["facts"]["storage_values"]
        found = doc["byteOffset"] in spans[doc["file"]]
        if not want["complete"]:
            reached["controlLocated" if found else "controlNotLocated"] += 1
            continue
        _check(found, "missing literal position")
        reached["decisionLocated"] += 1
        # A declared expectation is an assumption. It must not by itself
        # remove an item from the unconditional review queue.
        contextual_evidence._record(counts, 1478, doc["file"], want["comparison"] == "outside",
                                    pair[0]["facts"]["storage_values"]["comparison"] == "outside",
                                    conditional=True)
    row = counts[1478, "sql"]
    _check(row["positive"] == row["correctPositive"] == 19 and
           row["negative"] == row["correctNegative"] == 23 and
           reached == {"decisionLocated": 42, "controlLocated": 2, "controlNotLocated": 4},
           "different range denominator")
    cell = dict(cwe=1478, language="sql", contract="ordinary-sqlite-literal-outside-declared-storage-classes",
                **{key: row[key] for key in ("positive", "negative", "positiveMissed", "negativeRetained", "unknown")})
    return cell, dict(scores=score["groups"], counts=row, reached=reached, files=len(source),
                      allLocatorMatches=sum(len(r) for r in spans.values()))


def inspect(binary=None, *, live=False):
    for table in ("frozen", "measured"):
        for record in (ranges.ROOT/(table+".sha256")).read_text(encoding="utf-8").splitlines():
            checksum, name = record.split("  ")
            _check(name.startswith(("evaluation/quality/", "tests/")) and ".." not in name,
                   "invalid receipt path")
            _check(digest(Path(__file__).resolve().parents[2]/name) == checksum, "changed SQL exercise")
    _check(digest(ranges.ROOT/"cases.json") == RANGES, "altered range registration")
    cases, replies = ranges.read("cases"), ranges.read("responses")
    hits = read(RANGE_HITS)
    if binary:
        _check(ranges.equal(locate(binary, cases), hits), "different INSERT locations")
    if live:
        _check(ranges.equal(ranges.collect(cases), replies), "different SQL replies")
    _check(ranges.equal(ranges.score(cases, replies), ranges.read("score")), "different field scores")
    cell, metrics = verify_ranges(cases, replies, hits)
    return cell, dict(transfer=history(), ranges=metrics)
