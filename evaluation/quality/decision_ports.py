"""A separate three-language decision inventory. No baseline results are imported."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns

from . import classroom_positions, contract_exercises as earlier, contract_judge as judge
from .contract_cases import LANGUAGES, NAMES, _at, _item, digest, encoded, population, require, source_id

FROZEN = "9a8cc759ea0867afe0ef0ba0bf2ed3b8a329972ebd961e9457c8b4e91067b0e6"
_EXTENSIONS = ("c", "js", "rs")
SELECTORS = {"row-" + e: "call_expression" for e in _EXTENSIONS}
SELECTORS.update({"exit-" + e: "return_expression" if e == "rs" else "return_statement" for e in _EXTENSIONS})


def _leaf(ext, number):
    return "return " + str(number) + ("" if ext == "rs" else ";")


def _program(ext, tests, selected):
    header = {"c": "int gutter(_Bool folded, _Bool rim, _Bool grid)",
              "js": "function gutter(folded, rim, grid)",
              "rs": "fn gutter(folded: bool, rim: bool, grid: bool) -> i32"}[ext]
    exit_positions, requests, args = [], [], []
    body = header + " {\n"
    for flag, value in zip(tests, (8, selected), strict=True):
        condition = flag if ext == "rs" else f"({flag})"
        body += "    if " + condition + " { return " + str(value) + "; }\n"
    body += "    return 91;\n}"
    source = "// 纸边\n" + body + "\n"
    fn = _at(source, body)
    for i, assignment in enumerate(product((False, True), repeat=3)):
        name = f"margin{i}"
        h = {"c": f"int {name}(void)", "js": f"function {name}()", "rs": f"fn {name}() -> i32"}[ext]
        call = "gutter(" + ", ".join(str(v).lower() for v in assignment) + ")"
        source += "\n" + h + " {\n    return " + call + ";\n}\n"
        loc = _at(source, call)
        requests.append(dict(role="call", site=loc, anchor="row-" + ext))
        cursor, terms = loc["byteOffset"]["start"], []
        for v in assignment:
            term = _at(source, str(v).lower(), cursor)
            terms.append(dict(site=term, value=v))
            cursor = term["byteOffset"]["end"]
        args.append(terms)
    cursor = 0
    for index, value in enumerate((8, selected, 91)):
        site = _at(source, _leaf(ext, value), cursor)
        exit_positions.append(dict(site=_at(source, str(value), site["byteOffset"]["start"]), value=value))
        cursor = site["byteOffset"]["end"]
        req = dict(site=site, role="return", anchor="exit-" + ext)
        if index == 1:
            req["contract"] = dict(events=[dict(**site["byteOffset"], next=[1, 1])],
                                   initial=0, allowed=[1], phase="after")
            if ext == "js":
                req["contract"]["booleanInputs"] = True
        requests.append(req)
    part = dict(source=source, file="Margin." + ext, requests=requests)
    label = dict(arguments=args, target=fn, leaves=exit_positions,
                 parameters=[_at(source, p) for p in ("folded", "rim", "grid")])
    return part, label


def freeze():
    # The two early returns select different positions in the full Boolean cube.
    # Row indices are binary folded/rim/grid, most significant argument first.
    layouts = {
        "edge": (("folded", "rim"), [2, 3], [91, 91, None, None, 8, 8, 8, 8]),
        "mesh": (("grid", "folded"), [4, 6], [91, 8, 91, 8, None, 8, None, 8]),
        "empty": (("rim", "rim"), [], [91, 91, 8, 8, 91, 91, 8, 8]),
    }
    edge = [91, 91, 28, 28, 8, 8, 8, 8]
    mesh = [91, 8, 91, 8, 38, 8, 38, 8]
    questions, labels = [], []
    for ext in _EXTENSIONS:
        for tag, which, width, required, expected, detail in (
            ("narrow-edge", "edge", 26, edge, True, "always"),
            ("mesh-width", "mesh", 36, mesh, True, "always"),
            ("equal-mesh", "mesh", 38, mesh, False, "never"),
            ("one-grid-row", "edge", 28, [91, 91, 30, 28, 8, 8, 8, 8], False, "mixed"),
            ("other-terminal", "edge", 28, [91, 91, 28, 28, 4, 4, 4, 4], False, "never"),
            ("excluded", "empty", 26, edge, None, "unreachable"),
            ("shared-width", "mesh", 8, mesh, None, "ambiguous"),
            ("short-contract", "edge", 26, edge[:6], None, "incomplete"),
        ):
            tests, visits, values = layouts[which]
            part, label = _program(ext, tests, width)
            label.update(reached=visits, results=[width if v is None else v for v in values])
            q, y = _item(670, tag, dict(kind="decision", expected=required), [(part, label)], expected, detail=detail)
            questions.append(q)
            labels.append(y)
    require(len({q["id"] for q in questions}) == 24, "duplicate decision")
    return questions, labels


def manifest():
    q, y = freeze()
    unique = earlier.unique(q)
    result = dict(questions=digest(q), labels=digest(y), count=len(q),
                  **classroom_positions.inventory(population(q), SELECTORS),
                  controls=sum(v["changed"] is None for v in y),
                  positive=sum(v["changed"] is True for v in y),
                  negative=sum(v["changed"] is False for v in y),
                  legacy=sum(part["file"].endswith(".js") for part in unique.values()))
    require(digest(result) == FROZEN, "changed transfer panel")
    return result


def collect(inputs):
    return classroom_positions.collect(inputs, SELECTORS)


def _query(view, file, request):
    if request["role"] == "call":
        return earlier._request(view, file, request)
    pos = request["site"]["byteOffset"]
    node = view.evaluator.exact_node(file, **pos)
    kind = SELECTORS[request["anchor"]]
    if node is None or node.type != kind or node.named_child_count != 1:
        return dict(unavailable="unconfirmed complete terminal")
    literal = node.named_child(0)
    result = dict(literal=view.at(file, literal.start_byte, literal.end_byte, facts="value"))
    if "contract" not in request:
        return result
    spec = request["contract"]
    if file.endswith(".js"):
        legacy = {k: v for k, v in spec.items() if k != "booleanInputs"}
        result["legacy"] = view.assess(file, **pos, fact="guarded_events", contract=legacy)
    try:
        result["visit"] = view.assess(file, **pos, fact="guarded_events", contract=spec)
    except ValueError as exc:
        if "booleanInputs" not in spec:
            raise
        result.update(unavailable="explicit JavaScript Boolean contract rejected",
                      rejected=dict(type=type(exc).__name__, reason=str(exc)))
    return result


def _measure(q, reverse):
    from jstring import Inspector

    pieces = list(earlier.unique(q).items())
    answers, unstable, cost = {}, [], Counter()
    for key, piece in reversed(pieces) if reverse else pieces:
        file, reqs = piece["file"], piece["requests"]
        t = perf_counter_ns()
        view = Inspector({file: piece["source"]})
        cost["viewsNs"] += perf_counter_ns() - t
        rows = [None] * len(reqs)
        for i in reversed(range(len(reqs))) if reverse else range(len(reqs)):
            t = perf_counter_ns()
            rows[i] = _query(view, file, reqs[i])
            cost[reqs[i]["role"] + "Ns"] += perf_counter_ns() - t
            t = perf_counter_ns()
            repeat = _query(view, file, reqs[i])
            cost["immediateNs"] += perf_counter_ns() - t
            if repeat != rows[i]:
                unstable.append(dict(source=key, position=i, repeated=repeat))
        answers[key] = rows
    return answers, unstable, cost


def observe(questions, reverse=False):
    answers, unstable, _ = _measure(questions, reverse)
    require(not unstable, "unstable decision observations")
    return answers


def _js_guard(file, part, answers):
    """The unqualified query cannot stand in for the explicit Boolean domain."""
    i, = [i for i, req in enumerate(part["requests"]) if "contract" in req]
    row = answers[i]
    if "legacy" not in row:
        return "missing"
    try:
        req = part["requests"][i]
        old = row["legacy"]
        fact = old["facts"]["guarded_events"]
        if judge._site(file, old) != req["site"] or fact["complete"] is not False or not fact["reasons"]:
            return "wrong"
        if "visit" in row:
            primary = row["visit"]["facts"]["guarded_events"]
            if primary["complete"] and not any("boolean" in v.lower() for v in primary["assumptions"]):
                return "wrong"
        if "rejected" in row:
            return "legacy-only"
        return "guarded"
    except (ValueError, IndexError, TypeError, AttributeError, KeyError):
        return "wrong"


def tally(replies, hits):
    q, y = freeze()
    inputs = population(q)
    transport, selected = classroom_positions.account(inputs, SELECTORS, hits)
    require(set(replies) == {item[0] for item in inputs.values()}, "changed source roster")
    rows, stats, grades, visited = [], defaultdict(Counter), Counter(), set()
    mechanism, opt_in = defaultdict(Counter), Counter()
    for question, label in zip(q, y, strict=True):
        part, = question["parts"]
        key = source_id(part)
        file = part["file"]
        lang = LANGUAGES[file.split(".")[-1]]
        decision = judge.grade(question, label, replies, selected)
        decision["language"] = lang
        raw = replies[key]
        if lang == "javascript":
            control = _js_guard(file, part, raw)
            if key not in visited:
                opt_in[control] += 1
            if control in ("wrong", "missing"):
                decision["category"] = "wrong-proof"
                decision["actual"] = None
        if key not in visited:
            for i, req in enumerate(part["requests"]):
                name = "selectedReturn" if "contract" in req else req["role"]
                item = judge.check(part, label["parts"][0], i, raw[i])
                mechanism[lang][name + "-" + item["status"]] += 1
            visited.add(key)
        expected, actual, category = decision["expected"], decision["actual"], decision["category"]
        rows.append(decision)
        grades[category] += 1
        s = stats[lang]
        s.update(items=1, anchored=int(decision["anchored"]), measured=int(decision["complete"]),
                 wrong=int(category in {"wrong-proof", "overclaim", "wrong-verdict"}))
        if expected is None:
            s.update(guards=1, guarded=int(category == "guarded"), unresolvedGuard=int(category == "guard-unresolved"),
                     overclaim=int(category == "overclaim"))
        else:
            s.update(positive=int(expected), negative=int(not expected), conditional=1,
                     positiveMissed=0, negativeRetained=int(not expected), unknown=int(actual is None),
                     correctPositive=int(expected and actual is True), correctNegative=int(not expected and actual is False),
                     incorrectPositive=int(not expected and actual is True), incorrectNegative=int(expected and actual is False),
                     positiveUnknown=int(expected and actual is None), negativeUnknown=int(not expected and actual is None))
    additions = [dict(cwe=670, language=lang, contract=NAMES[670],
                      **{k: s[k] for k in ("positive", "negative", "positiveMissed", "negativeRetained", "unknown")})
                 for lang, s in sorted(stats.items()) if s["correctPositive"] and s["correctNegative"] and not s["wrong"]]
    return additions, dict(transport=transport, rows=rows, grades=grades, stats={"670": dict(stats)},
                           mechanism=dict(mechanism), jsControls=opt_in, raw=digest(replies))


def lock(folder):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=False)
    q, y = freeze()
    for name, rows in (("questions", q), ("labels", y), ("manifest", manifest()), ("inputs", population(q))):
        earlier._save(out, name, rows)
    (out / "anchors.yml").write_bytes(classroom_positions.render(SELECTORS))
    return manifest()


def run(out=None):
    from evaluation.cwe.replay import engine_digest

    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
    m = manifest()
    q, _ = freeze()
    earlier._save(out, "manifest", m)
    t = perf_counter_ns()
    hits = collect(population(q))
    timing = dict(transportNs=perf_counter_ns() - t)
    earlier._save(out, "hits", hits)
    first, repeats, timing["forward"] = _measure(q, False)
    earlier._save(out, "first", first)
    reverse, changed, timing["reverse"] = _measure(q, True)
    earlier._save(out, "reverse", reverse)
    diff = dict(immediate=repeats, reverseImmediate=changed, reversed=sorted(k for k in first if first[k] != reverse[k]))
    earlier._save(out, "stability", diff)
    t = perf_counter_ns()
    additions, report = tally(first, hits)
    require(tally(reverse, hits) == (additions, report) or diff["reversed"], "unstable decision scores")
    timing["scoreNs"] = perf_counter_ns() - t
    result = dict(engine=engine_digest(), manifest=m, report=report, stability=diff,
                  additions=additions if not any(diff.values()) else [])
    earlier._save(out, "report", result)
    earlier._save(out, "timings", timing)
    return dict(result, first=first, hits=hits)


def verify(folder):
    def get(key):
        return json.loads((Path(folder) / (key + ".json")).read_bytes())

    first, reverse, saved, hits = (get(s) for s in ("first", "reverse", "report", "hits"))
    require(saved["manifest"] == get("manifest") == manifest(), "changed manifest")
    require(saved["stability"] == get("stability") and not any(saved["stability"].values()) and
            first == reverse, "unstable decision answers")
    require(tally(first, hits) == tally(reverse, hits) == (saved["additions"], saved["report"]),
            "different decision grades")
    return dict(engine=saved["engine"], answers=digest(first), report=digest(saved), hits=digest(hits))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("freeze", "run", "verify"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.task == "freeze":
        summary = lock(args.directory)
    elif args.task == "verify":
        summary = verify(args.directory)
    else:
        outcome = run(args.directory)
        summary = dict(engine=outcome["engine"], pairs=len(outcome["additions"]),
                       inventory=outcome["report"]["transport"]["totals"], grades=outcome["report"]["grades"],
                       mechanism=outcome["report"]["mechanism"], js=outcome["report"]["jsControls"])
    print(encoded(summary).decode().strip())


if __name__ == "__main__":
    main()
