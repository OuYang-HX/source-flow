"""Declaration-access guards for ordinary top-level Java classes and interfaces.

Only parsed text. The negative controls deliberately include inaccessible
names and incomplete snapshots. They require an abstention, not a finding.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from .replay import _check, _json


def cases():
    tasks, labels = [], []

    def case(files, subject, expression, positive, group, family):
        raw = files[subject].encode()
        begin = raw.rindex(expression.encode())
        span = [begin, begin+len(expression.encode())]
        key = sha256(_json([files, subject, span, family])).hexdigest()
        tasks.append(dict(id=key, sources=files, file=subject, span=span, kind=family))
        labels.append(dict(id=key, accept=positive, group=group))

    # Independent accessibility table. There is no inheritance, nesting,
    # dispatch, overloaded signature or module export boundary in this set.
    forms = {
        "class": {"private": (False, False), "": (True, False),
                  "protected": (True, False), "public": (True, True)},
        "interface": {"private": (False, False), "": (True, True), "public": (True, True)},
    }
    members = {
        "number": ("int", "width", "static int width(int amount){return amount;}", "(3)"),
        "method": ("String", "label", 'static String label(){return "ink";}', "()"),
        "field": ("String", "TONE", 'static final String TONE="ink";', ""),
    }
    for (kind, access), (family, description) in product(forms.items(), members.items()):
        result, name, member, tail = description
        for (modifier, expected), outer in product(access.items(), ("", "public")):
            if kind == "interface" and modifier == "private" and family == "field":
                continue
            decl = f"{modifier} {member}"
            title = f"package paint; {outer} {kind} Ink{{"
            library = title+decl+"}"
            local = f"static {result} swatch(){{return {name}{tail};}}"
            case({"Ink.java": title+decl+local+"}"}, "Ink.java", f"{name}{tail}", True, "own", family)
            for distant, style in product((False, True), ("qualified", "imported")):
                pack = "panel" if distant else "paint"
                use = name+tail if style == "imported" else "Ink."+name+tail
                link = (f"import static paint.Ink.{name}; " if style == "imported"
                        else "import paint.Ink; " if distant else "")
                caller = f"package {pack}; {link}class Board{{static {result} f(){{return {use};}}}}"
                valid = expected[int(distant)] and (not distant or outer == "public")
                case({"Board.java": caller, "Ink.java": library}, "Board.java", use, valid,
                     ("other-package/" if distant else "same-package/")+style, family)
    for family, (result, name, member, tail) in members.items():
        expr = "Ink."+name+tail
        caller = f"class Board{{static {result} f(){{return {expr};}}}}"
        ordinary = {"Board.java": caller, "Ink.java": "class Ink{"+member+"}"}
        for filename, other, ok, group in (
                ("Part.java", "class Ink{", False, "ambiguous-missing"),
                ("Part.java", "class Tint{", False, "other-missing"),
                ("Part.java", "class Ink{}", False, "ambiguous-parsed"),
                ("Part.java", "class Tint{}", True, "other-parsed"),
                ("Part.py", "def incomplete(", True, "other-grammar")):
            case({**ordinary, filename: other}, "Board.java", expr, ok, group, family)
    _check(len({t["id"] for t in tasks}) == len(tasks), "duplicate Java access control")
    return tasks, labels


def inventory():
    tasks, labels = cases()
    return dict(inputs=sha256(_json(tasks)).hexdigest(), labels=sha256(_json(labels)).hexdigest(),
                cases=len(tasks), positive=sum(x["accept"] for x in labels),
                families=Counter(t["kind"] for t in tasks), groups=Counter(r["group"] for r in labels))


def predict(tasks):
    from jstring import Inspector

    rows = []
    for task in tasks:
        view = Inspector(task["sources"])
        args = task["file"], *task["span"]
        names = ["types", "state", "interproc", "parameters", "dependencies", "value"]
        first = view.at(*args, facts=names)
        again = view.at(*args, facts=names)
        reverse = Inspector(dict(reversed(task["sources"].items()))).at(*args, facts=names[::-1])
        _check(first == again == reverse, "query or file order changed Java evidence")
        _check(first["byteOffset"] == dict(zip(("start", "end"), task["span"])), "changed Java span")
        selected = first["facts"]
        scoped = {name: data["complete"] for name, data in selected.items()}
        scoped["edges"] = selected["dependencies"]["subgraphComplete"]
        scoped["standalone"] = view.evaluator.at(*args).reason is None
        checks = {key: selected[key].get("value") for key in ("state", "interproc", "value")}
        rows.append(dict(id=task["id"], complete=scoped, values=checks))
    return rows


def score(tasks, labels, answers):
    counts, by_group, per_fact = Counter(), Counter(), Counter()
    for q, label, answer in zip(tasks, labels, answers, strict=True):
        _check(q["id"] == label["id"] == answer["id"], "changed access control")
        family = q["kind"]
        wanted = {"number": 3, "field": "ink", "method": "ink"}[family]
        checks = {"number": ("state", "interproc", "value"),
                  "field": ("value",), "method": ("value",)}[family]
        observations = []
        for key in checks:
            value = answer["values"][key]
            present = answer["complete"][key]
            actual = ("abstain" if not present else "overclaim" if not label["accept"] else
                      "correct" if type(value) is type(wanted) and value == wanted else "wrong")
            per_fact[family+"/"+key+"/"+actual] += 1
            observations.append(actual)
        if label["accept"]:
            outcome = "wrong" if "wrong" in observations else (
                "matched" if set(observations) == {"correct"} else "missed")
        else:
            outcome = "overclaim" if "overclaim" in observations else "protected"
        counts[outcome] += 1
        by_group[label["group"]+"/"+outcome] += 1
    return dict(outcomes=counts, groups=by_group, facts=per_fact)


def run():
    from evaluation.cwe.replay import engine_digest

    tasks, labels = cases()
    rows = predict(tasks)
    return dict(engineSha256=engine_digest(), inventory=inventory(),
                score=score(tasks, labels, rows), answers=rows)


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--inventory", action="store_true")
    args = cli.parse_args()
    report = inventory() if args.inventory else run()
    with args.out.open("xb") as stream:
        stream.write(_json(report))
    print(json.dumps(report.get("score", report), sort_keys=True))
