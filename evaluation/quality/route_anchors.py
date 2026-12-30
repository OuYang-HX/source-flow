"""Measure transport of statement positions separately from supplied semantics.

All rules are syntactic. No event names, decisions, expected relations,
fixture identifiers, inferred object identities or CWE numbers enter a rule.
"""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from evaluation.cwe import experiment, grammars, matrix
from . import advanced_evidence, anchor_rules, exception_routes, lifecycle
from .replay import _check, _json
from .structural import _sha


def _label(ext):
    return matrix.GRAMMARS[advanced_evidence.EXTENSIONS[ext]]


def rules():
    specs = {}
    for ext in sorted(lifecycle.event_protocol._EXT):
        declaration = "function_declaration" if ext == "ets" else anchor_rules.LANGUAGES[ext][1]
        specs["scope-"+ext] = declaration
        specs["step-"+ext] = "expression_statement"
    specs["transfer-java"] = "throw_statement"
    specs["transfer-py"] = "raise_statement"
    return specs


def render():
    return "---\n".join(
        f"id: {key}\nlanguage: {_label(key.split('-')[1])}\nseverity: info\n"
        f"message: Classroom source position\nrule:\n  kind: {kind}\n"
        for key, kind in rules().items()).encode()


def population():
    # Only text, exact locations and observation keys leave the teacher.
    result = {}
    for row in lifecycle.cases()[0]:
        ext = row["file"].split(".")[-1]
        extra = [("step", e["start"], e["end"]) for e in row["contract"]["events"]]
        result[row["id"]] = (ext, row["source"], [("scope", *row["span"]), *extra])
    for row in exception_routes.inventory()["rows"]:
        ext = row["file"].split(".")[-1]
        p = row["selection"]["byteOffset"]
        result[row["key"]] = (ext, row["source"], [("transfer", p["start"], p["end"])])
    _check(len(result) == 509, "duplicate route identifier")
    return {f"Unit{i:04d}.{ext}": (key, text, required)
            for i, (key, (ext, text, required)) in enumerate(result.items())}


def _scan(exe, sources, pack):
    with TemporaryDirectory() as folder:
        temp = Path(folder)
        root = temp / "classroom"
        root.mkdir()
        for name, (_, text, _) in sources.items():
            (root / name).write_bytes(text.encode())
        path = temp / "routes.yml"
        path.write_bytes(pack)
        args = [exe, "scan", *grammars.arguments("arkts", temp), "--rule", str(path.resolve()),
                "--json=stream", "--threads", "1", "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(args, cwd=root, capture_output=True, timeout=90)
        _check(not result.returncode, result.stderr.decode(errors="replace")[:800] or "scan failed")
    hits = {name: set() for name in sources}
    expected = rules()
    for line in result.stdout.splitlines():
        hit = json.loads(line)
        name = hit["file"].replace("\\", "/").removeprefix("./")
        label = hit["ruleId"]
        ext = name.split(".")[-1]
        _check(name in sources and label in expected and label.split("-")[1] == ext
               and hit["language"] == _label(ext) and hit["severity"] == "info", "unexpected selector")
        triple = label.split("-")[0], *experiment._span(hit, sources[name][1].encode())
        _check(triple not in hits[name], "repeated route hit")
        hits[name].add(triple)
    return {name: sorted(found) for name, found in hits.items()}


def account(hits):
    sources = population()
    _check(hits.keys() == sources.keys(), "scan input changed")
    totals, reached = Counter(), set()
    languages = {}
    for name, (key, text, locations) in sources.items():
        ext = name.split(".")[-1]
        found = {tuple(triple) for triple in hits[name]}
        _check(len(locations) == len(set(locations)) and len(found) == len(hits[name]), "duplicate site")
        _check(all(f"{kind}-{ext}" in rules() and 0 <= lo < hi <= len(text.encode())
                   for kind, lo, hi in found), "invalid recorded candidate")
        wanted = set(locations)
        seen = wanted & found
        if seen == wanted:
            reached.add(key)
        row = Counter(inputs=1, complete=int(seen == wanted), required=len(wanted), reached=len(seen),
                      unlabelled=len(found - seen), candidates=len(found))
        totals.update(row)
        languages.setdefault(ext, Counter()).update(row)
    return dict(astGrep="ast-grep 0.51.4", rulesSha256=_sha(render()), inputsSha256=_sha(_json(sources)),
                totals=totals, languages=languages), reached


def observe(out):
    exe = shutil.which(os.environ.get("AST_GREP", "ast-grep"))
    _check(exe and subprocess.check_output([exe, "--version"], text=True, timeout=15).strip() ==
           "ast-grep 0.51.4", "expected ast-grep 0.51.4")
    pack = render()
    replies = _scan(str(Path(exe).resolve()), population(), pack)
    (out / "route-anchors.yml").write_bytes(pack)
    (out / "route-anchors.json").write_bytes(_json(replies))
    return account(replies)[0]
