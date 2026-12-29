"""Independent caller reachability, budget and snapshot controls. Preserve all raw labels."""
import argparse
import json
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from importlib import import_module
from pathlib import Path

from tree_sitter import Language, Parser

from .context_oracle import (
    MODULES, Site, _build, _file, _function, _mark, _proofs, _reference,
    chain_score, evaluate, fingerprint,
)

LANGUAGES = ("java", "py", "js", "ts", "go", "rs")
CROSS_FILE = LANGUAGES[:-1]
VERSIONS = ("peers", "caller_change", "target_change", "unrelated_file",
            "open_peer", "removed", "restore")
CORPUS_HASH = "2f58fbb690047c6b82655275f411015cb2f7a4a60229f060ff162adbc8ed105e"
INVENTORY_HASH = "dd7ac386f9ee84982cfbdd0166b8a7c98b5d1e614865e74d21fbf138005df549"


def _target(ext, sign="+"):
    return _function(ext, "size", ("r", "c"), _mark("seed", "delta"),
                     [("let", "delta", "r * 10 " + sign + " c")], export=True)


def _regular(ext):
    def case(name, body, expected):
        return _build(name, ext, {"Grid." + ext: _file(ext, _target(ext) + body)}, expected)

    def preview(text, steps=()):
        return _function(ext, "preview", (), text, steps)

    def two_calls(left, right):
        return preview(_mark("one", left) + " + " + _mark("two", right))

    dead = _mark("dead", "size(8, 8)")
    live = _mark("live", "size(3, 7)")
    yield case("caller_constant_branch", preview(live, [("if", "2 * 3 == 5", "return " + dead)]),
               {"dead": None, "live": 37})
    guard = "1 > 2" + (" and " if ext == "py" else " && ") + dead + " > 0"
    yield case("caller_short_circuit", preview(live, [("if", guard, "return 0")]),
               {"dead": None, "live": 37})

    relay = _function(ext, "relay", ("a", "b"), _mark("near", "size(b, a)"),
                      [("if", "a + b > 10", "return 0")])
    yield case("relay_exit", relay + two_calls("relay(2, 4)", "relay(8, 5)"),
               {"near one": 42, "near two": None})
    choose = _function(ext, "choose", ("a", "b"), _mark("reversed", "size(b, a)"),
                       [("if", "a == b", "return " + _mark("ordered", "size(a, b)"))])
    yield case("relay_partition", choose + two_calls("choose(2, 2)", "choose(1, 3)"),
               {"ordered one": 22, "reversed one": None, "ordered two": None, "reversed two": 31})

    assign = "x = u - 1" + ("\n        " if ext == "py" else "; ") + "y = u + 1"
    pair = _function(ext, "pair", ("u",), _mark("near", "size(x, y)"),
                     [("let", "x", "u"), ("let", "y", "9 - u"), ("if", "u > 3", assign)])
    yield case("correlated_branch_writes", pair + two_calls("pair(1)", "pair(4)"),
               {"near one": 18, "near two": 35})

    # Keep the original transcription error. Quarantine this entire template.
    derived = _function(ext, "cell", ("u",), _mark("near", "size(u * u, u + 1)"))
    yield case("shared_argument", derived + two_calls("cell(1)", "cell(3)"),
               {"near one": 12, "near two": 43})

    chain = _function(ext, "step0", ("n",), _mark("k0", "size(n, 1)"))
    for i in range(1, 20):
        chain += _function(ext, f"step{i}", ("n",), _mark(f"k{i}", f"step{i-1}(n + 1)"))
    key = " ".join(f"k{i}" for i in range(20)) + " entry"
    yield case("depth_budget", chain + preview(_mark("entry", "step19(0)") + " + " + live),
               {key: 191, "live": 37})
    fans, expected = [], {}
    for i in range(1, 97):
        key = f"branch{i}"
        fans.append(_function(ext, f"sample{i}", (), _mark(key, f"size({i}, 2)")))
        expected[key] = i * 10 + 2
    yield case("width_budget", "".join(fans), expected)


