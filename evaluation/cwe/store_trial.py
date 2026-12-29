"""Review queues for local writes in SARD #111's synthetic Java CWE-563 cases.

The may-read comparison can lose positives. The conservative queue requires
an adjacent copy or return. The evidence-only queue also checks short,
straight-line sequences and two-arm reads. Neither proves runtime usefulness.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from jstring import Inspector, __version__
from jstring.structure import position

from .suite import open_suite
from .syntax_trial import _grade, _scan, _summary

TAGS = {"initializer": 563, "assignment": 563}
# Both rules select just the identifier. For a standalone assignment require
# an earlier sibling declaration of the same name at some enclosing level.
RULES = b"""id: initializer
language: Java
severity: info
message: Initialized local variable
rule:
  kind: identifier
  inside:
    field: name
    kind: variable_declarator
    has: {field: value, regex: '.'}
    inside: {kind: local_variable_declaration}
---
id: assignment
language: Java
severity: info
message: Direct assignment after a matching local declaration
rule:
  kind: identifier
  all:
    - pattern: $NAME
    - inside:
        field: left
        kind: assignment_expression
        has: {field: operator, regex: '^=$'}
        inside: {kind: expression_statement}
    - inside:
        stopBy: end
        follows:
          stopBy: end
          kind: local_variable_declaration
          has:
            kind: variable_declarator
            has: {field: name, pattern: $NAME}
