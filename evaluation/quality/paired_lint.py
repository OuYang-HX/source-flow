"""Supplement three frozen lint panels at their existing query coordinates."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from tree_sitter import Language, Parser

from . import condition_corpus as ecma
from . import independent_lint as lint
from .independent_lint import VERSIONS, encode


BASELINES = {
    "python": "a3c01485c60b757db517375a4ef7bf71b096daeb148a2c72b763e5bdfddebfee",
    "go": "4b76dfae91fc0693b23d22d84d516daeb50bdde9a8a3e58f5ad7b2d274656730",
    "eslint": "c732071883923105b8c623b64440df969486a88519efe929be52ba51872ab449",
}
LOCKS = {
    "python": "9ddceaca58fb02b4d70b9c9b3e424588f1265f4ae42ed62e04a0e4d68663a5c9",
    "go": "e42a4da839d3df312902b7ed6d4ed068cf10b602c55b2527b04ec2c2c05b3ed6",
    "eslint": "6a3ae9764b4c67f3062ec58599381c5cf273bce56c4794c9dcf82c306ef9eef4",
}
LICENSE = "3b6be04f862a077a4b97929dbf247299360824d9365f8603c263769303ace18c"
FAILURES = {"misplaced", "misaligned", "invalid", "exception", "error"}
DIRECTIONS = {"always-true", "always-false", "wide", "below"}
ES_KEYS = ("group", "index", "label", "mode", "kind", "span")


def _check(value, message):
    if not value:
        raise ValueError(message)


def _digest(data):
    return sha256(data).hexdigest()


def _node(root, span):
    node = root.named_descendant_for_byte_range(*span)
    _check(node and list(node.byte_range) == span, "selector is no longer an exact node")
    return node


def _eslint(source):
    """Retain every RuleTester case. Do not map a case label to an arbitrary slot."""
    inventory, sources = ecma.inventory(source)
    parser = Parser(Language(ecma.tree_sitter_javascript.language()))
    cases, sites, files = [], [], []
    for case, code in zip(inventory["cases"], sources, strict=True):
        _check(not case["syntaxError"], "unparsed ESLint input")
        record = {k: case[k] for k in ("group", "index", "label", "sha256", "line")}
        omitted = [s["owner"] for s in case["sites"] if s["span"] is None]
        cases.append(dict(record, omitted=omitted, slots=len(case["sites"])))
        masked, _ = lint._strip_comments(parser, parser.parse(code).root_node, code)
        _check(masked == code, "old ESLint data only covers the original bytes")
    for case, code, mode, kind, span in ecma._queries(inventory, sources):
        root = parser.parse(code).root_node
        node = _node(root, span)
        if mode == "wrapped":
            masked, _ = lint._strip_comments(parser, root, code)
            _check(masked == code, "wrapped ESLint control changed")
        site = dict(group=case["group"], index=case["index"], label=case["label"],
                    mode=mode, kind=kind, span=span, node=node.type, line=node.start_point.row + 1)
        sites.append(site)
        files.append(code)
    return dict(old=_digest(ecma.serialize(inventory).encode()), language="javascript",
                file="Page.js", cases=cases, sites=sites), {v: files for v in VERSIONS}


def panel(corpus, folder):
    if corpus == "eslint":
        source = (folder / "no-constant-condition.js").read_bytes()
        _check(_digest(source) == ecma.FIXTURE_HASH and _digest((folder / "LICENSE").read_bytes()) == LICENSE,
               "ESLint fixture or license changed")
        manifest, sources = _eslint(source)
        _check(manifest["old"] == ecma.INVENTORY_HASH, "ESLint selector changed")
    else:
        old, snapshots = lint.freeze(corpus, folder)
        module = lint.tree_sitter_python if corpus == "python" else lint.tree_sitter_go
        root = Parser(Language(module.language())).parse(snapshots["original"]).root_node
        sites = [dict(s, node=_node(root, s["span"]).type) for s in old["sites"]]
        manifest = dict(old=_digest(encode(old)), file=old["file"], language=corpus, sites=sites)
        sources = {v: [data] * len(sites) for v, data in snapshots.items()}
    manifest.update(corpus=corpus, baseline=BASELINES[corpus],
                    fact="shift_operands" if corpus == "go" else "truth")
    return manifest, sources


def predict(manifest, sources, inspector_class):
    file, fact = manifest["file"], manifest["fact"]
    predictions = {}
    for version in VERSIONS:
        inspector, rows = None, []
        for i, (site, source) in enumerate(zip(manifest["sites"], sources[version], strict=True)):
            try:
                if inspector is None or manifest["corpus"] == "eslint":
                    inspector = inspector_class({file: source.decode()})
                answer = inspector.at(file, *site["span"], facts=fact)
                encode(answer)
            except Exception as exc:
                answer = {"exception": type(exc).__name__}
            rows.append(dict(index=i, span=site["span"], answer=answer))
        predictions[version] = rows
    return dict(manifest=_digest(encode(manifest)), predictions=predictions)


def _strings(items):
    return isinstance(items, list) and all(isinstance(x, str) and x.strip() for x in items)


def _new(answer, manifest, site):
    """Project one response. Neither old outcomes nor lint labels set its direction."""
    if "exception" in answer:
        return dict(status="exception")
    if (answer.get("file") != manifest["file"] or answer.get("language") != manifest["language"]
            or not lint._position(answer, site)):
        return dict(status="misplaced")
    fact = manifest["fact"]
    data = answer["facts"][fact]
    truth = fact == "truth"
    if truth and not lint._position(data, site):
        return dict(status="misplaced")
    if not truth and "operator" in data and data["operator"] != site["operator"]:
        return dict(status="misplaced")
    assumptions = data.get("assumptions", None if truth else [])
    reasons = data.get("reasons")
    _check(_strings(reasons) and _strings(assumptions), "bad explanation")
    if data.get("complete") is False:
        _check(reasons and (not truth or data.get("verdict") == "unknown"), "malformed unknown")
        return dict(status="unknown", assumptions=assumptions)
    _check(data.get("complete") is True and not reasons, "bad completion")
    if truth:
        status = data.get("verdict")
        _check(status in ("always-true", "always-false"), "bad truth verdict")
    else:
        status = lint._shift(data, site, manifest["file"])
    return dict(status=status, assumptions=assumptions)


def _old_rows(manifest, old, version):
    """The old JavaScript records have statuses only, the other two have full answers."""
    sites = manifest["sites"]
    corpus = manifest["corpus"]
    if corpus == "eslint":
        _check(old["inventorySha256"] == manifest["old"], "ESLint inventory mismatch")
        for fact in ecma.FACTS:
            for site, answer in zip(sites, old["results"][fact]["rows"], strict=True):
                _check(all(answer[k] == site[k] for k in ES_KEYS), "misaligned ESLint baseline")
                yield fact, answer["status"]
    else:
        _check(old["manifest"] == manifest["old"], "baseline selector mismatch")
        for fact in lint.FACTS[corpus]:
            for site, row in zip(sites, old["predictions"][version][fact], strict=True):
                _check(row["span"] == site["span"], "misaligned lint baseline")
                yield fact, lint.project(row["result"], manifest, site, fact)


def _qualifier(assumptions):
    if not assumptions:
        return ""
    if "normal evaluation" in assumptions:
        return "normal" if len(set(assumptions)) == 1 else "normal-plus"
    return "other"


def _column(result, key="status"):
    value = result[key]
    qualifier = _qualifier(result.get("assumptions"))
    if value in FAILURES or value == "unknown" or not qualifier:
        return value
    return f"conditional-{qualifier}/{value}"


def _change(fact, site, old, current):
    before = {"truthy": "always-true", "falsy": "always-false"}.get(old, old)
    after = current["status"]
    if before in FAILURES or after in FAILURES:
        return "failed"
    if fact == "state" and (site["node"] == "lambda" or site["node"] in ecma.FUNCTIONS):
        return "function-summary"
    if before not in DIRECTIONS and before != "unknown":
        return "other-prior-domain"
    if after in DIRECTIONS:
        if current["assumptions"]:
            return "conditional-only"
        if before == "unknown":
            return "additional-" + after
        return "same-direction" if before == after else "different-direction"
    if after == "mixed":
        return "mixed-width"
    return "prior-only" if before in DIRECTIONS else "both-unknown"


def _cases(manifest, rows, counters):
    grouped = defaultdict(list)
    for i, (site, row) in enumerate(zip(manifest["sites"], rows, strict=True)):
        if site["mode"] == "raw":
            grouped[site["group"], site["index"]].append((i, row["current"]))
    cases = []
    for case in manifest["cases"]:
        positions = grouped.pop((case["group"], case["index"]), [])
        _check(len(positions) + len(case["omitted"]) == case["slots"], "missing ESLint slot")
        if not case["slots"]:
            status = "no-slot"
        elif not positions:
            status = "omitted"
        elif any(r["status"] in FAILURES for _, r in positions):
            status = "failed"
        elif any(r["status"] in DIRECTIONS and not r["assumptions"] for _, r in positions):
            status = "proved"
        elif any(r["status"] in DIRECTIONS for _, r in positions):
            status = "conditional"
        else:
            status = "unknown"
        counters["case/" + case["label"]][status] += 1
        cases.append(dict(case, status=status, queries=[i for i, _ in positions]))
    _check(not grouped, "extra ESLint positions")
    return cases


def _bucket(manifest, site):
    if manifest["corpus"] == "eslint":
        return "/".join((site["mode"], site["label"], site["kind"]))
    return lint._group(site) + "/" + site["form"]


def score(manifest, old, run):
    _check(run["manifest"] == _digest(encode(manifest)), "prediction panel mismatch")
    predictions = run["predictions"]
    _check(set(predictions) == set(VERSIONS), "incomplete comment controls")
    result = {}
    for version in VERSIONS:
        prior, counters, rows = defaultdict(list), defaultdict(Counter), []
        for fact, value in _old_rows(manifest, old, version):
            prior[fact].append(value)
        for i, (site, row) in enumerate(zip(manifest["sites"], predictions[version], strict=True)):
            _check(type(row["index"]) is int and row["index"] == i and encode(site["span"]) == encode(row["span"]),
                   "missing or reordered query")
            label = site.get("label")
            numeric = isinstance(label, dict) and "width" in label
            try:
                current = _new(row["answer"], manifest, site)
                if numeric:
                    data = row["answer"].get("facts", {}).get(manifest["fact"])
                    current["numeric"] = lint._numeric({"facts": {"shifts": data}}, label, current["status"])
            except (KeyError, AttributeError, TypeError, ValueError):
                current = dict(status="invalid")
                if numeric:
                    current["numeric"] = "invalid"
            bucket = _bucket(manifest, site)
            counters["position/" + bucket][_column(current)] += 1
            if numeric:
                counters["numeric/" + bucket][_column(current, "numeric")] += 1
            base = {fact: statuses[i] for fact, statuses in prior.items()}
            changes = {fact: _change(fact, site, value, current) for fact, value in base.items()}
            for fact, transition in changes.items():
                counters[f"pair/{fact}/{bucket}"][transition] += 1
            rows.append(dict(index=i, span=site["span"], bucket=bucket, old=base, current=current,
                             changes=changes))
        result[version] = dict(rows=rows, counts=counters)
        if manifest["corpus"] == "eslint":
            result[version]["cases"] = _cases(manifest, rows, counters)

    changes = {}
    for key, data in [("answers", predictions), ("projection", {k: v["rows"] for k, v in result.items()})]:
        changes[key] = [i for i, (a, b) in enumerate(zip(data["original"], data["masked"], strict=True))
                        if encode(a) != encode(b)]
    return dict(manifest=run["manifest"], baseline=manifest["baseline"], results=result,
                controlChanges=changes)


def _read(path, digest=None):
    data = path.read_bytes()
    if digest:
        _check(_digest(data) == digest, "changed manifest or baseline")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("freeze", "predict", "score"):
        command = commands.add_parser(action)
        command.add_argument("corpus", choices=LOCKS)
        if action != "score":
            command.add_argument("folder", type=Path)
        if action != "freeze":
            command.add_argument("--manifest", required=True, type=Path)
        if action == "score":
            command.add_argument("--predictions", required=True, type=Path)
            command.add_argument("--baseline", required=True, type=Path)
        command.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    key = args.corpus
    if args.action == "score":
        payload = score(_read(args.manifest, LOCKS[key]), _read(args.baseline, BASELINES[key]),
                        _read(args.predictions))
    else:
        manifest, sources = panel(key, args.folder)
        _check(_digest(encode(manifest)) == LOCKS[key], "selector or input changed")
        payload = manifest
        if args.action == "predict":
            _check(args.manifest.read_bytes() == encode(manifest), "supply the frozen manifest")
            from jstring import Inspector
            payload = predict(manifest, sources, Inspector)
    with args.out.open("xb") as stream:
        stream.write(encode(payload))


if __name__ == "__main__":
    main()
