"""Independent structural-event and incoming-definition checks on inert layout text."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import median
from time import perf_counter_ns

from . import local_uses as previous


# Only the source renderer, legacy event normalization and ID checks are
# shared with the original experiment. No analyzed source comes from it.
encode, digest = previous._encode, previous._digest
_LANGS = tuple(previous._LANGUAGES)
_OLD = ("local_uses", "obligations", "uses", "use_paths")
_MARK = re.compile(r"([~@!$^]+)(ink|tone)\b")
_HEADERS = {
    "java": "class Plot {\n  int draw(boolean gate, int ink, int step)",
    "go": "package sheet\nfunc draw(gate bool, ink int, step int) int",
    "rust": "fn draw(gate: bool, mut ink: i32, step: i32) -> i32",
    "python": "def draw(gate: bool, ink: int, step: int) -> int",
    "c": "int draw(int gate, int ink, int step)",
    "cpp": "int draw(bool gate, int ink, int step)",
    "javascript": "function draw(gate, ink, step)",
    **dict.fromkeys(("typescript", "tsx", "arkts"),
                    "function draw(gate: boolean, ink: number, step: number): number"),
}


def _cases(lang):
    # Form, selected declaration class, structured statements, unread terminals.
    # A star on the declaration class marks the incoming parameter as an
    # alternative at each first read. ^ marks other incoming writes.
    conjunction = " and " if lang == "python" else " && "
    jump = "if", "gate", ["return !ink"]
    write = "@ink = step"
    yield "borrow", "parameter", [write, "return !ink"], ""
    yield "prior-operand", "parameter", ["@ink = ink", "return step"], "exit"
    yield "replace", "parameter", [write, "$ink = 8", "return ink"], ""
    yield "read-twice", "parameter", [write, jump, "return !ink"], ""
    yield "alternate-exit", "parameter", [write, jump, "return step"], "exit"
    yield "gate", "parameter", [write, ("if", "gate" + conjunction + "!ink > 0",
                                       ["return step"]), "return 8"], "exit"
    yield "repeat", "parameter", [write, ("while", "gate", []), "return !ink"], "cycle"
    yield "incoming-formal", "parameter*", [("if", "gate", [write]), "return !ink"], ""
    yield "two-writers", "parameter", [("if", "gate", [write], ["^ink = 8"]), "return !ink"], ""
    yield "mixed", "parameter", [write, ("if", "gate", ["$^ink = 8"]), "return !ink"], ""
    yield "loop-join", "parameter", [write, ("while", "gate", ["$^ink = 8"]), "return !ink"], ""
    yield "both-replace", "parameter", [write, ("if", "gate", ["$ink = 8"], ["$ink = 9"]),
                                         "return ink"], ""
    yield "copy", "parameter", [write, "local tone = !ink", "ink = 3", "return tone"], ""
    yield "keep-original", "local", ["local ~@tone = step", ("if", "gate", ["$^tone = ink"]),
                                       "return !tone"], ""
    yield "keep-conditional", "local", ["local ~tone = step", "@tone = ink",
                                         ("if", "gate" + conjunction + "!tone > 0", ["return 1"]),
                                         "return 8"], "exit"
    if lang != "python":
        bare = {"go": "var ~tone int", "rust": "let mut ~tone: i32",
                "javascript": "let ~tone"}.get(lang, "let ~tone: number"
                                               if lang in previous._ECMA else "int ~tone")
        yield "separate", "blank", [bare, "@tone = step", "return !tone"], ""
        yield "separate-overwrite", "blank", [bare, "@tone = step", "$tone = ink", "return tone"], ""
        yield "separate-join", "blank", [bare, ("if", "gate", ["@tone = step"], ["^tone = ink"]),
                                          "return !tone"], ""
        yield "separate-mixed", "blank", [bare, "@tone = step", ("if", "gate", ["$^tone = ink"]),
                                           "return !tone"], ""
        yield "separate-short", "blank", [bare, "@tone = step", ("if", "gate" + conjunction +
                                           "!tone > 0", ["return 1"]), "return 8"], "exit"
        yield "parallel-scopes", "local", [("if", "gate", ["local ~@tone = step", "return !tone"],
                                             ["local tone = ink", "return tone"])], ""
        # The query deliberately needs explicit initialization on every path
        # to an observed read, even where a language supplies an implicit value.
        yield "missing-arm", "reject", [bare, ("if", "gate", ["@tone = step"]), "return tone"], ""
        yield "missing-first-value", "reject", [bare, "@tone = tone", "return tone"], ""
        yield "not-a-value", "reject", [bare.replace("~", "@"), "tone = step", "return tone"], ""
    else:
        yield "implicit-join", "local", [("if", "gate", ["~@tone = step"], ["^tone = ink"]),
                                          "return !tone"], ""
        yield "missing-arm", "reject", [("if", "gate", ["@tone = step"]), "return tone"], ""
    if lang not in {"java", "python"}:
        yield "hide-formal", "parameter", [write, ("if", "gate", ["local ink = 8", "return ink"]),
                                             "return !ink"], "exit"
        yield "select-inner", "local", [("if", "gate", ["local ~@ink = 8", "return !ink"]),
                                          "return ink"], ""
    if lang == "java":
        yield "overlap", "reject", [write, ("if", "gate", ["local ink = step", "return ink"]),
                                      "return ink"], ""
    if lang in previous._ECMA:
        yield "before-declaration", "reject", [("if", "gate", [write, "local ink = 0"]), "return ink"], ""
        yield "immutable", "reject", ["const tone = 8", "@tone = ink", "return tone"], ""
    if lang in {"java", "go", "python", "cpp"}:
        for n in (64, 65):
            writers = [("if", "gate", [f"^ink = {i}"]) for i in range(n - 2)]
            yield f"fan-in-{n}", "parameter*" if n == 64 else "reject", [
                *writers, ("if", "gate", [write]), "return !ink"], ""
    yield "read-only", "reject", ["return @ink"], ""
    yield "effect-before", "reject", ["step = paint()", write, "return ink"], ""
    yield "effect-after", "reject", [write, "return paint(ink)"], ""
    yield "unbound", "reject", [write, "return outside"], ""
    yield "division", "reject", [write, "return ink / step"], ""


def _render(lang, role, binding, sequence, ends):
    header = _HEADERS[lang]
    if binding.startswith("parameter"):
        header = header.replace("ink", ("~^" if binding.endswith("*") else "~") + "ink")
    python = lang == "python"
    lines = ["# 版面" if python else "// 版面", header + (":" if python else " {")]
    lines.extend(previous._render(lang, sequence))
    if not python:
        lines.append("}")
    if lang == "java":
        lines.append("}")
    text = "\n".join(lines) + "\n"
    markers = {c: [] for c in "~@!$^"}
    output, index = "", 0
    for match in _MARK.finditer(text):
        flags, name = match.groups()
        output += text[index:match.start()]
        pos = len(output.encode())
        for flag in flags:
            markers[flag].append(dict(line=output.count("\n") + 1, byteOffset=dict(start=pos, end=pos + len(name))))
        output += name
        index = match.end()
    output += text[index:]
    selected, = markers["@"]
    query = dict(id=f"{lang}/{role}", lang=lang, file=previous._LANGUAGES[lang][0],
                 source=output, site=selected["byteOffset"])
    if binding == "reject":
        return query, dict(status="unknown")
    declaration, = markers["~"]
    stops = [dict(kind="overwrite", **p) for p in markers["$"]] + [dict(kind=k) for k in ends.split()]
    uses = markers["!"]
    if not uses and not stops:
        raise ValueError("empty hand proof")
    incoming = sorted([selected, *markers["^"]], key=lambda p: p["byteOffset"]["start"]) if uses else []
    return query, dict(status="may" if uses and stops else "must" if uses else "never",
                       declaration=declaration, definition=selected, definitionKind="assignment",
                       bindingKind="parameter" if binding.startswith("parameter") else "local",
                       blank=binding == "blank", firstUses=uses, stops=stops, incoming=incoming)


def register():
    queries, labels = [], {}
    for lang in _LANGS:
        for spec in _cases(lang):
            q, label = _render(lang, *spec)
            queries.append(q)
            labels[q["id"]] = label
    if len(labels) != len(queries) or len({(q["file"], q["source"], *q["site"].values())
                                          for q in queries}) != len(queries):
        raise ValueError("repeated query")
    return dict(queries=queries, labels=labels,
                inventory=dict(inputs=digest(queries), labels=digest(labels), cases=len(queries),
                               directions=Counter(l["status"] for l in labels.values()),
                               languages=Counter(q["lang"] for q in queries),
                               joins=sum(len(l.get("incoming", ())) > 1 for l in labels.values())))


def _context(view, q):
    from jstring.structure import enclosing
    ev, file = view.evaluator, q["file"]
    node = ev.exact_node(file, **q["site"])
    return view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file))


def _public(view, q, facts):
    return view.at(q["file"], **q["site"], facts=facts)


def _answer(view, q, mode):
    if mode == "old":
        return _public(view, q, "local_uses,obligations,uses,use_paths,ir,reaching")
    if mode == "public":
        return _public(view, q, "local_slots")["facts"]["local_slots"]
    from jstring.local_slots import describe
    return describe(*_context(view, q))


def _matches(answer, truth):
    return (answer.get("complete") is True and answer.get("status") == truth["status"]
            and previous._events(answer) == previous._events(truth))


def _proof(answer, truth, q, old):
    if answer.get("kind") != "local-write-uses":
        return False
    if not answer.get("complete"):
        return (answer.get("complete") is False and answer.get("status") == "unknown"
                and bool(answer["reasons"]) and not answer["assumptions"] and answer.get("bindingKind") is None
                and answer.get("declaration") is None and answer.get("definition") is None
                and not answer.get("firstUses") and not answer.get("stops"))
    if truth["status"] == "unknown" or not _matches(answer, truth):
        return False
    facts = old["facts"]
    reach = dict(facts["reaching"], slots=facts["ir"]["slots"])
    if not (answer["bindingKind"] == truth["bindingKind"] and answer["reasons"] == []
            and answer["declaration"]["withoutInitializer"] is truth["blank"]
            and answer["assumptions"] and previous._proof(answer, q, truth, reach)):
        return False
    slot = answer["definition"]["slot"]
    for use in answer["firstUses"]:
        incoming = use["reachingDefinitions"]
        if [previous._site(s) for s in incoming] != truth["incoming"]:
            return False
        if sorted(s["id"] for s in incoming) != reach["uses"][use["id"]]["definitions"]:
            return False
        for d in incoming:
            origin = reach["definitions"][d["id"]]
            if d["file"] != q["file"] or d["slot"] != slot or any(
                    d[k] != origin[k] for k in ("block", "line", "kind", "byteOffset", "slot", "id")):
                return False
    return True


def score(data, results, baseline):
    if results.keys() != baseline.keys() or results.keys() != data["labels"].keys():
        raise ValueError("incomplete replay")
    overall, by_lang, errors, losses, abstained = Counter(), {}, [], [], []
    for query in data["queries"]:
        key = query["id"]
        truth, answer, raw = data["labels"][key], results[key], baseline[key]
        previous_facts = raw["facts"]
        valid = _proof(answer, truth, query, raw)
        guard = truth["status"] == "unknown"
        counts = Counter(total=1, guard=int(guard), eligible=int(not guard))
        if not valid:
            errors.append(key)
        if guard:
            counts["guardRefused"] += int(valid)
        else:
            matched = {}
            for name in _OLD:
                row = previous._legacy(previous_facts, name)
                counts[name + "Directions"] += int(row.get("complete") and row["status"] == truth["status"])
                matched[name] = _matches(row, truth)
                counts[name + "Events"] += int(matched[name])
            solved = valid and answer["complete"]
            counts["oldUnion"] += int(any(matched.values()))
            counts["fullProof"] += int(solved)
            counts["joinedReads"] += int(len(truth["incoming"]) > 1 and solved)
            counts["retained"] += int(solved and matched["local_uses"])
            counts["added"] += int(solved and not matched["local_uses"])
            counts["beyondUnion"] += int(solved and not any(matched.values()))
            if not answer["complete"]:
                abstained.append(key)
            if any(matched.values()) and not solved:
                losses.append(key)
        by_lang.setdefault(query["lang"], Counter()).update(counts)
        overall.update(counts)
    return dict(overall=overall, byLanguage=by_lang, errors=errors, losses=losses, abstained=abstained)


def replay(data, mode, reverse=False):
    from jstring import Inspector
    rows = {}
    for query in (reversed(data["queries"]) if reverse else data["queries"]):
        view = Inspector({query["file"]: query["source"]})
        answer = _answer(view, query, mode)
        if encode(_answer(view, query, mode)) != encode(answer):
            raise ValueError("repeated answer changed")
        rows[query["id"]] = answer
    return rows


def timing(data, rounds=5):
    from jstring import Inspector
    from jstring.local_slots import describe
    from jstring.local_uses import describe as old
    samples = {"local_uses": [], "local_slots": []}
    for i in range(rounds + 1):
        for name, fn in ((("local_uses", old), ("local_slots", describe))[::(-1 if i % 2 else 1)]):
            first = repeat = size = 0
            for q in data["queries"]:
                view = Inspector({q["file"]: q["source"]})
                args = _context(view, q)
                t0 = perf_counter_ns()
                row = fn(*args)
                t1 = perf_counter_ns()
                again = fn(*args)
                t2 = perf_counter_ns()
                if encode(row) != encode(again):
                    raise ValueError("unstable timed query")
                first += t1 - t0
                repeat += t2 - t1
                size += len(encode(row))
            if i:
                samples[name].append(dict(firstNs=first, repeatNs=repeat, outputBytes=size))
    return {k: {field: median(item[field] for item in values) for field in values[0]}
            for k, values in samples.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public", "time"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--lock", type=Path)
    parser.add_argument("--old", type=Path)
    options = parser.parse_args()
    data = register()
    if options.mode == "freeze":
        result = data
    else:
        if not options.lock or options.lock.read_bytes() != encode(data):
            parser.error("supply the original --lock")
        if options.mode == "time":
            result = timing(data)
        else:
            answers = replay(data, options.mode, options.reverse)
            result = dict(inventory=data["inventory"], answers=answers)
            if options.mode != "old":
                if not options.old:
                    parser.error("--old is required for a candidate")
                old = json.loads(options.old.read_bytes())
                if encode(old["inventory"]) != encode(data["inventory"]):
                    parser.error("changed old panel")
                result["score"] = score(data, answers, old["answers"])
    with options.out.open("xb") as out:
        out.write(encode(result))


if __name__ == "__main__":
    main()