def _peer(ext, variant):
    imports = ("from Grid import size\n" if ext == "py" else
               "import { size } from './Grid';\n" if ext in MODULES else "")
    name = "Grid.size" if ext == "java" else "size"
    sign = "-" if variant == "target_change" else "+"
    files = {"Grid." + ext: _file(ext, _target(ext, sign))}
    if variant == "removed":
        return _build(variant, ext, files, {}, boundary="missing")
    left = _function(ext, "drawA", (), _mark("left", name + "(3, 1)"))
    args = {"caller_change": "(9, 2)", "open_peer": "(4, n)"}.get(variant, "(2, 9)")
    unresolved = variant == "open_peer"
    right = _function(ext, "drawB", ("n",) if unresolved else (), _mark("right", name + args))
    files["Sheet." + ext] = _file(ext, left, "Sheet", imports)
    files["Panel." + ext] = _file(ext, right, "Panel", imports)
    if variant == "unrelated_file":
        files["Title." + ext] = _file(ext, _function(ext, "title", (), "7"), "Title")
    if unresolved:
        return _build(variant, ext, files, {"left": 31}, uncertain=("right",), boundary="missing")
    values = {"left": 31, "right": 92 if variant == "caller_change" else 29}
    if variant == "target_change":
        values = {"left": 29, "right": 11}
    return _build(variant, ext, files, values)


def corpus():
    return ([case for ext in LANGUAGES for case in _regular(ext)]
            + [_peer(ext, variant) for ext in CROSS_FILE for variant in VERSIONS])


def validate(cases):
    aliases = {"rs": "rust", "py": "python", "js": "javascript", "ts": "typescript"}
    parsers = {}
    for case in cases:
        ext = case.extension
        if ext not in parsers:
            module = import_module("tree_sitter_" + aliases.get(ext, ext))
            language = module.language_typescript() if ext == "ts" else module.language()
            parsers[ext] = Parser(Language(language))
        roots = {f: parsers[ext].parse(src.encode()).root_node for f, src in case.sources.items()}
        if any(root.has_error for root in roots.values()):
            raise ValueError(f"syntax error in {case.name}/{ext}")
        file, a, b = case.seed
        node = roots[file].descendant_for_byte_range(a, b)
        if node.type != "identifier" or node.byte_range != (a, b):
            raise ValueError("invalid seed")
        for chain in (*dict(case.expected), *case.uncertain):
            for file, a, b in chain:
                node = roots[file].descendant_for_byte_range(a, b)
                if (node.type not in {"call", "call_expression", "method_invocation"}
                        or node.byte_range != (a, b)):
                    raise ValueError("invalid call")


def inventory(cases):
    validate(cases)
    data = {"sha256": fingerprint(cases), "cases": [asdict(case) for case in cases]}
    document = json.dumps(data, sort_keys=True, indent=2) + "\n"
    if data["sha256"] != CORPUS_HASH or sha256(document.encode()).hexdigest() != INVENTORY_HASH:
        raise ValueError("frozen control set changed")
    return document


def _arithmetic(name):
    """Review hand calculations independently. Never pass these values to the scorer."""
    def value(r, c):
        return 10 * r + c

    if name in {"caller_constant_branch", "caller_short_circuit"}:
        taken = 2 * 3 == 5 if name == "caller_constant_branch" else 1 > 2
        return [value(8, 8) if taken else None, None if taken else value(3, 7)]
    if name == "relay_exit":
        return [value(y, x) if x + y <= 10 else None for x, y in ((2, 4), (8, 5))]
    if name == "relay_partition":
        return [v for a, b in ((2, 2), (1, 3)) for v in (
            value(a, b) if a == b else None, value(b, a) if a != b else None)]
    if name == "correlated_branch_writes":
        return [value(x - 1, x + 1) if x > 3 else value(x, 9 - x) for x in (1, 4)]
    if name == "shared_argument":
        return [value(x * x, x + 1) for x in (1, 3)]
    if name == "depth_budget":
        return [value(len(range(1, 20)), 1), value(3, 7)]
    if name == "width_budget":
        return [value(i, 2) for i in range(1, 97)]
    return {
        "removed": [], "open_peer": [value(3, 1)], "target_change": [value(3, -1), value(2, -9)],
        "caller_change": [value(3, 1), value(9, 2)], "peers": [value(3, 1), value(2, 9)],
        "unrelated_file": [value(3, 1), value(2, 9)], "restore": [value(3, 1), value(2, 9)],
    }[name]


