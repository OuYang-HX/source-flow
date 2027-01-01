"""Grade a labelled whole-node contract and count all other hits as retained."""
from collections import Counter

from . import finite_positions, measure_study as metric, question_panel
from .replay import _check


def population(rows, prefix):
    files = {}
    for i, (k, c) in enumerate(rows.items()):
        ext = c["file"].rsplit(".", 1)[1]
        files[f"Page{i}.{ext}"] = (k, c["source"], [[prefix + "-" + ext, c["start"], c["end"]]])
    return files


def score(packet, rows, models, question, witness, files, rules):
    scan, reached = finite_positions.account(files, rules, packet["hits"])
    _check(packet["answers"].keys() == reached, "missing or extra decisions")

    def one(k, c):
        regular = c["group"] == "regular"
        counts = Counter(inputs=1, missing=int(k not in reached))
        counts["regular" if regular else "guards"] += 1
        actual, sent, exact = None, False, False
        if k in reached:
            # The selected range here is the whole syntax node. There is no metavariable lookup.
            selected = dict(c, argStart=c["start"], argEnd=c["end"])
            f, sent, size = question_panel.check_page(packet["answers"][k], selected, question)
            counts.update(size)
            actual = f["comparison"]
            status = f["status"]
            _check(status in ("solved", "unsupported", "exhausted"), "unexpected decision")
            counts[status] += 1
            if status == "solved":
                _check(actual in ("present", "absent") and f["complete"] and not f["reasons"]
                       and f["assumptions"], "inconsistent decision")
                exact = actual == c["expected"] and witness(c, f)
            else:
                _check(actual == "unknown" and not f["complete"] and f["reasons"], "partial answer")
        counts["selected"] += int(sent)
        if regular:
            positive = c["expected"] == "present"
            counts[metric._matrix(positive, sent)] += 1
            counts["locate_" + metric._matrix(positive, k in reached)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown" or not sent)
        return counts

    total = scan["totals"]
    # No unlabelled position gets a role or a negative certificate by default.
    total["keptOutside"] = total["unlabelled"]
    total["keptAll"] = total["keptOutside"] + sum(v["queue"]["selected"] for v in packet["answers"].values())
    return dict(scan=scan, **{m: metric._summarize({k: v for k, v in rows.items() if v["model"] == m}, one)
                              for m in models})


def layer(scores, rows, models, rules, selector):
    for model, cwe in models.items():
        for lang, groups in sorted(scores[model]["cells"].items()):
            totals = sum(groups.values(), Counter())
            group = [c for c in rows.values() if c["language"] == lang and c["model"] == model]
            example = group[0]
            _check(all(c["options"] == example["options"] for c in group), "different assumptions")
            ext = example["file"].rsplit(".", 1)[1]
            rule, = (key for key in rules if key.endswith("-" + ext))
            yield dict(cwe=cwe, language=lang, previous="open", fact=example["fact"],
                       rule=rule, kind=rules[rule], selector=selector, raw="replies.json.gz",
                       contract=example["options"], inputs=totals["inputs"],
                       positive=totals["tp"] + totals["fn"], negative=totals["tn"] + totals["fp"],
                       exact=totals["exact"], unknown=totals["unknown"], wrong=totals["wrong"],
                       missed=totals["fn"], retained=totals["fp"], missing=totals["missing"],
                       guards=totals["guards"], guardFailures=totals["guardFailures"])
