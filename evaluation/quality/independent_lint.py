"""Two independently locked lint fixtures. No project checkout or runtime required."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import tree_sitter_go
import tree_sitter_python
from tree_sitter import Language, Parser


# Keep source, expected diagnostics, license and predictions outside the repository.
PINS = {
    "python": {
        "using_constant_test.py": "380c24d9d1eef16f0ca691e8e8475df41f9a8ab6b286430329a33f42538b16db",
        "using_constant_test.txt": "12181c5f34fce1bd8312e5c0979baf863dbfea31be9614e1316ea0af0667c161",
        "LICENSE": "f97b14080de8b8490d60eb3d620ebc419943e0779466d1dd0d5d6f68fe195dcd",
        "pyproject.toml": "41b955b20a40000eac422e809139f5e0aa785843a5ac4c93f07dc55e9a560c3c",
    },
    "go": {
        "a.go": "8733a15046606d6a9d29555df1812db9a19b80ded03cc77e2cb10c255e751c12",
        "LICENSE": "2d36597f7117c38b006835ae7f537487207d8ec407aa9d9980794b2030cbc067",
    },
}
MANIFESTS = {
    "python": "e830ec5ba7364c55c17da1e50950257feaf5200e3ebe3b87f83dac006795fdea",
    "go": "57e64383bb26fc5369b5bf8d69c540cd0533a63f07feb586ab3e9e61a4008daf",
}
FACTS = {"python": ("guards", "state"), "go": ("shifts",)}
VERSIONS = ("original", "masked")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def _digest(data):
    return sha256(data).hexdigest()


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _strip_comments(parser, root, source):
    masked = bytearray(source)
    for node in _walk(root):
        if node.type == "comment":
            masked[node.start_byte:node.end_byte] = re.sub(rb"[^\r\n]", b" ", node.text)
    masked = bytes(masked)
    other = parser.parse(masked).root_node
    _require(not other.has_error, "invalid comment control")
    changed = []

    def check(a, b):
        _require(a.type == b.type and a.is_named == b.is_named, "grammar changed")
        if a.byte_range != b.byte_range:
            # A container may include leading or trailing comments in its raw span.
            _require(a.type in {"source_file", "block", "function_definition"}
                     and masked[a.start_byte:a.end_byte].strip() == b.text.strip(),
                     "non-comment range changed")
            changed.append(dict(node=a.type, original=list(a.byte_range), masked=list(b.byte_range)))
        if not a.child_count:
            _require(a.text == b.text, "token changed")
        left = ((a.field_name_for_child(i), n) for i, n in enumerate(a.children) if n.type != "comment")
        for (field, child), (i, control) in zip(left, enumerate(b.children), strict=True):
            _require(field == b.field_name_for_child(i), "field changed")
            check(child, control)

    check(root, other)
    return masked, changed


def _site(node, form, **kwargs):
    return dict(form=form, line=node.start_point.row + 1, span=list(node.byte_range), **kwargs)


def _python(root, source, expected):
    """Use the complete .txt coordinates, never the first expression on a line."""
    sites, markers = [], Counter()
    targets = {}
    for node in _walk(root):
        if node.type == "comment":
            if hit := re.fullmatch(rb"#\s*\[([\w-]+)]\s*", node.text):
                markers[node.start_point.row + 1, hit[1].decode()] += 1
            continue
        if node.type in {"if_statement", "elif_clause", "while_statement"}:
            expr = node.child_by_field_name("condition")
        elif node.type in {"conditional_expression", "if_clause"}:
            parts = [n for n in node.named_children if n.type != "comment"]
            _require(len(parts) == (3 if node.type == "conditional_expression" else 1),
                     "unexpected Python condition")
            expr = parts[len(parts) // 2]
        else:
            continue
        scope = node.parent
        while scope and scope.type != "function_definition":
            scope = scope.parent
        params = bool(scope and scope.child_by_field_name("parameters").named_child_count)
        site = _site(expr, node.type, parameters=params)
        sites.append(site)
        positions = [(expr.byte_range, "expression")]
        if node.type == "if_statement":
            positions.append((node.byte_range, "owner"))
        for key, location in positions:
            _require(key not in targets, "ambiguous location")
            targets[key] = site, location

    lines = source.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))

    def byte(line, column):
        row, col = int(line) - 1, int(column)
        _require(0 <= row < len(lines) and 0 <= col <= len(lines[row].rstrip(b"\r\n")),
                 "invalid Python coordinates")
        return starts[row] + col

    for fields in csv.reader(expected.decode().splitlines(), delimiter=":", strict=True):
        rule, row, col, endrow, endcol, _, _, confidence = fields
        _require(rule in {"using-constant-test", "comparison-of-constants"}, "unregistered message")
        markers[int(row), rule] -= 1
        key = byte(row, col), byte(endrow, endcol)
        _require(key in targets, "unmatched Python diagnostic")
        site, location = targets[key]
        _require("label" not in site, "duplicate Python diagnostic")
        site["label"] = dict(rule=rule, location=location, span=list(key), confidence=confidence)
    _require(not any(markers.values()), "source annotations disagree with .txt")
    return sites


def _go(root):
    """Only this fixture's two want formats are accepted. No execution of patterns."""
    sites, labels, lines = [], [], defaultdict(list)
    for node in _walk(root):
        if node.type == "comment" and b"want" in node.text:
            hit = re.fullmatch(rb'// want "(?:[^"]+ \.(\d+) bits\. )?too small for shift(?: of (\d+))?"',
                               node.text)
            _require(hit and bool(hit[1]) == bool(hit[2]), "unrecognized want comment")
            labels.append((node, hit))
        elif node.type in {"assignment_statement", "binary_expression"}:
            op = node.child_by_field_name("operator")
            if op and op.type in {"<<", ">>", "<<=", ">>="}:
                form = "compound" if op.type.endswith("=") else "binary"
                site = _site(node, form, operator=op.type, token=list(op.byte_range))
                _require(site["line"] == op.start_point.row + 1, "multi-line operator")
                sites.append(site)
                lines[site["line"]].append(site)
    for comment, match in labels:
        row = lines[comment.start_point.row + 1]
        _require(len(row) == 1 and "label" not in row[0], "want without a unique shift")
        label = dict(rule="shift", location="line", comment=list(comment.byte_range))
        if match[1]:
            label.update(width=int(match[1]), count=int(match[2]))
        row[0]["label"] = label
    return sites