"""


def _local(definitions, definition, offset):
    slot = definition.get("slot")
    return (type(slot) is int and definition.get("kind") == "assignment"
            and definition.get("byteOffset") == offset
            and not any(d.get("kind") == "parameter" and d.get("slot") == slot for d in definitions))


def _decision(fact, offset):
    if fact.get("complete") is not True:
        return "incomplete"
    selected = fact.get("selectedDefinitions")
    definitions = fact.get("definitions")
    if not (isinstance(selected, list) and len(selected) == 1 and isinstance(definitions, list)
            and type(selected[0]) is int and 0 <= selected[0] < len(definitions)
            and all(isinstance(d, dict) for d in definitions)):
        return "unmodeled"
    definition = definitions[selected[0]]
    if definition.get("id") != selected[0] or not _local(definitions, definition, offset):
        return "unmodeled"
    if definition.get("reachable") is False:
        return "unreachable"
    readers = definition.get("uses")
    uses = fact.get("uses")
    if (definition.get("reachable") is not True or not isinstance(readers, list)
            or readers != fact.get("reachedUses") or not isinstance(uses, list)
            or not all(isinstance(u, dict) and isinstance(u.get("definitions"), list) for u in uses)
            or readers != [i for i, u in enumerate(uses) if selected[0] in u["definitions"]]):
        return "unmodeled"
    return "possibleRead" if readers else "noModeledRead"


def _adjacent(target, fact):
    """A single write in the method body, then return x or a direct local copy."""
    stmt = target.parent.parent
    if (stmt.parent.type != "block" or stmt.parent.parent.type != "method_declaration"
            or len(stmt.children_by_field_name("declarator")) > 1):
        return False
    following = stmt.next_named_sibling
    while following and following.is_extra:
        following = following.next_named_sibling
    return _read(following, target, fact, extended=False)


def _unrelated(stmt, target):
    """Only cross declarations with no initializer or a primitive literal."""
    if stmt.is_extra:
        return True
    if stmt.type != "local_variable_declaration" or len(stmt.children_by_field_name("declarator")) != 1:
        return False
    decl = stmt.child_by_field_name("declarator")
    value = decl.child_by_field_name("value")
    primitive = stmt.child_by_field_name("type").type in {"boolean_type", "integral_type"}
    return (decl.child_by_field_name("name").text != target.text
            and (not value or primitive and value.type in {"decimal_integer_literal", "true", "false"}))


def _evidence(target, fact):
    """Require an unconditional direct read after this write completes."""
    stmt = target.parent.parent
    if stmt.parent.type != "block" or len(stmt.children_by_field_name("declarator")) > 1:
        return False
    scope = stmt.parent
    while scope and scope.type in {"block", "if_statement"}:
        scope = scope.parent
    if not scope or scope.type != "method_declaration":
        return False
    following = stmt.next_named_sibling
    while following and _unrelated(following, target):
        following = following.next_named_sibling
    if not following or following.type != "if_statement":
        return _read(following, target, fact, extended=True)
    # No calls, unboxing, side effects or short circuit in the guard. Each
    # alternative needs its own exact, independently reached use.
    guard = following.child_by_field_name("condition").named_child(0)
    params = scope.child_by_field_name("parameters").named_children
    if guard.type != "identifier" or not any(
            p.type == "formal_parameter" and p.child_by_field_name("type").type == "boolean_type"
            and p.child_by_field_name("name").text == guard.text for p in params):
        return False
    return all(_read(following.child_by_field_name(key), target, fact, extended=True)
               for key in ("consequence", "alternative"))


def _read(following, target, fact, *, extended):
    if extended and following and following.type == "block":
        following = next((c for c in following.named_children if not c.is_extra), None)
    if not following:
        return False
    definitions = fact["definitions"]
    selected, = fact["selectedDefinitions"]
    if following.type == "return_statement":
        read = following.named_child(0)
    elif (extended and following.type == "expression_statement"
          and following.named_child(0).type == "method_invocation"):
        read = following.named_child(0)
    else:
        if following.type == "local_variable_declaration":
            decls = following.children_by_field_name("declarator")
            if len(decls) != 1:
                return False
            dest = decls[0].child_by_field_name("name")
            read = decls[0].child_by_field_name("value")
        elif following.type == "expression_statement":
            expr = following.named_child(0)
            if expr.type != "assignment_expression" or expr.child_by_field_name("operator").type != "=":
                return False
            dest, read = expr.child_by_field_name("left"), expr.child_by_field_name("right")
        else:
            return False
        if (dest.type != "identifier" or dest.text == target.text
                or not any(d.get("reachable") is True and _local(definitions, d, position(dest)["byteOffset"])
                           for d in definitions)):
            return False
    # A receiver or first arithmetic operand is read before the operation.
    # Never search a call's arguments or the conditional part of an expression.
    if extended and read:
        if read.type == "method_invocation" and not read.child_by_field_name("arguments").named_child_count:
            read = read.child_by_field_name("object")
        elif (read.type == "binary_expression" and read.child_by_field_name("operator").type in {"+", "-", "*"}
              and read.child_by_field_name("right").type == "decimal_integer_literal"):
            read = read.child_by_field_name("left")
    if not read or read.type != "identifier" or read.text != target.text:
        return False
    return any(u.get("byteOffset") == position(read)["byteOffset"] and u.get("definitions") == [selected]
               and u.get("slot") == definitions[selected]["slot"] and u.get("mayBeUnassigned") is False
               for u in fact["uses"])


def _predict(raw, hits):
    if not hits:
        return []
    spans = [(lo, hi) for lo, hi, _ in hits]
    if len(set(spans)) != len(spans):
        raise ValueError("duplicate local write")
    inspector = Inspector({"F.java": raw})
    answers = inspector.at_many("F.java", spans, facts="reaching")
    rows = []
    for (lo, hi, tag), answer in zip(hits, answers, strict=True):
        offset = dict(start=lo, end=hi)
        if answer.get("byteOffset") != offset:
            raise ValueError("unmatched local write offset")
        fact = answer["facts"]["reaching"]
        action = _decision(fact, offset)
        direct = proved = False
        if action == "possibleRead":
            target = inspector.evaluator.exact_node("F.java", lo, hi)
            direct, proved = _adjacent(target, fact), _evidence(target, fact)
        rows.append((lo, hi, tag, action, direct, proved))
    return rows


def _score(selected, roots, predictions):
    """Join scenario labels only after every site decision has been made."""
    profiles = {"syntax": lambda action, direct, proved: True,
                "combined": lambda action, direct, proved: action != "possibleRead",
                "conservative": lambda action, direct, proved: not direct,
                "evidenceOnly": lambda action, direct, proved: not proved,
                "noModeledRead": lambda action, direct, proved: action == "noModeledRead"}
    totals = {name: Counter() for name in profiles}
    decisions = Counter(incomplete=0, unmodeled=0, unreachable=0, possibleRead=0, noModeledRead=0)
    rules = Counter(dict.fromkeys(TAGS, 0))
    lost, ledger = {"combined": [], "conservative": [], "evidenceOnly": []}, sha256()
    for case, files in selected:
        trees = tuple(roots[f] for f in files)
        rows = [predictions[f] for f in files]
        for sites in rows:
            for _, _, tag, action, _, _ in sites:
                rules[tag] += 1
                decisions[action] += 1
        matches = {}
        for name, include in profiles.items():
            hits = [[row[:3] for row in sites if include(*row[3:])] for sites in rows]
            counts, matches[name] = _grade(case, trees, hits, TAGS)
            totals[name].update(counts)
            if name in lost and counts["pairedCases"] and matches["syntax"]["bad"] and not matches[name]["bad"]:
                lost[name].append(case.number)
        ledger.update((json.dumps([case.number, rows, matches], sort_keys=True) + "\n").encode())
    overall = {}
    for name, counts in totals.items():
        overall[name] = dict(_summary(counts), reviews=counts["badHit"] + counts["goodHit"],
                             badMiss=counts["bad"] - counts["badHit"])
    for name, key in (("combined", "delta"), ("conservative", "conservativeDelta"),
                      ("evidenceOnly", "evidenceOnlyDelta")):
        before, after = overall["syntax"], overall[name]
        overall[key] = dict(sitesRemoved=before["sites"] - after["sites"],
                            reviewsRemoved=before["reviews"] - after["reviews"],
                            goodRemoved=before["goodHit"] - after["goodHit"],
                            lostPositives=len(lost[name]))
    return dict(overall=overall, byDecision=dict(decisions), byRule=dict(rules),
                lostPositiveCases=lost["combined"], conservativeLostPositiveCases=lost["conservative"],
                evidenceOnlyLostPositiveCases=lost["evidenceOnly"], ledgerSha256=ledger.hexdigest())


def run(path: Path, executable: str):
    with open_suite(path) as (archive, cases, meta):
        selected = [(case, [f"F{case.number:05d}_{i}.java" for i in range(len(case.files))])
                    for case in cases if case.cwe == 563]
        sources = {name: archive.read(member.path) for case, files in selected
                   for name, member in zip(files, case.files, strict=True)}
    if not sources:
        raise ValueError("no CWE-563 cases")
    version, roots, hits = _scan(executable, sources, RULES, TAGS)
    predictions = {f: _predict(raw, hits[f]) for f, raw in sources.items()}
    return {
        "schema": 1, "dataset": meta, "cwe": 563,
        "task": "Local write review queues in paired Juliet Java 1.3 scenarios only.",
        "engine": {"sourceFlow": __version__, "astGrep": version, "facts": "reaching"},
        "ruleSha256": sha256(RULES).hexdigest(), **_score(selected, roots, predictions),
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if not (path := os.getenv("JULIET_JAVA_ZIP")):
        cli.error("set JULIET_JAVA_ZIP to the NIST SARD #111 ZIP")
    try:
        report = run(Path(path), os.getenv("AST_GREP", "ast-grep"))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(report["overall"], sort_keys=True))


if __name__ == "__main__":
    main()
