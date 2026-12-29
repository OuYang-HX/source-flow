"""Account for each CWE exactly once, keeping syntax checks separate from Juliet grades."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from . import matrix, probe, syntax_checks, taxonomy

ROOT = Path(__file__).parent
# SARD #111 uses this historical grouping as a label. It has no Weakness row.
JULIET_GROUPS = {398: 137}
# This is an engineering assessment, independent of MITRE's detection-method tags.
EVIDENCE = {
    "syntax": "局部声明、语句或可计数的结构",
    "value": "数值、长度或区间",
    "flow": "跨语句来源与传播",
    "control": "路径、分支、异常与控制流",
    "types": "类型、符号或别名",
    "lifetime": "所有权或资源生存期",
    "concurrency": "时序、共享状态与并发",
    "config": "配置、依赖、构建或部署",
    "policy": "业务规则、信任边界或权限契约",
    "runtime": "运行环境、平台行为或实测数据",
    "hardware": "硬件实现与电路",
    "design": "架构或开发过程",
    "decompose": "先细分抽象概念或复合条件",
    "unknown": "尚缺判断依据",
    "retired": "保留历史编号，不计入现行覆盖",
}


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _check(key not in result, f"duplicate key {key}")
        result[key] = value
    return result


def scope(folder=ROOT / "scope"):
    groups = {}
    for part in sorted(folder.glob("[0-9]*.json")):
        routes = json.loads(part.read_bytes(), object_pairs_hook=_unique)
        for kind, ids in routes.items():
            _check(kind in EVIDENCE and kind != "retired", f"unexpected evidence group {kind}")
            _check(isinstance(ids, list) and all(type(n) is int and n > 0 for n in ids)
                   and sorted(ids) == ids, f"invalid IDs in {part.name} {kind}")
            for number in ids:
                _check(number not in groups, f"duplicate assessment for CWE-{number}")
                groups[number] = kind
    return groups


def juliet():
    results = ROOT / "results"
    report = json.loads((results / "summary.json").read_bytes())
    with (results / "coverage.csv").open(encoding="utf-8", newline="") as fh:
        cases = _unique((int(row["cwe"]), int(row["cases"])) for row in csv.DictReader(fh))
    ids = defaultdict(list)
    for tag, number in sorted(probe.CATEGORIES.items()):
        ids[number].append(tag)
    _check(sorted(ids) == report["modeled"] and set(ids) <= cases.keys(), "Juliet classification mismatch")
    _check(sha256(probe.rule_text().encode()).hexdigest() == report["ruleSha256"], "Juliet rules changed")
    _check(len(cases) == report["dataset"]["cwes"]
           and sum(cases.values()) == report["dataset"]["manifest_testcases"], "incomplete Juliet rows")
    for n, expected in JULIET_GROUPS.items():
        _check(cases.pop(n, None) == expected, "unexpected Juliet grouping")
    return cases, dict(ids)


def classify(entries, groups, pairs, cases, graded):
    """Do not inherit coverage across ancestors, siblings or co-occurring matches."""
    active = {n for n, entry in entries.items() if entry.status != "Deprecated"}
    _check(active == set(groups), f"incomplete scope, differing IDs: {sorted(active ^ set(groups))}")
    _check(set(graded) <= active and set(cases) <= entries.keys(), "unregistered Juliet ID")
    signals = defaultdict(list)
    for pair in pairs.values():
        _check(pair.cwe in active, f"unknown or deprecated CWE-{pair.cwe}")
        signals[pair.cwe].append(pair.id)
    for n, entry in sorted(entries.items()):
        kind = groups.get(n, "retired")
        _check(kind in EVIDENCE and (kind == "retired") == (n not in active), "invalid evidence group")
        if n in active and entry.abstraction in {"Compound", "Pillar"}:
            _check(kind == "decompose", f"expected decomposition of CWE-{n}")
        level = ("retired" if n not in active else "scored" if n in graded
                 else "syntax" if n in signals else "open")
        yield {
            "cwe": n, "coverage": level, "primaryEvidence": kind,
            "syntaxPairs": "|".join(sorted(signals[n])), "scoringRules": "|".join(graded.get(n, ())),
            "languageIndependent": int(entry.language_independent),
            "projectLanguagesNamed": "|".join(matrix.named_languages(entry)),
            "julietCases": cases.get(n, ""), "softwareView": int(entry.software),
            "hardwareView": int(entry.hardware), "staticMethod": int(entry.static_analysis),
            "binaryMethod": int(entry.binary_static_analysis),
            "definition": f"https://cwe.mitre.org/data/definitions/{n}.html",
        }


def describe(rows, pairs, verification, entries):
    levels = Counter(row["coverage"] for row in rows)
    active = len(rows) - levels["retired"]
    return {
        "schema": 1, "source": taxonomy.CATALOG_URL, "catalogVersion": taxonomy.CATALOG_VERSION,
        "catalogSha256": taxonomy.CATALOG_SHA256, "records": len(rows), "active": active,
        "byCoverage": dict(levels), "primaryEvidence": dict(Counter(r["primaryEvidence"] for r in rows)),
        "julietGroups": {str(k): v for k, v in JULIET_GROUPS.items()},
        "byLanguage": dict(Counter(p.language for p in pairs.values())),
        "syntaxCWEs": sorted({p.cwe for p in pairs.values()}),
        "scoredCWEs": [r["cwe"] for r in rows if r["scoringRules"]],
        "matrix": matrix.stats(list(matrix.cells(rows, pairs)), entries),
        "scopeDigest": sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "verification": verification,
    }


def build(path: Path, ast_grep: str, bundles=None):
    entries = taxonomy.load_catalog(path)
    pairs, rules = bundles or syntax_checks.load_pairs()
    rows = list(classify(entries, scope(), pairs, *juliet()))
    verification = syntax_checks.verify(ast_grep, pairs, rules)
    windows = syntax_checks.verify(ast_grep, syntax_checks.crlf_pairs(pairs), rules)
    for field in ("nodeKinds", "incompleteFacts", "sameCweNegativeHits"):
        _check(windows[field] == verification[field], f"CRLF replay changed {field}")
    verification["crlfUtf8"] = {key: windows[key] for key in ("sha256", "pairs", "otherRuleHits")}
    return rows, describe(rows, pairs, verification, entries)


def write(rows, result, out: Path, bundles=None):
    pairs, rules = bundles or syntax_checks.load_pairs()
    _check(syntax_checks.fingerprint(pairs, rules) == result["verification"]["sha256"],
           "refusing to publish an unverified rule bundle")
    digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    _check(digest == result["scopeDigest"], "assessment rows changed after verification")
    out.mkdir(exist_ok=True, parents=True)
    with (out / "inventory.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    text = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    (out / "inventory.json").write_bytes(text.encode())
    matrix.export(out, rows, pairs, rules, result["verification"])
    # Java's original six grades use a separate rule pack, with two transport
    # probes. Preserve it byte-for-byte instead of mixing protocols in java.yml.
    (out / "juliet-java.yml").write_bytes(probe.rule_text().encode())


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--catalog", type=Path, default=os.environ.get("CWE_CATALOG_ZIP"))
    cli.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if not args.catalog:
        cli.error(f"provide --catalog with the local archive from {taxonomy.CATALOG_URL}")
    try:
        bundles = syntax_checks.load_pairs()
        rows, result = build(args.catalog, args.ast_grep, bundles)
        write(rows, result, args.out, bundles)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        cli.error(str(error))
    print(json.dumps({k: result[k] for k in ("records", "active", "byCoverage", "byLanguage", "scopeDigest")},
                     sort_keys=True))


if __name__ == "__main__":
    main()