def inventory(language, source, expected=b""):
    grammar = tree_sitter_python if language == "python" else tree_sitter_go
    parser = Parser(Language(grammar.language()))
    root = parser.parse(source).root_node
    _require(not root.has_error, "invalid fixture")
    masked, changed = _strip_comments(parser, root, source)
    sites = _python(root, source, expected) if language == "python" else _go(root)
    sites.sort(key=lambda s: s["span"])
    _require(len(set(tuple(s["span"]) for s in sites)) == len(sites), "duplicate query")
    manifest = dict(language=language, facts=list(FACTS[language]), source=_digest(source),
                    masked=_digest(masked), containers=changed, sites=sites)
    return manifest, {"original": source, "masked": masked}


def freeze(language, root):
    files = {name: (root / name).read_bytes() for name in PINS[language]}
    _require({k: _digest(v) for k, v in files.items()} == PINS[language], "upstream SHA-256 changed")
    file = "using_constant_test.py" if language == "python" else "a.go"
    manifest, sources = inventory(language, files[file], files.get("using_constant_test.txt", b""))
    manifest.update(file=file, pins=PINS[language])
    _require(_digest(encode(manifest)) == MANIFESTS[language], "manifest SHA-256 changed")
    return manifest, sources


def predict(manifest, sources):
    from jstring import Inspector

    file, spans = manifest["file"], [s["span"] for s in manifest["sites"]]
    predictions = {}
    for version in VERSIONS:
        predictions[version] = {}
        for fact in manifest["facts"]:
            inspector = Inspector({file: sources[version].decode()})
            rows = []
            for start, end in spans:
                try:
                    result = inspector.at(file, start, end, facts=fact)
                except Exception as exc:
                    result = {"exception": type(exc).__name__}
                rows.append(dict(span=[start, end], result=result))
            predictions[version][fact] = rows
    return dict(manifest=_digest(encode(manifest)), predictions=predictions)


def _position(answer, site, key="span"):
    offset = answer.get("byteOffset", {})
    pair = [offset.get("start"), offset.get("end")]
    return (type(answer.get("line")) is int and answer["line"] == site["line"]
            and all(type(n) is int for n in pair) and pair == site[key])


def _guard(data, site):
    counts = data.get("counts", {})
    if not all(type(counts.get(k)) is int and counts[k] >= 0 for k in ("true", "false", "excluded")):
        return "invalid"
    yes, no = counts["true"], counts["false"]
    if (type(data.get("inputs")) is not int or data["inputs"] <= 0
            or not site["parameters"] and data["inputs"] != 1
            or yes + no + counts["excluded"] != data["inputs"]):
        return "invalid"
    verdict = ("mixed" if yes and no else "always-true" if yes else
               "always-false" if no else "unreachable")
    return verdict if data.get("verdict") == verdict else "invalid"


