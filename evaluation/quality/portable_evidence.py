"""Count distinct selections with two-sided, predeclared source requirements."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import (advanced_evidence, contextual_evidence, evidence, lexical_evidence, portable,
               structural_evidence)
from .replay import _check, _json

CONTRACTS = {
    **lexical_evidence.CONTRACTS,
    683: "argument-origins-permuted-against-ordered-parameters",
    688: "different-or-duplicated-origin-against-parameter-specification",
}


class _Selections:
    def __init__(self):
        self.counts = defaultdict(Counter)
        self.seen = set()
        self.excluded = Counter()

    def record(self, code, site, expected, observed):
        key = tuple(site)
        _check(key not in self.seen, "duplicate portable observation")
        self.seen.add(key)
        contextual_evidence._record(self.counts, code, site[0], expected, observed)

    def text(self, frozen, packet, score):
        inputs, labels = frozen
        _check(portable.portable_text.score(labels, packet) == score, "inconsistent text grades")
        for x, label, answer, grade in zip(inputs, labels, packet["rows"], score["rows"], strict=True):
            _check(grade["outcome"] in {"matched", "protected", "unknown", "unavailable"},
                   "incorrect text response")
            if label["family"] not in {"measure", "ucn"}:
                self.excluded["text/" + label["family"]] += 1
                continue
            if x["required"] != "unicode-scalars":
                self.excluded["text/alternate-unit"] += 1
                continue
            want = label["expected"]["comparison"]
            _check(x["policy"] == "bound" and want["unit"] == x["required"] and
                   want["status"] in {"different-count", "equal-count"}, "unknown text policy")
            actual = None
            if grade["outcome"] == "matched":
                observed = answer["answer"]
                actual = observed["count"] != observed["comparison"]["count"]
                _check(actual == (observed["comparison"]["status"] == "different-count"),
                       "inconsistent count comparison")
            self.record(135, (x["file"], x["source"], *x["span"]), want["status"] == "different-count", actual)

    def extensions(self, rows, packet, assessed):
        module = portable.portable_extensions
        _check(packet["oracleSha256"] == module._digest(rows) and
               packet["predictionSha256"] == module._digest(packet["answers"]),
               "changed extension predictions or oracle")
        for x, answer, observed in zip(rows, packet["answers"], assessed, strict=True):
            fact = answer["fact"]
            expected = x["labels"]
            if fact["complete"]:
                _check(expected and all(type(fact[k]) is type(v) and fact[k] == v for k, v in expected.items()),
                       "incorrect widening observation")
            if not expected:
                self.excluded["extensions/control"] += 1
                _check(observed == [None, None] and answer["effects"] == ["unknown", "unknown"],
                       "unresolved widening has a comparison")
                continue
            for contract, policy, effect in zip(x["contracts"], observed, answer["effects"], strict=True):
                required = contract["required"]
                actual = lexical_evidence._effect(fact, required)
                _check((effect, policy) == (("unknown", None) if actual is None else
                       (actual, dict(required=required, effect=actual))), "comparison differs from facts")
                wanted = contract["effect"]
                _check(actual in {None, wanted}, "comparison differs from witnesses")
                if expected["extension"] == required:
                    _check(wanted == "same-mode", "bad mode control")
                    continue
                if wanted == "some-different":
                    self.excluded["extensions/mixed"] += 1
                    continue
                _check(wanted in {"same-bits", "all-different"}, "invalid extension comparison")
                self.record(194 if required == "zero" else 192, x["query"], wanted == "all-different",
                            None if actual is None else actual == "all-different")

    def origins(self, rows, packet):
        for case, answer in zip(rows, packet["rows"], strict=True):
            _check(case["key"] == answer["key"] and case["group"] == answer["group"], "changed call")
            for name in ("plain", "contract"):
                grade, _ = portable.argument_origins.score(case, answer[name], name == "contract")
                _check(grade == answer[name+"Grade"] and grade in {"matched", "partial", "abstained", "missed"},
                       "unverified call details")
            category = {"order": 683, "order-c": 683, "variable-c": 688}.get(case["group"])
            if category is None:
                self.excluded["call/" + case["group"]] += 1
                continue
            pos = case["call"]["byteOffset"]
            positive = {"permuted"} if category == 683 else {"duplicate", "different"}
            observed = answer["contract"]["verdict"]
            _check(case["verdict"] in positive | {"matched"} and observed in {case["verdict"], "unknown"},
                   "wrong call contract")
            self.record(category, (case["file"], case["source"], pos["start"], pos["end"]),
                        case["verdict"] in positive, None if observed == "unknown" else observed in positive)


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    locks, first = portable.manifest()
    _check(summary["protocol"] == portable.PROTOCOL and summary["history"] == portable.ORIGINAL
           and summary["originalEngine"] == first["engine"], "portable protocol mismatch")

    def read(key):
        return json.loads(evidence._file(folder, summary, key + ".json"))

    facts = _Selections()
    for key, lock in locks.items():
        examples = portable.selected(key, lock)
        packet = read(key)
        if key == "portable_text":
            facts.text(examples, packet, read(key+"-score"))
        elif key == "portable_extensions":
            facts.extensions(examples, packet, read(key+"-assessed"))
        else:
            facts.origins(examples, packet)
    _check(len(facts.seen) + sum(facts.excluded.values()) == summary["sites"] ==
           sum(lock["sites"] for lock in locks.values()), "lost portable selections")
    rows, details = [], {}
    for (code, lang), stats in sorted(facts.counts.items()):
        details.setdefault(code, {})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=lang, contract=CONTRACTS[code],
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=details, excluded=facts.excluded, distinctSelections=len(facts.seen))


def project(first, advanced, contextual, lexical, structural, current):
    folders = first, advanced, contextual, lexical, structural, current
    _check(len({json.loads((d/"summary.json").read_bytes())["engineSha256"] for d in folders}) == 1,
           "mismatched engine digests")
    previous, before = structural_evidence.project(*folders[:-1])
    extra, details = extend(current)
    rows = sorted(previous + extra, key=lambda r: (r["cwe"], r["language"]))
    return rows, dict(coverage=evidence.coverage(rows), previous=before["coverage"],
                      additionalCells=len(extra), **details)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "advanced", "contextual", "lexical", "structural", "current"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows, report = project(args.first, args.advanced, args.contextual, args.lexical, args.structural, args.current)
    advanced_evidence.save(rows, args.out)
    print(_json(report).decode().strip())
