"""Frozen v1 UI module graphs. Never execute, import or build the generated inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from itertools import permutations
from time import perf_counter_ns

from jstring import Inspector

NAMES = ("Badge", "Layout", "Palette")
PAIRS = tuple(permutations(range(3), 2))
EXTENSIONS = {"python": "py", "javascript": "js", "typescript": "ts", "java": "java"}
# Ordered pairs 01, 02, 10, 12, 20, 21. These are labels, independent of analysis.
CONTRACTS = {
    "horizontal": ((0, 1, 2), ("adjacent", "skips", "upward", "adjacent", "upward", "upward")),
    "peers": ((1, 1, 1), ("same",) * 6),
    "vertical": ((0, 1, "utility"), ("adjacent", "utility", "upward", "utility", "utility", "utility")),
    "partial": ((0, 1), ("adjacent", "unknown", "upward", "unknown", "unknown", "unknown")),
}


def module(language, name, peers):
    calls = [f"{p}.tint()" for p in peers]
    ext = EXTENSIONS[language]
    if language == "python":
        imports = "".join(f"import {p}\n" for p in peers)
        leaf = "def tint():\n    return 1"
        body = "".join(f"    {c}\n" for c in calls)
        source = f"{imports}{leaf}\n\ndef paint():\n{body}    return 0\n"
        return name + ".py", source, leaf
    body = "".join(f"    {c};\n" for c in calls)
    if language == "java":
        package = "widgets." + name.lower()
        imports = "".join(f"import widgets.{p.lower()}.{p};\n" for p in peers)
        leaf = "public static int tint() { return 1; }"
        source = (f"package {package};\n{imports}public final class {name} {{\n  {leaf}\n"
                  f"  public static void paint() {{\n{body}  }}\n}}\n")
        return f"widgets/{name.lower()}/{name}.java", source, leaf
    suffix = ".js" if language == "javascript" else ""
    imports = "".join(f"import * as {p} from './{p}{suffix}';\n" for p in peers)
    leaf = "function tint() { return 1; }"
    source = f"{imports}export {leaf}\nexport function paint() {{\n{body}}}\n"
    return f"{name}.{ext}", source, leaf


def fixtures(language):
    for mask in range(1 << len(PAIRS)):
        edges = [pair for k, pair in enumerate(PAIRS) if mask & (1 << k)]
        modules = [module(language, name, [NAMES[j] for src, j in edges if src == i])
                   for i, name in enumerate(NAMES)]
        yield edges, modules


def closure(edges):
    """Warshall reachability on the original labels, including zero-length paths."""
    reach = [[i == j or (i, j) in edges for j in range(3)] for i in range(3)]
    for k in range(3):
        for i in range(3):
            for j in range(3):
                reach[i][j] |= reach[i][k] and reach[k][j]
    return [{j for j in range(3) if reach[i][j] and reach[j][i]} for i in range(3)]


def span(source, text):
    # Generated fixtures are ASCII and each expected substring occurs once.
    assert source.count(text) == 1
    start = source.index(text)
    return source.count("\n", 0, start) + 1, start, start + len(text)


def location(record):
    at = record["byteOffset"]
    return record["line"], at["start"], at["end"]


def observe(view, queries, key):
    output = []
    for file, line, column in queries:
        try:
            output.append(view.at_position(file, line, column, facts=key)["facts"][key])
        except Exception as exc:
            output.append({"error": type(exc).__name__})
    return output


def compare(records, expected, *, syntax):
    found = Counter()
    for file, fact in records.items():
        for site in fact.get("sites" if syntax else "outgoing", ()):
            for dest in site["candidates"] if syntax else (site["target"],):
                if dest["file"] != file:
                    found[file, location(site), dest["file"], location(dest)] += 1
    return dict(candidates=found.total(), correct=(found & expected).total(),
                extra=(found - expected).total(), missing=(expected - found).total()), found


def evaluate(language, *, baseline):
    digest = hashlib.sha256()
    digest.update(json.dumps(CONTRACTS, sort_keys=True).encode())
    counts, syntax, resolved = Counter(), Counter(), Counter()
    layers = {key: Counter() for key in CONTRACTS}
    cold = warm = 0
    if not baseline:
        from jstring.dependencies import check_layers

    for edges, modules in fixtures(language):
        counts["graphs"] += 1
        digest.update(json.dumps((edges, modules)).encode())
        sources = {f: s for f, s, _ in modules}
        names = list(sources)
        queries = []
        for f, s in sources.items():
            line, start, _ = span(s, "paint")
            queries.append((f, line, start - s.rfind("\n", 0, start)))
        expected = Counter((names[i], span(modules[i][1], NAMES[j] + ".tint()"),
                            names[j], span(*modules[j][1:])) for i, j in edges)
        counts["files"] += len(names)
        counts["edges"] += len(edges)
        control = observe(Inspector(sources), queries, "calls")
        counts["syntaxUnknown"] += sum(not f.get("complete") for f in control)
        syntax.update(compare(dict(zip(names, control)), expected, syntax=True)[0])
        if baseline:
            continue
        view = Inspector(sources)
        start = perf_counter_ns()
        result = observe(view, queries, "dependencies")
        middle = perf_counter_ns()
        repeat = observe(view, queries, "dependencies")
        end = perf_counter_ns()
        cold += middle - start
        warm += end - middle
        facts = dict(zip(names, result))
        diff, found = compare(facts, expected, syntax=False)
        resolved.update(diff)
        good = result == repeat and expected == found
        counts["differentRepeats"] += result != repeat
        for file, component in zip(names, closure(edges), strict=True):
            expected_members = sorted(names[i] for i in component)
            label = "positive" if len(component) > 1 else "negative"
            fact = facts[file]
            counts[label] += 1
            if "error" in fact:
                outcome = "error"
            elif not fact.get("subgraphComplete") or fact.get("cyclic") is None:
                outcome = "unknown"
            elif fact["cyclic"] is (len(component) > 1) and fact.get("component") == expected_members:
                outcome = "correct"
            else:
                outcome = "wrong"
            counts[label + "_" + outcome] += 1
            good &= outcome == "correct"
        for key, (levels, labels) in CONTRACTS.items():
            contract = dict(zip(names, levels))
            for edge in expected:
                source, _, target, _ = edge
                label = labels[PAIRS.index((names.index(source), names.index(target)))]
                value = check_layers(source, target, contract) if found[edge] == 1 else "missing"
                layers[key][label] += 1
                if value != label:
                    layers[key]["mismatch"] += 1
                    good = False
        counts["exactGraphs"] += good
    report = dict(sha256=digest.hexdigest(), counts=counts, syntax=syntax)
    if not baseline:
        report.update(resolved=resolved, contracts=layers, coldMs=cold / 1e6, warmMs=warm / 1e6)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help="only the original calls fact")
    args = parser.parse_args()
    rows = {lang: evaluate(lang, baseline=args.baseline) for lang in EXTENSIONS}
    print(json.dumps(rows, indent=2, sort_keys=True))
    for row in rows.values():
        data = row["counts"]
        if ((data["graphs"], data["files"], data["edges"]) != (64, 192, 192)
                or data["syntaxUnknown"] or row["syntax"]["missing"]
                or (not args.baseline and data["exactGraphs"] != 64)):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