def _state(data):
    value = data.get("value")
    kinds = {bool: "boolean", int: "integer", str: "string", float: "float", type(None): "null"}
    if ("value" not in data or type(value) not in kinds or data.get("kind") != kinds[type(value)]
            or type(value) is float and not math.isfinite(value)):
        return "unknown"
    return "truthy" if value else "falsy"


def _shift(data, site, file):
    op = site["operator"]
    tokens = [s for s in data.get("evidence", []) if s.get("role") == "operator"]
    if (data.get("operator") not in (op, op.rstrip("=")) or len(tokens) != 1
            or tokens[0].get("file") != file or not _position(tokens[0], site, "token")):
        return "misplaced"
    if data.get("behavior", {}).get("atLeastWidth") != "defined" or data.get("negative") != "none":
        return "unknown"
    relation = data.get("atLeastWidth")
    return {"all": "wide", "none": "below", "some": "mixed"}.get(relation, "unknown")


def project(answer, manifest, site, fact):
    """Compare the position and public result only. Labels are consulted in score."""
    if "exception" in answer:
        return "exception"
    if (answer.get("file") != manifest["file"] or answer.get("language") != manifest["language"]
            or not _position(answer, site)):
        return "misplaced"
    data = answer["facts"][fact]
    if fact == "guards" and "byteOffset" in data and not _position(data, site):
        return "misplaced"
    if data.get("complete") is not True or data.get("reasons") != []:
        return "unknown"
    if fact == "guards":
        status = _guard(data, site) if _position(data, site) else "misplaced"
    elif fact == "state":
        status = _state(data)
    else:
        status = _shift(data, site, manifest["file"])
    if status not in {"misplaced", "invalid", "unknown"} and data.get("assumptions"):
        return "conditional"
    return status


def _numeric(answer, label, status):
    if status not in {"wide", "below", "mixed"}:
        return status
    data = answer["facts"]["shifts"]
    bits, values = data.get("operand", {}).get("bits"), data.get("count", {}).get("values")
    if type(bits) is not int or not isinstance(values, list) or len(values) != 1 or type(values[0]) is not int:
        return "unknown"
    if bits == label["width"] and values[0] == label["count"] and status == "wide":
        return "exact"
    return "different"


def _group(site):
    label = site.get("label")
    if not label:
        return "silent"
    if label["rule"] == "shift":
        return "want-numeric" if "width" in label else "want-only"
    return label["rule"] + "/" + label["location"]


def score(manifest, run):
    _require(run["manifest"] == _digest(encode(manifest)), "wrong predictions for this manifest")
    facts, sites = manifest["facts"], manifest["sites"]
    results = run["predictions"]
    _require(set(results) == set(VERSIONS), "missing control")
    _require(all(set(v) == set(facts) for v in results.values()), "missing fact")
    summaries, comparisons, details = {}, {}, []
    for fact in facts:
        totals = {v: defaultdict(Counter) for v in VERSIONS}
        changes = dict(raw=[], status=[])
        for site, original, masked in zip(sites, results["original"][fact],
                                          results["masked"][fact], strict=True):
            group = _group(site) + "/" + site["form"]
            detail = dict(fact=fact, group=group, line=site["line"], span=site["span"])
            for version, row in zip(VERSIONS, (original, masked), strict=True):
                _require(encode(row["span"]) == encode(site["span"]), "missing or displaced prediction")
                try:
                    status = project(row["result"], manifest, site, fact)
                    item = dict(status=status)
                    if "width" in site.get("label", {}):
                        item["numeric"] = _numeric(row["result"], site["label"], status)
                except (KeyError, AttributeError, TypeError, ValueError):
                    item = dict(status="invalid")
                    if "width" in site.get("label", {}):
                        item["numeric"] = "invalid"
                for field, value in item.items():
                    totals[version][field + "/" + group][value] += 1
                detail[version] = item
            details.append(detail)
            if encode(original) != encode(masked):
                changes["raw"].append(site["span"])
            if detail["original"] != detail["masked"]:
                changes["status"].append(site["span"])
        summaries[fact], comparisons[fact] = totals, changes
    return dict(summary=summaries, changes=comparisons, details=details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "predict", "score"))
    parser.add_argument("language", choices=PINS)
    parser.add_argument("root", type=Path, help="offline directory of the pinned upstream files")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest, sources = freeze(args.language, args.root)
    output = manifest
    if args.action != "freeze":
        _require(args.manifest and args.manifest.read_bytes() == encode(manifest), "supply frozen manifest")
        if args.action == "predict":
            output = predict(manifest, sources)
        else:
            _require(args.predictions, "supply predictions")
            output = score(manifest, json.loads(args.predictions.read_bytes()))
    with args.out.open("xb") as stream:
        stream.write(encode(output))


if __name__ == "__main__":
    main()
