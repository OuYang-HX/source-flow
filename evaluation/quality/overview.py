"""按语法和主要证据需求查看已发表练习，列出尚无事实或计分的候选编号。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json

from evaluation.cwe import inventory
from jstring.languages import canonical
from . import catalog, layers

ORDER = ("juliet", "fact", "pair", "open", "outside")
CANDIDATES = ("pair", "mixed", "open")


def _codes(cells):
    statuses = defaultdict(set)
    for cell in cells:
        statuses[cell["cwe"]].add(cell["status"])
    return {number: "mixed" if group == {"open", "outside"} else min(group, key=ORDER.index)
            for number, group in statuses.items()}


def _counts(cells):
    return dict(codes=Counter(_codes(cells).values()),
                cells=Counter(c["status"] for c in cells),
                explicitlyNamed=Counter(c["status"] for c in cells if c["explicitlyNamed"]))


def _groups(cells, field):
    groups = defaultdict(list)
    for cell in cells:
        groups[cell[field]].append(cell)
    return {name: _counts(groups[name]) for name in sorted(groups)}


def summarize(cells, language=None, primary=None, named_only=False, without_fact=False):
    unique = {}
    for cell in cells:
        if language and cell["language"] != language:
            continue
        if primary and cell["primaryEvidence"] != primary:
            continue
        if named_only and not cell["explicitlyNamed"]:
            continue
        key = cell["cwe"], cell["language"]
        if key not in unique or ORDER.index(cell["status"]) < ORDER.index(unique[key]["status"]):
            unique[key] = cell

    selected = list(unique.values())
    codes = _codes(selected)
    candidates = {status: sorted(n for n, value in codes.items() if value == status)
                  for status in CANDIDATES}
    if without_fact:
        selected = [c for c in selected if codes[c["cwe"]] in CANDIDATES]
    return dict(filters=dict(language=language, primaryEvidence=primary, namedOnly=named_only,
                             withoutFact=without_fact),
                total=_counts(selected), byLanguage=_groups(selected, "language"),
                byPrimaryEvidence=_groups(selected, "primaryEvidence"), candidates=candidates)


def markdown(data, limit):
    scope = data["filters"]
    title = [scope["language"] or "全部语法", scope["primaryEvidence"] or "全部需求"]
    if scope["namedOnly"]:
        title.append("仅明确点名")
    if scope["withoutFact"]:
        title.append("仅候选编号")
    lines = ["# 教学证据概览 · " + " / ".join(title), "",
             "各列依次为 **计分 / 事实 / 语法对照 / 纯未验证 / 全部范围外**，编号末尾另列 **未验证与范围外混合**。",
             "", "| 分组 | 编号 | 格子 | 明确点名的格子 |", "|---|---:|---:|---:|"]

    def row(name, group):
        values = []
        for key in ("codes", "cells", "explicitlyNamed"):
            order = ORDER + ("mixed",) if key == "codes" else ORDER
            values.append(" / ".join(str(group[key].get(status, 0)) for status in order))
        lines.append("| " + " | ".join([name, *values]) + " |")

    row("合计", data["total"])
    for name, group in data["byLanguage"].items():
        row(name, group)
    for name, group in data["byPrimaryEvidence"].items():
        row(f"{name} · {inventory.EVIDENCE[name]}", group)
    lines.extend(["", "## 所选范围内尚无事实或计分的候选编号", ""])
    for status, label in zip(CANDIDATES, ("仅语法对照", "未验证与范围外混合", "纯未验证")):
        numbers = data["candidates"][status]
        sample = "、".join(f"CWE-{n}" for n in numbers[:limit])
        if limit and len(numbers) > limit:
            sample += "…"
        lines.append(f"- {label}（{len(numbers)}）{sample}")
    return "\n".join(lines)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--language", type=canonical, choices=catalog.GRAMMARS)
    cli.add_argument("--primary-evidence", choices=inventory.EVIDENCE)
    cli.add_argument("--named-only", action="store_true", help="只看明确点名的格子")
    cli.add_argument("--without-fact", action="store_true", help="仅保留候选编号的格子")
    cli.add_argument("--limit", type=int, default=8, help="Markdown 每类最多展示的编号数")
    cli.add_argument("--json", action="store_true", help="输出含全部候选编号的 JSON")
    args = cli.parse_args(argv)
    if args.limit < 0:
        cli.error("--limit 不能为负数")
    try:
        cells, baseline = layers.assemble()
        data = summarize(cells, args.language, args.primary_evidence, args.named_only, args.without_fact)
        data["version"] = baseline["version"]
    except (KeyError, ValueError, OSError) as exc:
        cli.error(str(exc))
    print(json.dumps(data, ensure_ascii=False, separators=(",", ":")) if args.json else markdown(data, args.limit))


if __name__ == "__main__":
    main()
