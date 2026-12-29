"""Project distinct, two-sided source facts. Never treat controls as negatives."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import advanced_evidence, contextual_evidence, evidence, lexical_evidence, structural
from .replay import _check, _json

CONTRACTS = {
    198: "explicit-byte-order-different-integer",
    477: "called-declaration-directly-deprecated",
    495: "primitive-array-field-returned-without-independent-copy",
    496: "primitive-array-parameter-stored-without-independent-copy",
    589: "declaration-unavailable-on-requested-version",
    1023: "required-record-component-missing",
    1025: "complete-record-comparison-wrong-pairing",
    1050: "loop-enclosed-call-unit-cost-budget",
    1070: "default-serial-fields-unsupported-member",
    1089: "explicit-index-limit-at-declared-population",
    1097: "persistent-class-missing-direct-comparison-declaration",
    1102: "integer-result-differs-under-given-data-models",
    1120: "structural-path-count-exceeds-four",
    1164: "discarded-side-effect-free-expression",
    1177: "resolved-declaration-in-explicit-prohibition-list",
    1235: "implicit-wrapper-conversion-in-designated-zero-budget-method",
    1389: "decimal-instead-of-requested-radix-different-integer",
}
_STATUS = {
    "serial_fields": (1070, "nonserializable-member", "supported-members"),
    "comparison_methods": (1097, "missing-declaration", "both-declared"),
    "discarded": (1164, "discarded", "returned"),
    "sql_indexes": (1089, "over-limit", "within-limit"),
}
_API = {"deprecation": (477, "marked"), "availability": (589, "unavailable"),
        "prohibition": (1177, "prohibited")}


class _Facts:
    def __init__(self):
        self.counts = defaultdict(Counter)
        self.seen = set()
        self.excluded = Counter()
        self.shared = 0

    def record(self, code, site, expected, actual):
        file, source, start, end = site
        # One position per question. Preserve the first eligible contract
        # in the frozen order, regardless of successful prediction or polarity.
        key = code, file, source, start, end
        if key in self.seen:
            self.excluded[f"{code}/repeated"] += 1
            return
        self.seen.add(key)
        contextual_evidence._record(self.counts, code, file, expected, actual)

    def status(self, key, m, frozen, packet):
        inputs, labels = frozen
        grades = m.score(labels, packet)["rows"]
        for x, y, r, g in zip(inputs, labels, packet["rows"], grades, strict=True):
            state = g.get("outcome", g.get("result"))
            _check(state in {"matched", "protected", "unavailable", "unresolved"},
                   "incorrect directional observation in " + key)
            label = y["expected"]
            if label is None:
                self.excluded[key + "/" + state] += 1
                continue
            site = (x["file"], x["source"], *x["span"])
            field = "comparison" if key == "sql_indexes" else "status"
            wanted = label.get(field)
            answer = r.get("answer", {}).get(field)
            if key == "record_comparison":
                positive = ((1023, "missing-components"), (1025, "wrong-pairing"))
                _check(wanted in {"missing-components", "wrong-pairing", "all-components"},
                       "unknown record outcome")
                self.shared += int(wanted == "all-components")
                for code, flag in positive:
                    if wanted in {flag, "all-components"}:
                        self.record(code, site, wanted == flag, None if answer is None else answer == flag)
                continue
            code, flag, control = _STATUS[key]
            if key == "sql_indexes" and wanted in (None, "below-size"):
                self.excluded[key + "/" + (wanted or "no-cap")] += 1
                continue
            _check(wanted in (flag, control), "unexpected status")
            self.record(code, site, wanted == flag, None if answer is None else answer == flag)

    def measures(self, key, rows, packet, selected, contract):
        for x, answer, observation in zip(rows, packet["answers"], selected, strict=True):
            site = x["query"]
            if key in {"path_counts", "boxing"}:
                metric = "values" if key == "path_counts" else "sites"
                _check(x["labels"] == answer[metric] and answer["checks"] == [v for _, v in x["limits"]],
                       "changed count or comparison")
                if x["labels"] is None:
                    self.excluded[key + "/unknown"] += 1
                    continue
                count = int(x["labels"]["count"]) if key == "path_counts" else len(x["labels"])
                exceeds = count > contract["maximum"]
                _check(observation == ("over-limit" if exceeds else "within-limit"),
                       "wrong cap comparison")
                self.record(1120 if key == "path_counts" else 1235, site, exceeds, observation == "over-limit")
                continue
            _check(answer["checks"] == x["checks"], "incorrect interpretation or comparison")
            if key == "number_formats":
                _check(answer["labels"] == x["labels"], "changed format observation")
                if not x["checks"] or x["labels"]["status"] != "value" or x["checks"][0][1] != "value":
                    self.excluded[key + "/no-pair"] += 1
                    continue
                required, _, alternative, expected = x["checks"][0]
                if x["family"] == "radix" and (x["labels"]["format"] != 10 or required == 10):
                    self.excluded[key + "/other-radix-direction"] += 1
                    continue
                _check(required != x["labels"]["format"] and
                       (expected == "different-value") == (x["labels"]["value"] != alternative),
                       "changed numerical direction")
                code = 198 if x["family"] == "byte-order" else 1389
            else:
                models, expected, values = x["checks"][0]
                _check(models == ["ILP32", "LP64", "LLP64"], "missing primary models")
                if expected == "unknown":
                    self.excluded[key + "/unknown"] += 1
                    continue
                _check(len(values) == 3 and (expected == "different-value") == (len(set(values)) > 1),
                       "incorrect cross-model relation")
                code = 1102
            _check(expected == observation and expected in {"same-value", "different-value"},
                   "changed primary comparison")
            self.record(code, site, expected == "different-value", observation == "different-value")


    def calls(self, key, m, rows, packet):
        for x, r in zip(rows, packet["rows"], strict=True):
            _check(x["key"] == r["key"], "changed call order")
            if key == "array_ownership":
                _check(m.score(x, r["facts"], False) == r["default"] in {"matched", "abstained"}
                       and m.score(x, r["comparison"], True) == r["contract"] in
                       {"matched", "abstained", "identity-only"}, "changed ownership answer")
                if x["verdict"] == "unknown":
                    self.excluded[key + "/" + r["contract"]] += 1
                    continue
                site = (x["file"], x["source"], x["site"]["start"], x["site"]["end"])
                self.record(495 if x["direction"] == "return" else 496, site,
                            x["verdict"] == "shared", r["comparison"]["verdict"] == "shared")
            elif key == "invocations":
                grade, policy = m.score(x, r["fact"])
                _check((grade, policy) == (r["result"], r["policy"]) and grade in {"matched", "abstained"}
                       and policy == x["policy"], "changed call frequency")
                if policy not in {"over", "within"}:
                    self.excluded[key + "/" + policy] += 1
                    continue
                if not _inside_loop(x):
                    self.excluded[key + "/outside-loop"] += 1
                    continue
                _check(r["comparison"] == policy + "-limit", "incorrect invocation limit")
                site = (x["file"], x["source"], x["start"], x["end"])
                self.record(1050, site, policy == "over", r["comparison"] == "over-limit")
            else:
                _check(m.score(x, r["fact"]) == r["grade"] in {"matched", "abstained"},
                       "changed declaration evidence")
                if x["expected"] == "unknown":
                    self.excluded[key + "/unknown"] += 1
                    continue
                code, flag = _API[x["question"]]
                call = x["position"]
                site = (call["file"], tuple(sorted(x["files"].items())), call["start"], call["end"])
                self.record(code, site, x["expected"] == flag, r["fact"]["verdict"] == flag)


def _inside_loop(case):
    # Derive the eligible positions from the frozen input alone. An analysis
    # that omits a loop from its proof cannot silently shrink the denominator.
    file = case["file"]
    node = structural.Inspector({file: case["source"]}).evaluator.exact_node(file, case["start"], case["end"])
    _check(node is not None, "missing frozen call")
    while node:
        if node.type in {"for_statement", "while_statement", "do_statement", "enhanced_for_statement"}:
            return True
        node = node.parent
    return False


def extend(folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    _check(summary["protocol"] == structural.PROTOCOL and summary["history"] == structural.HISTORY,
           "unexpected structural protocol")

    def read(stem):
        return json.loads(evidence._file(folder, summary, stem + ".json"))

    facts = _Facts()
    plan, locks = structural.manifest()
    _check(locks.keys() == summary["panels"].keys(), "missing panels")
    for name, lock in sorted(locks.items()):
        m = structural._MODULES[name]
        frozen = structural.selected(name, lock)
        record = summary["panels"][name]
        _check(sum(record["outcomes"].values()) == lock["sites"] == sum(record["access"].values()),
               "missing observations")
        if name == "declared_truth":
            # Truth and reachability support many questions. No new catalog
            # label follows from a type-dependent branch on its own.
            facts.excluded["declared/no-projection"] += lock["sites"]
        elif m in structural._SPLIT:
            facts.status(name, m, frozen, read(name))
        elif m in structural._MEASURE:
            facts.measures(name, frozen, read(name), read(name + "-selected"), plan[name])
        else:
            facts.calls(name, m, frozen, read(name))
    rows, details = [], {}
    for (code, lang), stats in sorted(facts.counts.items()):
        details.setdefault(code, {})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=lang, contract=CONTRACTS[code],
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    unique = len(facts.seen) - facts.shared
    _check(unique + sum(facts.excluded.values()) == summary["sites"] == sum(x["sites"] for x in locks.values()),
           "unaccounted structural observations")
    return rows, dict(stats=details, excluded=facts.excluded, sharedControls=facts.shared,
                      distinctSelections=unique)


def project(first, advanced, contextual, lexical, current):
    folders = first, advanced, contextual, lexical, current
    digests = {json.loads((d/"summary.json").read_bytes())["engineSha256"] for d in folders}
    _check(len(digests) == 1, "proofs require the same engine")
    previous, before = lexical_evidence.project(first, advanced, contextual, lexical)
    extra, details = extend(current)
    combined = sorted(previous + extra, key=lambda r: (r["cwe"], r["language"]))
    return combined, dict(coverage=evidence.coverage(combined), previous=before["coverage"],
                          additionalCells=len(extra), **details)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "advanced", "contextual", "lexical", "current"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows, report = project(args.first, args.advanced, args.contextual, args.lexical, args.current)
    advanced_evidence.save(rows, args.out)
    print(_json(report).decode().strip())
