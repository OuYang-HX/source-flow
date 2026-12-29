"""Independent structural first-event oracle for ECMAScript-family local writes.

Build and check inert source strings, without a JavaScript engine or the
analyzer. Only the separate predict command imports Inspector.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


INPUTS = "e04ba0afdd37f154775c48de5ecbfe7c6f8535d93e995f93ddb2f478a6b22423"
LABELS = "f2f55f5e76d75fae3baea8833b5c01fd2a9ae4f2cf138ff2f40b23c353c70621"
_JS = ("javascript", "typescript")
_WEB = (*_JS, "tsx")
_ALL = (*_WEB, "arkts")
_EXT = dict(javascript="js", typescript="ts", tsx="tsx", arkts="ets")


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def _function(language, body):
    def param(name, kind):
        return name if language == "javascript" else f"{name}: {kind}"

    signature = [param("seed", "number"), param("ready", "boolean"), param("turn", "boolean"),
                 param("tiles", "number[]")]
    if "spare" in body:
        signature.append(param("spare", "number | undefined"))
    if "emit(" in body:
        signature.append(param("emit", "(a: number, b: number) => number"))
    source = "// 画格计数\r\n"
    if "tint(" in body:
        source += ("function tint(" + param("a", "number") + ", " + param("b", "number")
                   + ")" + ("" if language == "javascript" else ": number") + " { return a + b; }\n")
    source += "function draw(" + ", ".join(signature) + ") {\n  "
    return source + body.replace("\n", "\n  ") + "\n}\n"


def _mark(language, body):
    """Generate byte coordinates with no dependency on a syntax library."""
    name = {"javascript": "unit", "typescript": "strip", "tsx": "bands", "arkts": "dots"}[language]
    parts = re.split(r"@([A-Z])", _function(language, body.replace("$", name)))
    source = parts[0]
    points = {}
    for key, rest in zip(parts[1::2], parts[2::2], strict=True):
        if key in points:
            raise ValueError("repeated token")
        start = len(source.encode())
        points[key] = dict(line=source.count("\n") + 1, byteOffset=dict(start=start, end=start + len(name)))
        source += name + rest
    if "@" in source or "D" not in points:
        raise ValueError("bad selector")
    return dict(file=f"Frame.{_EXT[language]}", language=language, source=source, **points["D"]), points


def _oracle(paths, points):
    """An uppercase event writes, lowercase reads. D is the selected write.

    Paths express evaluation order, which can differ from source order. Only
    paths executing D matter. A second D is a subsequent dynamic overwrite.
    """
    if paths is None:
        return dict(status="unknown", firstUses=[], overwrites=[], ends=[], paths=[])
    reads, kills, ends = set(), set(), set()
    for trace in paths:
        if not all(c in "!*" or c.upper() in points for c in trace):
            raise ValueError("missing path anchor")
        if "D" not in trace:
            continue
        event = (trace.split("D", 1)[1] or "!")[0]
        if event in "!*":
            ends.add("exit" if event == "!" else "cycle")
        elif event.isupper():
            kills.add(event)
        else:
            reads.add(event.upper())
    if not (reads or kills or ends):
        raise ValueError("no execution of the selected write")
    status = "may" if reads and (kills or ends) else "must" if reads else "never"
    return dict(status=status, firstUses=[points[k] for k in sorted(reads)],
                overwrites=[points[k] for k in sorted(kills)], ends=sorted(ends), paths=sorted(set(paths)))


def _sample(group, body, words, languages=_JS):
    paths = words.split() if isinstance(words, str) else words
    for lang in languages:
        query, points = _mark(lang, body)
        yield query, dict(group=group, template=digest(body), points=points, **_oracle(paths, points))


def _expressions():
    """Each path word is authored separately from its inert source template."""
    init = "let @D = seed;\n"
    earlier = "let $ = seed;\n"
    for code, paths, langs in (
        ("return emit(seed, @R);", "Dr", _WEB),
        ("return emit(@W = 5, @R);", "DWr", _JS),
        ("return emit(ready ? @R : seed, @W = seed);", "DrW DW", _WEB),
        ("return tint(@R, seed);", "Dr", _ALL),
        ("tint(seed, seed);\nreturn @R;", "Dr", _ALL),
        ("tint(seed, seed);\nreturn seed;", "D", _ALL),
        ("return tint(@R, @W = seed + 3);", "DrW", _WEB),
        ("return tint(@W = seed + 4, @R);", "DWr", _WEB),
        ("return tint(ready ? @R : @S, seed);", "Dr Ds", _WEB),
        ("tint(ready ? @R : seed, @W = 9);", "DrW DW", _JS),
        ("return tint(tint(seed, @R), @W = 8);", "DrW", _JS),
        ("return tint(tint(@W = 2, seed), @R);", "DWr", _JS),
    ):
        yield from _sample("arguments", init + code, paths, langs)
    for code, paths, langs in (
        ("return emit(@D = seed, @R);", "Dr", _WEB),
        ("return tint(@D = seed + 3, @R);", "Dr", _WEB),
        ("return tint(@R, @D = seed + 2);", "rD", _WEB),
        ("tint(@R, @D = 9);\nreturn @S;", "rDs", _JS),
        ("tint(@D = seed, @W = 4);\nreturn @R;", "DWr", _JS),
        ("return tint(@D = 5, ready ? @R : (@W = 2));", "Dr DW", _JS),
        ("return tint(@D = 1, tint(@R, @W = 5));", "DrW", _JS),
        ("return tint(ready ? (@D = 1) : seed, @R);", "Dr r", _JS),
    ):
        yield from _sample("argument-write", earlier + code, paths, langs)
    for code, paths, langs in (
        ("@W = 5;\nreturn @R;", "DWr", _ALL),
        ("@W = @R + 2;\nreturn seed;", "DrW", _ALL),
        ("@W = (@A = @R);\nreturn seed;", "DrAW", _JS),
        ("@W = (@A = seed);\nreturn @R;", "DAWr", _JS),
        ("@W += (@A = seed);\nreturn seed;", "DwAW", _WEB),
        ("@U++;\nreturn seed;", "DuU", _ALL),
        ("return (@W = seed) + @R;", "DWr", _JS),
    ):
        yield from _sample("overwrite", init + code, paths, langs)
    for code, paths, langs in (
        ("@D = (@W = seed + 1);\nreturn @R;", "WDr", _WEB),
        ("@W = (@D = seed + 1);\nreturn @R;", "DWr", _WEB),
        ("@W += (@D = seed);\nreturn @R;", "wDWr", _JS),
        ("@D += (@W = seed);\nreturn @R;", "dWDr", _JS),
        ("@D = @R + 1;\nreturn seed;", "rD", _ALL),
        ("@D++;\nreturn @R;", "dDr", _ALL),
        ("return @D++;", "dD", _JS),
        ("@D = (ready ? @R : @S);\nreturn seed;", "rD sD", _JS),
    ):
        yield from _sample("nested-write", earlier + code, paths, langs)
    for code, paths, langs in (
        ("const @D = seed;\nreturn tint(seed, @R);", "Dr", _ALL),
        ("const @D = tiles;\nreturn seed;", "D", _WEB),
        ("var @D = seed;\nif (turn) { @W = 1; }\nreturn @R;", "DWr Dr", _JS),
        ("let @D = seed;\n{ let $ = 3; tint($, seed); }\nreturn seed;", "D", _JS),
        ("let @D = seed;\n{ const $ = 8; tint($, seed); }\nreturn @R;", "Dr", _WEB),
    ):
        yield from _sample("lexical", code, paths, langs)


def _members():
    for body, paths, langs in (
        ("let @D = tiles;\nreturn @R.length;", "Dr", _ALL),
        ("let @D = tiles;\nreturn @R[seed];", "Dr", _ALL),
        ("let @D = tiles;\n@R[0] = seed;\nreturn seed;", "Dr", _WEB),
        ("let @D = seed;\nreturn tiles[@R];", "Dr", _ALL),
        ("let @D = seed;\ntiles[@R] = (@W = seed + 2);", "DrW", _WEB),
        ("let @D = seed;\ntiles[@W = 0] = @R;", "DWr", _JS),
        ("let $ = seed;\ntiles[@D = 1] = @R;", "Dr", _WEB),
        ("let $ = seed;\ntiles[@R] = (@D = 1);", "rD", _JS),
        ("let @D = seed;\nreturn tint(tiles[@R], @W = seed);", "DrW", _JS),
        ("let @D = seed;\nreturn tiles[ready ? @R : seed];", "Dr D", _WEB),
    ):
        yield from _sample("member", body, paths, langs)


def _choices():
    init = "let @D = seed;\n"
    for code, paths, langs in (
        ("ready && (@W = 4);\nreturn @R;", "DWr Dr", _WEB),
        ("ready || (@W = 4);\nreturn seed;", "DW D", _JS),
        ("return ready && @R;", "Dr D", _WEB),
        ("return ready || tiles[@R];", "Dr D", _JS),
        ("return spare ?? @R;", "D Dr", _WEB),
        ("spare ?? (@W = 2);\nreturn @R;", "Dr DWr", _JS),
        ("return @R && (@W = seed);", "Dr DrW", _JS),
        ("@U ||= seed;\nreturn seed;", "Du DuU", _JS),
        ("return ready ? @R : @S;", "Dr Ds", _ALL),
        ("return ready ? @R : (@W = seed);", "Dr DW", _WEB),
        ("if (ready) { @W = 2; }\nif (ready) { return @R; }\nreturn seed;", "DWr DW Dr D", _ALL),
        ("if (ready) { @W = 2; } else { @A = 3; }\nreturn @R;", "DWr DAr", _ALL),
        ("if (ready) { return @R; }\nif (turn) { return @S; }\nreturn seed;", "Dr Ds D", _ALL),
        ("if (ready) { return seed; }\n@W = 8;\nreturn @R;", "D DWr", _ALL),
    ):
        yield from _sample("conditional", init + code, paths, langs)


def _loop_paths(prefix, body, suffix):
    """Zero, one and two iterations suffice at the first-event boundary.

    A colon breaks. An empty action can cycle without any binding effect.
    Keep terminal return statements separate from fall-through.
    """
    paths = [prefix + suffix]
    for action in body:
        if action.endswith(":"):
            paths.append(prefix + action[:-1] + suffix)
        elif action.endswith("!"):
            paths.append(prefix + action)
        else:
            paths.append(prefix + action + suffix)
            if not action:
                paths.append(prefix + "*")
            for following in body:
                more = following.removesuffix(":")
                paths.append(prefix + action + more + ("" if more.endswith("!") else suffix))
                if not following:
                    paths.append(prefix + action + "*")
    return paths


def _loops():
    for keyword in ("of", "in"):
        for body, effects, suffix, after in (
            ("tint(@R, seed);", ("r",), "return seed;", ""),
            ("@W = seed + 1;", ("W",), "return @R;", "r"),
            ("if (ready) { break; } tint(@R, seed);", (":", "r"), "return @S;", "s"),
            ("if (ready) { continue; } tint(@R, seed);", ("", "r"), "return @S;", "s"),
            ("if (ready) { @W = 1; } else { return @R; }", ("W", "r!"), "return seed;", ""),
            ("if (turn) { break; }", (":", ""), "return @R;", "r"),
            ("tint(seed, seed);", ("",), "return seed;", ""),
        ):
            code = f"let @D = seed;\nfor (const index {keyword} tiles) {{ {body} }}\n{suffix}"
            langs = _WEB if keyword == "of" else _JS
            yield from _sample("for-" + keyword, code, _loop_paths("D", effects, after), langs)
        for body, effects, after in (
            ("@D = seed;", ("D",), "r"),
            ("@D = 2; break;", ("D:",), "r"),
            ("@D = 5; tint(@R, seed);", ("Dr",), "s"),
        ):
            code = f"let $ = seed;\nfor (const index {keyword} tiles) {{ {body} }}\nreturn @{after.upper()};"
            yield from _sample("iteration-write", code, _loop_paths("", effects, after))
        code = f"let @D = tiles;\nfor (const index {keyword} @R) {{ break; }}\nreturn seed;"
        yield from _sample("iterable", code, ["Dr"], _ALL if keyword == "of" else _JS)
    yield from _sample("iteration-target", "let @D = seed;\nfor (@W of tiles) { break; }\nreturn @R;",
                       _loop_paths("D", ("W:",), "r"), _WEB)
    yield from _sample("iteration-target", 'let @D = "";\nfor (@W in tiles) { break; }\nreturn @R.length;',
                       _loop_paths("D", ("W:",), "r"))


def _switches():
    # Start at each matching case, additionally at the end if there is no
    # default. Once selected, fall-through does not re-evaluate case labels.
    actions = {
        "write": ("@W = 3; break;", "W", True),
        "read": ("return @R;", "r!", True),
        "other": ("return @S;", "s!", True),
        "leave": ("return seed;", "!", True),
        "skip": ("break;", "", True),
        "pass": ("tint(seed, seed);", "", False),
        "assign": ("@A = seed + 2;", "A", False),
    }
    for arms, default, tail in (
        (("read", "write"), None, True), (("write", "assign"), "leave", False),
        (("skip", "read"), "other", True), (("pass", "write"), "read", False),
        (("pass", "read"), "other", False), (("assign", "read"), None, False),
        (("leave", "write"), None, False), (("write", "skip"), "leave", True),
    ):
        entries = [*arms, *([default] if default else [])]
        cases = [("default" if i == len(arms) else f"case {i + 1}") + ": " + actions[name][0]
                 for i, name in enumerate(entries)]
        code = ("let @D = seed;\nswitch (seed) {\n  " + "\n  ".join(cases) + "\n}\n"
                + ("return @T;" if tail else "return seed;"))
        paths = []
        for i in range(len(entries) + (default is None)):
            word = "D"
            for action in entries[i:]:
                _, effects, stop = actions[action]
                word += effects
                if stop:
                    break
            paths.append(word if word.endswith("!") else word + ("t" if tail else ""))
        yield from _sample("switch", code, paths, _WEB)
    yield from _sample("switch-head", "let @D = seed;\nswitch (@R) { case 2: @W = 9; break; }\nreturn seed;",
                       "DrW Dr", _ALL)
    yield from _sample("switch-head", "let @D = seed;\nswitch (seed) { case 2: break; case @R: break; }",
                       "D Dr")


def _guards():
    for group, body, langs in (
        ("capture", "let @D = seed;\nfunction value() { return @R; }\nreturn value();", _WEB),
        ("capture", "let @D = seed;\nconst read = () => @R;\nreturn read();", _WEB),
        ("capture", "let @D = seed;\nconst shift = () => { @W = 4; };\nshift();\nreturn @R;", _WEB),
        ("dynamic", 'let @D = seed;\neval("");\nreturn @R;', _JS),
        ("dynamic", "let @D = seed;\nwith (tiles) { return @R; }", ("javascript",)),
        ("ambiguous", "let @D = seed;\nlet $ = 9;\nreturn @R;", _WEB),
        ("ambiguous", "let @D = seed;\nvar $ = seed;\nreturn @R;", _JS),
        ("tdz", "@D = seed;\nlet $ = 4;\nreturn @R;", _WEB),
        ("tdz", "let @D = @R + seed;\nreturn @S;", _ALL),
        ("syntax", "let @D = seed;\nif (ready) { return @R;", _ALL),
        ("syntax", "let @D = seed;\nreturn @R + ;", _JS),
        ("exception", "let @D = seed;\ntry { if (ready) { throw seed; } @W = 3; } catch { return @R; }", _WEB),
        ("exception", "let @D = seed;\ntry { return seed; } finally { if (turn) { return @R; } }", _JS),
    ):
        yield from _sample(group, body, None, langs)


def freeze():
    pairs = [*_expressions(), *_members(), *_choices(), *_loops(), *_switches(), *_guards()]
    queries, labels = [], []
    for index, (q, label) in enumerate(sorted(pairs, key=lambda pair: digest(pair[0])), 1):
        queries.append(dict(id=index, **q))
        labels.append(dict(id=index, **label))
    if len({(q["language"], q["source"], q["byteOffset"]["start"]) for q in queries}) != len(queries):
        raise ValueError("duplicate input")
    return queries, labels


def summary(queries, labels):
    return dict(inputs=digest(queries), labels=digest(labels), total=len(queries),
                uniqueTemplates=len({r["template"] for r in labels}),
                languages=Counter(q["language"] for q in queries),
                status=Counter(r["status"] for r in labels),
                firstReads=sum(len(r["firstUses"]) for r in labels),
                overwrites=sum(len(r["overwrites"]) for r in labels),
                ends=Counter(kind for r in labels for kind in r["ends"]))


def _query(queries, inspector):
    if digest(queries) != INPUTS:
        raise ValueError("changed selectors")
    rows = []
    for q in queries:
        span = q["byteOffset"]
        try:
            view = inspector({q["file"]: q["source"]})
            answer = view.at(q["file"], span["start"], span["end"], facts="use_paths")
            answer = json.loads(encode(answer))
        except Exception as exc:
            answer = {"exception": type(exc).__name__}
        rows.append(dict(id=q["id"], answer=answer))
    return dict(inputs=INPUTS, rows=rows)


def _strings(value):
    return isinstance(value, list) and all(isinstance(s, str) and s.strip() for s in value)


def _nonnegative(n):
    return type(n) is int and n >= 0


def _position(row):
    if not isinstance(row, dict):
        return None
    span = row.get("byteOffset")
    if not isinstance(span, dict) or type(row.get("line")) is not int:
        return None
    start, end = span.get("start"), span.get("end")
    if not _nonnegative(start) or not _nonnegative(end) or end <= start:
        return None
    return row["line"], start, end


def _location(query, row, binding=False):
    point = _position(row)
    if point is None or row.get("file") != query["file"]:
        return None
    if binding and not all(_nonnegative(row.get(k)) for k in ("slot", "id", "block")):
        return None
    line, start, end = point
    data = query["source"].encode()
    if end > len(data) or line != data[:start].count(b"\n") + 1:
        return None
    try:
        data[:start].decode()
        data[start:end].decode()
    except UnicodeDecodeError:
        return None
    return point


def _proof(query, label, fact):
    reads, writes, ends = set(), set(), set()
    uses, stops = fact.get("firstUses"), fact.get("stops")
    if not isinstance(uses, list) or not isinstance(stops, list):
        return "invalid-evidence", {}
    for use in uses:
        point = _location(query, use, True)
        if point is None or fact["definition"]["slot"] != use["slot"]:
            return "invalid-read", {}
        reads.add(point)
    for stop in stops:
        kind = stop.get("kind") if isinstance(stop, dict) else None
        if kind in ("exit", "cycle"):
            ends.add(kind)
        elif kind == "overwrite":
            point = _location(query, stop)
            if point is None or not _nonnegative(stop.get("definition")):
                return "invalid-overwrite", {}
            writes.add(point)
        else:
            return "invalid-stop", {}
    changes = {}
    for name, actual, expected in (
        ("reads", reads, {_position(p) for p in label["firstUses"]}),
        ("overwrites", writes, {_position(p) for p in label["overwrites"]}),
        ("ends", ends, set(label["ends"])),
    ):
        if actual != expected:
            changes[name] = dict(missing=sorted(expected - actual), extra=sorted(actual - expected))
    return ("different-evidence" if changes else "exact"), changes


def project(query, label, answer):
    """Separate direction, definition identity, event evidence and conditions."""
    result = dict(id=query["id"], language=query["language"], group=label["group"], expected=label["status"],
                  actual=None, outcome="invalid", evidence="not-scored", conditions="absent", assumptions=[])
    if not isinstance(answer, dict):
        return result
    if "exception" in answer:
        return dict(result, outcome="exception")
    if answer.get("language") != query["language"] or _location(query, answer) != _position(query):
        return dict(result, outcome="wrong-position")
    facts = answer.get("facts")
    fact = facts.get("use_paths") if isinstance(facts, dict) else None
    if not isinstance(fact, dict) or fact.get("kind") != "local-write-uses":
        return result
    actual = fact.get("status")
    if actual not in ("never", "must", "may", "unknown") or not _strings(fact.get("reasons")):
        return result
    result["actual"] = actual
    if "assumptions" in fact:
        if not _strings(fact["assumptions"]):
            return result
        result.update(conditions="conditional" if fact["assumptions"] else "none",
                      assumptions=sorted(set(fact["assumptions"])))
    protected = label["status"] == "unknown"
    if actual == "unknown":
        if fact.get("complete") is not False or not fact["reasons"]:
            return result
        if fact.get("definition") is not None and _location(query, fact["definition"], True) != _position(query):
            return dict(result, outcome="wrong-definition")
        return dict(result, outcome="guarded" if protected else "unresolved")
    if fact.get("complete") is not True or fact["reasons"]:
        return result
    if _location(query, fact.get("definition"), True) != _position(query):
        return dict(result, outcome="wrong-definition")
    if protected:
        return dict(result, outcome="guard-direction")
    evidence, changes = _proof(query, label, fact)
    return dict(result, outcome="correct" if actual == label["status"] else "misleading",
                evidence=evidence, changes=changes)


def score(queries, labels, predictions):
    if (digest(queries), digest(labels), predictions.get("inputs")) != (INPUTS, LABELS, INPUTS):
        raise ValueError("changed experiment")
    rows = []
    for q, label, p in zip(queries, labels, predictions["rows"], strict=True):
        if type(p["id"]) is not int or q["id"] != label["id"] or q["id"] != p["id"]:
            raise ValueError("missing or reordered predictions")
        rows.append(project(q, label, p.get("answer")))
    exact = [r for r in rows if r["outcome"] == "correct" and r["evidence"] == "exact"]
    return dict(inputs=INPUTS, labels=LABELS, predictions=digest(predictions), total=len(rows),
                outcomes=Counter(r["outcome"] for r in rows), evidence=Counter(r["evidence"] for r in rows),
                exactByConditions=Counter(r["conditions"] for r in exact),
                directions=Counter(f"{r['expected']}/{r['actual']}" for r in rows),
                totals=Counter(f"{r['language']}/{r['outcome']}/{r['evidence']}/{r['conditions']}" for r in rows),
                rows=rows)


def _save(path, value):
    with path.open("xb") as target:
        target.write(encode(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, options in (("freeze", "inputs labels"), ("predict", "inputs predictions"),
                          ("score", "inputs labels predictions out")):
        sub = commands.add_parser(name)
        for flag in options.split():
            sub.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        queries, labels = freeze()
        if (digest(queries), digest(labels)) != (INPUTS, LABELS):
            raise ValueError("registration changed")
        _save(args.inputs, queries)
        _save(args.labels, labels)
        print(encode(summary(queries, labels)).decode(), end="")
        return
    queries = json.loads(args.inputs.read_bytes())
    if digest(queries) != INPUTS:
        raise ValueError("mismatched inputs")
    if args.command == "predict":
        from jstring import Inspector
        _save(args.predictions, _query(queries, Inspector))
    else:
        labels = json.loads(args.labels.read_bytes())
        predictions = json.loads(args.predictions.read_bytes())
        _save(args.out, score(queries, labels, predictions))


if __name__ == "__main__":
    main()
