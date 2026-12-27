"""Check hand-labeled UI strings against a source snapshot. Never rewrite labels."""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from jstring import Evaluator
from jstring.records import _records, _span, _unique_keys
from jstring.languages import canonical

DEFAULT = Path(__file__).resolve().parent / "evaluation" / "manifest.json"
Span = tuple[str, int, int]


@dataclass
class Counts:
    total: int = 0
    kind_matches: int = 0
    exact: int = 0
    constant: int = 0
    finite: int = 0
    unknown: int = 0
    wrong_constant: int = 0
    missing: int = 0
    unexpected: int = 0

    def report(self):
        matched = self.total - self.missing
        return dict(asdict(self), exact_rate=self.exact / self.total if self.total else None,
                    unknown_rate=self.unknown / matched if matched else None)


class Invalid(ValueError):
    """Only fixed error messages may be included in the JSON report."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def _source_path(root: Path, name: str) -> Path:
    require(isinstance(name, str) and name and not Path(name).anchor, "invalid relative path")
    path = (root / name).resolve()
    require(path.is_relative_to(root) and path.is_file(), "missing or out-of-root file")
    return path


def _gold(labels, ev) -> dict[Span, frozenset[str]]:
    require(isinstance(labels, dict) and labels, "expected labels required")
    gold = {}
    for key, values in labels.items():
        match = re.fullmatch(r"(.+)@([0-9]+):([0-9]+)", key)
        require(match, "invalid label key")
        file, left, right = match.groups()
        span = file, int(left), int(right)
        require(span not in gold and ev.has_exact_node(*span), "invalid or repeated label span")
        if values is None:
            values = []
        else:
            require(isinstance(values, list) and values and all(isinstance(v, str) for v in values)
                    and len(set(values)) == len(values), "expected null or unique strings")
            for value in values:
                value.encode("utf-8")
        gold[span] = frozenset(values)
    return gold


def _captures(path, capture, sources, ev) -> set[Span]:
    require(isinstance(capture, str) and capture.strip(), "missing capture name")
    found = set()
    with path.open(encoding="utf-8") as stream:
        for row in _records(stream):
            require(isinstance(row, dict), "invalid record")
            file = row.get("file")
            require(isinstance(file, str) and file in sources, "undeclared source")
            if "language" in row:
                require(canonical(row["language"]) == ev.language_of(file), "language mismatch")
            hit = _span(row, sources[file])
            var = row["metaVariables"]["single"][capture]
            expr = _span(var, sources[file])
            require(hit and expr and hit[0] <= expr[0] < expr[1] <= hit[1], "invalid or stale record")
            key = (file, *expr)
            require(key not in found and ev.has_exact_node(*key), "invalid or repeated capture")
            found.add(key)
    return found


def evaluate(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    require(isinstance(manifest, dict) and manifest.keys() <= {"root", "suites"}, "invalid manifest")
    base = manifest.get("root", ".")
    require(isinstance(base, str) and base and not Path(base).anchor, "invalid root")
    root = (path.resolve().parent / base).resolve()
    suites = manifest.get("suites")
    require(isinstance(suites, list) and suites, "empty or invalid suites")
    overall = Counts()
    by_language = defaultdict(Counts)
    issues = []
    for index, suite in enumerate(suites, 1):
        require(isinstance(suite, dict) and suite.keys() in (
            {"sources", "expected"}, {"sources", "expected", "matches", "capture"}), "invalid suite")
        names = suite["sources"]
        require(isinstance(names, list) and names, "sources required")
        paths = [_source_path(root, name) for name in names]
        require(len(set(paths)) == len(paths), "repeated source")
        sources = {name: p.read_bytes() for name, p in zip(names, paths, strict=True)}
        ev = Evaluator(sources)
        require(not any(ev.source_error(file) for file in sources), "invalid source or unavailable parser")
        gold = _gold(suite["expected"], ev)
        present = (_captures(_source_path(root, suite["matches"]), suite["capture"], sources, ev)
                   if "matches" in suite else set(gold))
        # Retain manifest order for stable issue numbers even if ast-grep changes record order.
        groups = defaultdict(list)
        for span in sorted(present - gold.keys()):
            by_language[ev.language_of(span[0])].unexpected += 1
            overall.unexpected += 1
            issues.append({"suite": index, "issue": "unexpected"})
        for ordinal, span in enumerate(gold, 1):
            file, start, end = span
            counts = by_language[ev.language_of(file)]
            overall.total += 1
            counts.total += 1
            if span not in present:
                overall.missing += 1
                counts.missing += 1
                issues.append({"suite": index, "case": ordinal, "issue": "missing"})
            else:
                groups[file].append((ordinal, (start, end, None), gold[span]))
        for file, cases in groups.items():
            results = ev.at_many(file, [case[1] for case in cases])
            for (ordinal, _, expected), result in zip(cases, results, strict=True):
                kind = "unknown" if not expected else "constant" if len(expected) == 1 else "finite"
                same_kind = result.kind == kind
                exact = same_kind and frozenset(result.values) == expected
                for counts in (overall, by_language[ev.language_of(file)]):
                    counts.kind_matches += same_kind
                    counts.exact += exact
                    counts.constant += result.kind == "constant"
                    counts.finite += result.kind == "finite"
                    counts.unknown += result.kind == "unknown"
                    counts.wrong_constant += result.kind == "constant" and not exact
                if not exact:
                    issues.append({"suite": index, "case": ordinal,
                                   "issue": "value_set" if same_kind else "kind",
                                   "expected_kind": kind, "actual_kind": result.kind})
    return {"ok": not issues, "overall": overall.report(),
            "by_language": {k: c.report() for k, c in sorted(by_language.items())}, "issues": issues}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    try:
        report = evaluate(args.manifest)
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        # Do not echo exception strings containing filenames, text or label values.
        print(json.dumps({"ok": False, "error": str(exc) if isinstance(exc, Invalid) else "invalid input"}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
