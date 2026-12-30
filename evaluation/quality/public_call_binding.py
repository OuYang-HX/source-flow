"""Location-only comparison against pinned Pylint functional diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha1, sha256
import json
from pathlib import Path

from .call_binding import digest


COMMIT = "8b8a4f5cda0a09198d0e72c084a2246ebea992d2"
LICENSE = "8c4c849e2321672c89cc1a58df54da6043021ca9"
# Git blob fingerprints from the public test directory, before reading predictions.
PAIRS = {
    "m/missing/missing_kwoa": ("80a9b549435a1f1ee1d486e8101f81de03809105",
                               "449830d9ae7e7846cc815e7739270509a934dacd"),
    "p/positional_only_arguments_expected": ("621489b85de661b0d8fae8608aa36d9592e70321",
                                             "a73455e56ce10369aa525386cdb65bff41c857d1"),
    "r/repeated_keyword": ("786c53babe5bd99bb7f1d3a1fe8142fd5f07f247",
                           "a4ac943e1d9b5ce83572c58fbd3ed5cee3876ceb"),
    "t/too/too_many_function_args": ("42af22adec55636d0ca57a6636fe1f83c2d6b341",
                                     "f396dd545e90f4af400e52546ec5f7a97fad9b1e"),
    "u/unexpected_keyword_arg": ("bb8ebc3d1a1be80123f3a7b19ef659688aaf11d4",
                                 "cead93b61f8a3fd1576447292129eacbab8f2e31"),
}
PROJECTIONS = {
    "unexpected-keyword-arg": "unexpectedKeyword",
    "too-many-function-args": "tooManyPositional",
    "positional-only-arguments-expected": "positionalOnlyKeyword",
    "missing-kwoa": "missingRequired",
    "no-value-for-parameter": "missingRequired",
    "redundant-keyword-arg": "duplicateBinding",
    "repeated-keyword": "duplicateKeyword",
}


def _read(path, fingerprint):
    raw = path.read_bytes()
    if sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest() != fingerprint:
        raise ValueError(f"pinned fixture changed: {path.name}")
    return raw


def _diagnostics(data):
    """Retain unsupported categories and unaligned entries in the inventory."""
    for row_id, text in enumerate(data.decode().splitlines(), 1):
        if not text.strip():
            continue
        parts = text.split(":", 5)
        try:
            line, column, end_line, end_column = map(int, parts[1:5])
            coordinates = [line, column, end_line, end_column]
        except ValueError:
            coordinates = None
        yield dict(row=row_id, rule=parts[0], coordinates=coordinates)


def _calls(source):
    import tree_sitter_python
    from tree_sitter import Language, Parser
    root = Parser(Language(tree_sitter_python.language())).parse(source).root_node
    calls, pending = [], [root]
    while pending:
        node = pending.pop()
        if node.type == "call":
            fn = node.child_by_field_name("function")
            form = fn.type if fn else "missing"
            calls.append(dict(span=list(node.byte_range), form=form, recovery=node.has_error,
                              coordinates=[node.start_point.row + 1, node.start_point.column,
                                           node.end_point.row + 1, node.end_point.column]))
        pending.extend(reversed(node.named_children))
    return calls, root.has_error


def catalog(folder):
    license_text = _read(folder / "LICENSE", LICENSE)
    files, sources = [], []
    for name, (code_id, label_id) in PAIRS.items():
        prefix = folder / "tests" / "functional" / name
        source = _read(prefix.with_suffix(".py"), code_id)
        expected = _read(prefix.with_suffix(".txt"), label_id)
        sites, recovery = _calls(source)
        diagnostics = list(_diagnostics(expected))
        by_span = defaultdict(list)
        for i, site in enumerate(sites):
            by_span[tuple(site["coordinates"])].append(i)
        for diag in diagnostics:
            candidates = by_span[tuple(diag["coordinates"] or ())]
            diag["site"] = candidates[0] if len(candidates) == 1 else None
        files.append(dict(path=name, source=sha256(source).hexdigest(),
                          labels=sha256(expected).hexdigest(), recovery=recovery,
                          sites=sites, diagnostics=diagnostics))
        sources.append(source)
    return dict(commit=COMMIT, license=sha256(license_text).hexdigest(), files=files), sources


def inspect_file(file, source, spans, fact):
    from jstring import Inspector
    view = Inspector({file: source})
    return [r["facts"][fact] for r in view.at_many(file, spans, facts=fact)]


def grade(rule, prediction, fact):
    if rule not in PROJECTIONS:
        return "other-rule"
    if prediction is None:
        return "unaligned"
    if not prediction.get("complete"):
        return "unknown"
    if prediction.get("contract") != "incompatible":
        return "opposite"
    issue = PROJECTIONS[rule]
    if issue not in prediction["issues"]:
        return "different-rejection"
    if issue == "missingRequired":
        if fact == "arity":
            return "coarse-missing"
        keyword_only = rule == "missing-kwoa"
        if not any(p["binding"] == "missing" and (p["kind"] == "keyword-only") == keyword_only
                   for p in prediction["parameters"]):
            return "different-rejection"
    return "conditional" if prediction.get("assumptions") else "matched"


def evaluate(index, sources, fact, query=inspect_file):
    groups, rows = Counter(), []
    for entry, source in zip(index["files"], sources, strict=True):
        predictions = query(entry["path"] + ".py", source,
                            [tuple(s["span"]) for s in entry["sites"]], fact)
        labels, seen = [], set()
        for d in entry["diagnostics"]:
            i = d["site"]
            outcome = grade(d["rule"], None if i is None else predictions[i], fact)
            groups["label/" + outcome] += 1
            if d["rule"] in PROJECTIONS and i is not None:
                seen.add(i)
            labels.append(dict(**d, outcome=outcome))
        calls = []
        for i, (site, answer) in enumerate(zip(entry["sites"], predictions, strict=True)):
            contract = answer.get("contract", "unknown")
            role = "labelled" if i in seen else "unlabelled"
            groups[f"call/{role}/{contract}"] += 1
            groups[f"form/{site['form']}/{contract}"] += 1
            calls.append(dict(index=i, role=role, contract=contract, issues=answer.get("issues", []),
                              assumptions=answer.get("assumptions", []), reasons=answer.get("reasons", [])))
        rows.append(dict(path=entry["path"], diagnostics=labels, calls=calls))
    return dict(manifest=digest(index), fact=fact, counts=dict(groups), files=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "arity", "call_binding"))
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--manifest", type=Path)
    args = p.parse_args()
    index, sources = catalog(args.folder)
    if args.mode == "freeze":
        result = index
    else:
        if args.manifest is None or json.loads(args.manifest.read_text(encoding="utf8")) != index:
            p.error("a matching frozen --manifest is required")
        result = evaluate(index, sources, args.mode)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(digest(index), result.get("counts", {}))


if __name__ == "__main__":
    main()
