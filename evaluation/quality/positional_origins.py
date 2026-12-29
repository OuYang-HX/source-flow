"""Go and Rust drawing roles. The generator never parses or runs its inputs."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.quality.argument_origins import score as java_score


INPUTS = "06688f1f553589783ff215d60f4b97bdd03f4a04767910326682f96e56e20151"
LABELS = "dc2f2f1edcdd1b1aa51360d599ae16ea737b241945759e52ef961e89ba1e1c2a"


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


class _Source:
    def __init__(self, file, header):
        self.file = file
        self.text = header
        self.points = {}

    def mark(self, name, body):
        if name in self.points:
            raise ValueError("repeated anchor")
        start, line = len(self.text.encode()), self.text.count("\n") + 1
        self.write(body)
        self.points[name] = dict(file=self.file, line=line, byteOffset=dict(start=start, end=len(self.text.encode())))

    def write(self, body):
        for i, item in enumerate(body.split("~")):
            if i % 2:
                self.mark(*item.split(":", 1))
            else:
                self.text += item


def _language(lang):
    go = lang == "go"
    keyword, default = ("func ", "int") if go else ("fn ", "i32")
    sep = " " if go else ": "
    header = "// 色带网格\n" + ("package draw\n" if go else "")
    file = "draw/palette.go" if go else "palette.rs"
    rows = []

    def add(key, expected, truth, verdict, actual, *, prefix="", extra="", names=("low", "high"),
            kind=default, gate=False, grouped=False, split=False, folder="draw", qualifier="",
            mut=False, suffix=""):
        if not (len(actual) == len(expected) and (truth is None or len(truth) == len(expected))):
            raise ValueError("role count")
        src = _Source(file, header)
        target = _Source(f"{folder}/brush.go", header) if split else src
        target.write(keyword)
        target.mark("target", "dab")
        target.write("(")
        for i in range(len(expected)):
            target.write(", " if i else "")
            target.mark(f"p{i}", ("left", "top", "depth", "size")[i])
            if not grouped or i + 1 == len(expected):
                target.write(sep + kind)
        target.write(") {}\n")
        src.write(extra + keyword)
        src.mark("caller", "swatch")
        src.write("(")
        for i, name in enumerate(names):
            src.write(", " if i else "")
            if mut and not go and i < 2:
                src.write("mut ")
            src.mark(chr(97 + i), name)
            src.write(sep + kind)
        if gate:
            src.write(", flag" + sep + "bool")
        src.write(") {\n    " + prefix)
        begin = len(src.text.encode())
        line = src.text.count("\n") + 1
        src.write(qualifier + "dab(")
        for i, expr in enumerate(actual):
            src.write(", " if i else "")
            src.mark(f"arg{i}", expr)
        src.write(")")
        call = dict(file=file, line=line, byteOffset=dict(start=begin, end=len(src.text.encode())))
        src.write(";" + suffix + "\n}\n")
        sources = {s.file: s.text for s in (src, target)}
        origin_keys = (set(expected) | set(truth or "")) - {"?"}
        rows.append(dict(key=f"{lang}/{key}", group=group, language=lang, file=file, sources=sources,
                         target=target.points["target"], caller=src.points["caller"], call=call,
                         arguments=[src.points[f"arg{i}"] for i in range(len(actual))],
                         parameters=[target.points[f"p{i}"] for i in range(len(expected))],
                         origins={letter: src.points[letter] for letter in sorted(origin_keys)},
                         observed=truth, expected=expected, verdict=verdict))

    group = "roles"
    three = ("low", "high", "edge")
    add("ordered", "ab", "ab", "matched", ("low", "high"))
    add("swapped", "ab", "ba", "permuted", ("high", "low"))
    add("by-declaration", "ba", "ba", "matched", ("top", "left"), names=("left", "top"))
    add("ignore-spelling", "ba", "ab", "permuted", ("left", "top"), names=("left", "top"))
    add("rotate", "abc", "cab", "permuted", ("edge", "low", "high"), names=three)
    add("two-stay", "abcd", "acbd", "permuted", ("low", "edge", "high", "delta"), names=(*three, "delta"))
    add("duplicate", "ab", "aa", "duplicate", ("low", "low"))
    add("different", "ab", "cb", "different", ("edge", "high"), names=three)
    add("shared", "aab", "aab", "matched", ("low", "low", "high"))
    add("move-repeat", "aab", "aba", "permuted", ("low", "high", "low"))
    add("extra-repeat", "abb", "aaa", "duplicate", ("low", "low", "low"))
    add("flags", "ab", "ba", "permuted", ("high", "low"), kind="bool")
    add("narrow", "ab", "ab", "matched", ("(low)", "(high)"), kind="uint8" if go else "u8")
    add("wider", "ab", "ba", "permuted", ("(high)", "low"), kind="int64" if go else "i64")

    group = "copies"

    def var(name, value=None):
        start = f"var {name} int" if go else f"let mut {name}: i32"
        return start + (f" = {value}" if value else "") + "; "

    def copy(name, rhs):
        return f"{name} := {rhs}; " if go else f"let {name} = {rhs}; "

    add("hold", "ab", "ab", "matched", ("slot", "high"),
        prefix=copy("slot", "low") + "low = high; ", mut=True)
    add("swap-through-slot", "ab", "ba", "permuted", ("low", "high"),
        prefix=var("saved", "low") + "low = high; high = saved; ", mut=True)
    add("chain", "ab", "ba", "permuted", ("ink", "low"),
        prefix=copy("counter", "high") + copy("ink", "(counter)"))
    add("last-write", "ab", "ab", "matched", ("ink", "high"),
        prefix=var("ink", "high") + "ink = low; ")
    add("old-read", "ab", "ba", "permuted", ("saved", "current"),
        prefix=var("current", "high") + copy("saved", "current") + "current = low; ")
    add("same-slot", "ab", "bb", "duplicate", ("tone", "tone"), prefix=var("tone", "high"))
    add("delayed", "ab", "ab", "matched", ("tone", "high"), prefix=var("tone") + "tone = low; ")
    add("three", "abc", "abc", "matched", ("low", "high", "ink"),
        prefix=var("ink", "edge"), names=three)
    add("replacement", "ab", "ac", "different", ("low", "tone"),
        prefix=var("tone", "edge"), names=three)
    add("tail", "ab", "ba", "permuted", ("tone", "low"),
        prefix=var("tone", "high"), suffix=" tone = low;")

    group = "branches"

    def branch(left, right=None):
        ending = "; " if go else " "
        code = "if flag { tone = " + left + "; }"
        return code + (" else { tone = " + right + "; }" if right else "") + ending

    add("both-high", "ab", "ba", "permuted", ("tone", "low"),
        prefix=var("tone") + branch("high", "high"), gate=True)
    add("both-low", "ab", "ab", "matched", ("tone", "high"),
        prefix=var("tone", "low") + branch("low"), gate=True)
    add("converge", "ab", "bb", "duplicate", ("tone", "high"),
        prefix=copy("staged", "high") + var("tone") + branch("high", "staged"), gate=True)
    add("disagree", "ab", "?b", "unknown", ("tone", "high"),
        prefix=var("tone") + branch("low", "high"), gate=True)
    add("fallthrough", "ab", "a?", "unknown", ("low", "tone"),
        prefix=var("tone", "high") + branch("low"), gate=True)
    add("fixed-two-locations", "ab", "?b", "unknown", ("tone", "high"),
        prefix=var("tone") + branch("2", "2"), gate=True)
    add("forget-branch", "ab", "ab", "matched", ("tone", "high"),
        prefix=var("tone") + branch("low", "high") + "tone = low; ", gate=True)

    group = "fixed"
    add("inline", "ak", "ak", "matched", ("low", "~k:6~"))
    add("same-number", "kl", "lk", "permuted", ("~l:4~", "~k:4~"))
    add("copied-fixed", "kb", "kb", "matched", ("tone", "high"), prefix=var("tone", "~k:1~"))
    add("same-value-rewrite", "kb", "lb", "different", ("tone", "high"),
        prefix=var("tone", "~k:3~") + "tone = ~l:3~; ")
    add("saved-fixed", "kb", "kb", "matched", ("held", "high"),
        prefix=var("tone", "~k:3~") + copy("held", "tone") + "tone = high; ")
    add("bool-inline", "ka", "ak", "permuted", ("low", "~k:true~"), kind="bool")
    add("repeat-fixed", "ak", "kk", "duplicate", ("tone", "tone"), prefix=var("tone", "~k:9~"))

    group = "partial"
    add("increment", "ab", "?b", "unknown", ("low + 1", "high"))
    add("sum", "ab", "b?", "unknown", ("high", "low + high"))
    add("calculated-copy", "ab", "a?", "unknown", ("low", "ink"), prefix=var("ink", "high - 1"))
    add("all-calculated", "ab", "??", "unknown", ("low + 2", "high - 3"))

    group = "boundary"
    add("alias", "ab", None, "unknown", ("high", "low"), kind="Unit",
        extra="type Unit int\n" if go else "type Unit = i32;\n")
    add("indirect", "ab", None, "unknown", ("high", "low"), prefix=copy("dab", "other"),
        extra="func other(x,y int) {}\n" if go else "fn other(x:i32, y:i32) {}\n")
    add("parameter-shadow", "ab", None, "unknown", ("low", "high"),
        prefix=("if flag { low := high; high = low; }; " if go
                else "if flag { let low = high; high = low; } "), mut=True, gate=True)
    add("duplicate-definition", "ab", None, "unknown", ("high", "low"),
        extra="func dab(x,y int) {}\n" if go else "fn dab(x:i32,y:i32) {}\n")
    add("other-call", "ab", None, "unknown", ("mask(low)", "high"),
        extra="func mask(v int) int { return v }\n" if go else "fn mask(v:i32)->i32 { v }\n")
    add("too-many-slots", "ab", None, "unknown", ("ink64", "high"),
        prefix="".join(var(f"ink{i}", f"ink{i-1}" if i else "low") for i in range(65)))
    if go:
        add("concurrent", "ab", None, "unknown", ("high", "low"), prefix="go ")
        group = "package"
        add("grouped", "ab", "ab", "matched", ("low", "high"), grouped=True)
        add("other-file", "ab", "ba", "permuted", ("high", "low"), split=True)
        add("separate", "ab", "ab", "matched", ("hold", "high"), split=True, prefix=copy("hold", "low"))
        add("wrong-folder", "ab", None, "unknown", ("high", "low"), split=True, folder="other")
    else:
        add("same-name-local", "ab", None, "unknown", ("low", "high"), prefix=copy("low", "high"))
        add("qualified", "ab", None, "unknown", ("high", "low"), qualifier="self::")
    return rows


def cases():
    return [*_language("go"), *_language("rust")]


def inventory(rows):
    keys = {r["key"] for r in rows}
    sites = {(digest(r["sources"]), r["file"], r["call"]["byteOffset"]["start"]) for r in rows}
    if len(keys) != len(rows) or len(sites) != len(rows):
        raise ValueError("duplicate case or selected call")
    requests, labels = [], []
    for row in rows:
        requests.append(dict(sources=row["sources"], file=row["file"], call=row["call"], target=row["target"],
                             parameters=row["parameters"], sourcesByRole=[row["origins"][k] for k in row["expected"]]))
        labels.append({key: value for key, value in row.items() if key != "sources"})
    return dict(inputs=digest(requests), labels=digest(labels), corpus=digest(rows), calls=len(rows),
                distinct=len(sites), slots=sum(len(r["expected"]) for r in rows),
                knownSlots=sum(t != "?" for r in rows for t in r["observed"] or ""),
                partial=sum(r["observed"] is not None and "?" in r["observed"] for r in rows),
                protected=sum(r["observed"] is None for r in rows),
                groups=Counter(f"{r['language']}/{r['group']}" for r in rows),
                verdicts=Counter(f"{r['language']}/{r['verdict']}" for r in rows))


def _point(view, point):
    span = point["byteOffset"]
    result = view.evaluator.exact_node(point["file"], span["start"], span["end"])
    if result is None:
        raise ValueError("missing exact declaration anchor")
    return result


def _query(row, mode):
    from jstring import Inspector
    from jstring.argument_origins import OriginContract
    from jstring.structure import enclosing

    view = Inspector(row["sources"])
    file = row["file"]
    span = row["call"]["byteOffset"]
    call = _point(view, row["call"])
    unit = view._unit(enclosing(call), row["language"])
    pairs = tuple((p, row["origins"][k]) for p, k in zip(row["parameters"], row["expected"], strict=True))
    contract = OriginContract(file, call, _point(view, row["target"]),
                              tuple((_point(view, p), _point(view, s)) for p, s in pairs))
    if mode == "candidate":
        from jstring.positional_origins import describe
    else:
        from jstring.argument_origins import describe

    def query(explicit):
        # The public JSON contract currently permits only in-file anchors.
        if mode == "candidate" or explicit and row["target"]["file"] != file:
            return describe(view._ensure_flow(), file, call, unit, contract=contract if explicit else None)
        if explicit:
            requirement = dict(target=row["target"]["byteOffset"],
                               pairs=[dict(parameter=p["byteOffset"], source=s["byteOffset"]) for p, s in pairs])
            result = view.assess(file, span["start"], span["end"], fact="argument_origins", contract=requirement)
        else:
            result = view.at(file, span["start"], span["end"], facts="argument_origins")
        if (result.get("file") != file or result.get("byteOffset") != span
                or result.get("language") != row["language"] or result.get("line") != row["call"]["line"]):
            raise ValueError("incorrect public position")
        return result["facts"]["argument_origins"]

    plain, explicit = query(False), query(True)
    if plain != query(False):
        raise ValueError("contract affected default answer")
    return dict(plain=plain, contract=explicit)


def score(row, fact, explicit):
    grade, known = java_score(row, fact, explicit)
    if (fact.get("line") != row["call"]["line"] or fact.get("byteOffset") != row["call"]["byteOffset"]
            or any(not isinstance(reason, str) or not reason for reason in fact.get("reasons", []))):
        return "invalid", 0
    if fact.get("arguments"):
        language = "Go" if row["language"] == "go" else "Rust"
        assumptions = [f"valid {language} in the supplied scope", "normal evaluation of the selected call arguments"]
        if fact.get("assumptions") != assumptions:
            return "assumptions", 0
        for slot in fact["arguments"]:
            if not slot["complete"] and slot.get("path") != []:
                return "invalid", 0
            for step in slot["path"]:
                raw = row["sources"][step["file"]].encode()
                start, stop = step["byteOffset"]["start"], step["byteOffset"]["end"]
                if (step["role"] not in {"read", "write", "parameter", "fixed"}
                        or not 0 <= start < stop <= len(raw) or step["line"] != 1 + raw[:start].count(b"\n")):
                    return "invalid", 0
    return grade, known


def run(mode):
    rows = cases()
    report = inventory(rows)
    if (report["inputs"], report["labels"]) != (INPUTS, LABELS):
        raise ValueError("unexpected experiment")
    if mode == "inventory":
        return dict(inventory=report, rows=rows)
    results, grades, known_slots = [], Counter(), Counter()
    start = perf_counter_ns()
    for row in rows:
        item = dict(key=row["key"], group=row["group"], language=row["language"])
        try:
            item.update(_query(row, mode))
            for key in ("plain", "contract"):
                grade, count = score(row, item[key], key == "contract")
                item[key + "Grade"] = grade
                known_slots[key] += count
        except Exception as exc:
            item.update(exception=type(exc).__name__, plainGrade="error", contractGrade="error")
        for key in ("plain", "contract"):
            grades[f"{key}/{row['language']}/{item[key + 'Grade']}"] += 1
        results.append(item)
    return dict(inventory=report, mode=mode, grades=grades, knownSlots=known_slots, rows=results,
                elapsedMs=round((perf_counter_ns() - start) * 1e-6, 3), answers=digest(results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "baseline", "candidate", "public"), default="inventory")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = run(args.mode)
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(encode(data))
    print(encode({k: v for k, v in data.items() if k != "rows"}).decode(), end="")


if __name__ == "__main__":
    main()