def label_check(cases):
    mismatches = []
    for case in cases:
        for (chain, label), computed in zip(case.expected, _arithmetic(case.name), strict=True):
            if type(label) != type(computed) or label != computed:
                mismatches.append(dict(name=case.name, extension=case.extension, chain=chain,
                                       label=label, computed=computed))
    return mismatches


def _updates(cases):
    from jstring import Inspector

    results = []
    for ext in CROSS_FILE:
        base = view = None
        saved = []
        for case in cases:
            if case.extension != ext or case.name not in VERSIONS:
                continue
            view = Inspector(case.sources) if view is None else view.updated(case.sources)
            base = view if base is None else base
            actual = view.at(*case.seed, facts="contexts")
            fresh = Inspector(case.sources).at(*case.seed, facts="contexts")
            single = base.updated(case.sources).at(*case.seed, facts="contexts")
            report = actual["facts"]["contexts"]
            complete, proofs, _ = _proofs(report, case.seed)
            stable = all(v.at(*s, facts="contexts") == a for v, s, a in saved)
            results.append(dict(lang=ext, variant=case.name, independent=actual == fresh,
                                stable=stable, oneChange=single == fresh, reasons=report["reasons"],
                                precise=proofs == _reference(case) and complete == (not case.boundary)))
            saved.append((view, case.seed, deepcopy(actual)))
    return results


def _group(name):
    if name == "shared_argument":
        return "quarantine"
    return name if name in {"depth_budget", "width_budget"} else "ordinary"


def audit(cases, scores):
    """Split archived raw scores without relabelling a single chain."""
    raw = scores["primary"]
    if raw["sha256"] != CORPUS_HASH or raw["fact"] != "contexts":
        raise ValueError("different benchmark")
    groups = defaultdict(Counter)
    all_chains = Counter()
    for c, row in zip(cases, raw["queries"], strict=True):
        identity = dict(name=c.name, extension=c.extension, boundary=c.boundary, seed=c.seed,
                        expected=list(_reference(c).items()), uncertain=c.uncertain, unrelated=c.unrelated)
        if json.loads(json.dumps(identity)) != {k: row[k] for k in identity}:
            raise ValueError("mismatched control or label")

        def chain(sites):
            return tuple(Site(*site) for site in sites)

        proofs = {chain(key): None if v is None else tuple(v) for key, v in row["proofs"]}
        partial = {chain(key) for key in row["partial"]}
        part = chain_score(c, proofs, partial)
        all_chains.update(part)
        counts = groups[_group(c.name)]
        counts.update(part)
        counts.update(snapshots=1, errors=int(bool(row["error"])), open=int(bool(c.boundary)),
                      openClaimedComplete=int(bool(c.boundary) and row["complete"]),
                      exactClosed=int(not c.boundary and row["complete"] and proofs == _reference(c)),
                      incomplete=int(not row["complete"] and not row["error"]))
    if all_chains != Counter(raw["total"]["chains"]):
        raise ValueError("archived scores do not match raw chain evidence")

    updates = scores["updates"]
    if [(row["lang"], row["variant"]) for row in updates] != [
            (ext, variant) for ext in CROSS_FILE for variant in VERSIONS]:
        raise ValueError("missing or reordered snapshot checks")
    checks = ("independent", "oneChange", "stable", "precise")
    return dict(raw=raw["total"], groups=groups, labelMismatches=label_check(cases),
                updates=len(updates), updateFailures={k: sum(row[k] is not True for row in updates)
                                                      for k in checks})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", action="store_true")
    mode.add_argument("--check-labels", action="store_true")
    mode.add_argument("--audit", type=Path)
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args()
    cases = corpus()
    document = inventory(cases)
    if args.inventory:
        print(document, end="")
        return
    if args.check_labels:
        output = label_check(cases)
    elif args.audit:
        output = audit(cases, json.loads(args.audit.read_bytes()))
    else:
        output = dict(primary=evaluate("contexts", cases), updates=_updates(cases))
    print(json.dumps(output, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
