"""Independent registration of function documentation positions on inert text."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


_INPUTS = "e41b3bf346514bfe64ebeeb354268c69ad83295b2f994a40f5b5bcf63f950068"
_LABELS = "1058eb3b5846ca4feaf742f5d62bfbac7a0815b321483602fd47ec67ff26bcf3"
# Marked names supply the independent signature and tag labels. The fixture
# generator strips all markers before parsing, measuring UTF-8 byte locations.
_FUNCTION = {
    "java": "static int plot(int «x», int «y») { return x + y; }",
    "py": "def plot(«x», «y»):\n    return x + y",
    "js": "function plot(«x», «y») { return x + y; }",
    "ts": "function plot(«x»: number, «y»: number) { return x + y; }",
    "tsx": "function plot(«x»: number, «y»: number) { return x + y; }",
    "go": "func Plot(«x», «y» int) int { return x + y }",
    "rs": "fn plot(«x»: i32, «y»: i32) -> i32 { x + y }",
    "c": "int plot(int «x», int «y») { return x + y; }",
    "cpp": "int plot(int «x», int «y») { return x + y; }",
}
_FORMAT = {"java": "javadoc-21", "py": "python-docstring", "go": "go-doc", "rs": "rust-outer",
           "js": "jsdoc", "ts": "jsdoc", "tsx": "jsdoc", "c": "doxygen", "cpp": "doxygen"}
_TAGGED = ("java", "js", "ts", "tsx", "c", "cpp")


def _marked(text, file):
    starts, locations = {}, {"declaration": [], "docs": [], "formal": [], "tag": []}
    offset, line, raw = 0, 1, []
    for part in re.split(r"([«»⟦⟧⌈⌉])", text):
        if part in ("«", "⟦", "⌈"):
            starts[part] = offset, line
        elif part in ("»", "⟧", "⌉"):
            symbol = {"»": "«", "⟧": "⟦", "⌉": "⌈"}[part]
            role = {"»": "tag" if "⟦" in starts else "formal", "⟧": "docs", "⌉": "declaration"}[part]
            first, row = starts.pop(symbol)
            locations[role].append(dict(file=file, line=row, byteOffset=dict(start=first, end=offset)))
        else:
            offset += len(part.encode())
            line += part.count("\n")
            raw.append(part)
    if starts or len(locations["declaration"]) != 1:
        raise ValueError("unbalanced registration markers")
    return "".join(raw), locations


def _example(ext, tag, before="", *, fn=None, unknown=False, partial=False, empty=False, crlf=False):
    file = "Sketch." + ext
    head = {"java": "class Sketch {\n", "go": "package sketch\n"}.get(ext, "")
    tail = "\n}\n" if ext == "java" else "\n"
    marked = head + before + "⌈" + (fn or _FUNCTION[ext]) + "⌉" + tail
    source, sites = _marked(marked.replace("\n", "\r\n") if crlf else marked, file)
    declaration, = sites["declaration"]
    query = dict(id=ext + "-" + tag, file=file, source=source, site=declaration["byteOffset"])
    docs = sites["docs"]
    status = "unknown" if unknown else "attached" if docs else "absent"
    mode = ("unknown" if unknown or partial else "checked" if docs and ext in _TAGGED else "not-applicable")
    checks = dict(status=mode, formals=[], tags=[], missing=[], duplicate=[], unmatched=[])
    if mode == "checked":
        def spelling(site):
            bounds = site["byteOffset"]
            return source.encode()[bounds["start"]:bounds["end"]]

        formals = list(map(spelling, sites["formal"]))
        tags = list(map(spelling, sites["tag"]))
        checks.update(formals=sites["formal"],
                      tags=[dict(site=loc, index=formals.index(t) if t in formals else None)
                            for loc, t in zip(sites["tag"], tags, strict=True)],
                      missing=[i for i, f in enumerate(formals) if f not in tags],
                      duplicate=[i for i, t in enumerate(tags) if t in tags[:i]],
                      unmatched=[i for i, t in enumerate(tags) if t not in formals])
    return query, dict(status=status, complete=not (unknown or partial), declaration=declaration,
                       documentation=docs, format=_FORMAT[ext], empty=empty if docs else None, parameters=checks)


def _cases():
    for ext in _FUNCTION:
        yield _example(ext, "bare")
    for ext in _TAGGED:
        yield _example(ext, "caption", "⟦/** 画线。 */⟧\n")
        yield _example(ext, "ordinary", "/* caption */\n")
        yield _example(ext, "empty", "⟦/**\n * \n */⟧\n", empty=True)
        yield _example(ext, "reordered", "⟦/** 距离\n * @param «y» 高\n * @param «x» 宽\n */⟧\n", crlf=True)
        yield _example(ext, "sparse", "⟦/** @param «y» height */⟧ ")
        yield _example(ext, "old", "⟦/**\n * @param «x» width\n * @param «x» twice\n * @param «z» old\n */⟧\n")
        yield _example(ext, "case", "⟦/** @param «X» first\n * @param «X» second */⟧\n")
        yield _example(ext, "other-owner", "/** Caption */\n" + _FUNCTION[ext].replace("plot", "pad") + "\n")
        yield _example(ext, "two", "/** First */\n/** Next */\n", unknown=True)
        yield _example(ext, "malformed-tag", "⟦/** @param */⟧\n", partial=True)
        yield _example(ext, "example", "⟦/**\n * " + chr(96) * 3 + "\n * @param z demo\n * "
                       + chr(96) * 3 + "\n */⟧\n", partial=True)
        if ext != "java":
            yield _example(ext, "blank-gap", "/** Outside */\n\n")
            yield _example(ext, "intervening-comment", "/** Outside */\n// aside\n")
    yield _example("java", "space", "⟦/** Above */⟧\n\n")
    yield _example("java", "annotation", "⟦/** @param «x» steps */⟧\n", fn="@Deprecated\n" + _FUNCTION["java"])
    yield _example("java", "plain-between", "/** Earlier */\n// aside\n", unknown=True)
    yield _example("java", "type-tag", "⟦/** @param <T> hue */⟧\n", partial=True)
    yield _example("java", "legacy", "/// Only a line comment in JDK 21.\n")
    yield _example("java", "unicode", "⟦/** @param «宽» 刻度 */⟧\n",
                   fn="static int plot(int «宽») { return 宽; }")
    for ext in ("js", "ts", "tsx"):
        yield _example(ext, "export", "⟦/** @param {number} «x» - 幅 */⟧\nexport ")
        yield _example(ext, "default-export", "⟦/** @param «y» size */⟧\nexport default ")
        yield _example(ext, "stars", "/*** Banner */\n")
        yield _example(ext, "property", "⟦/** @param x.width unit */⟧\n", partial=True)
        yield _example(ext, "optional-tag", "⟦/** @param {number} [x=1] */⟧\n", partial=True)
        yield _example(ext, "redirect", "/** @typedef {number} Distance */\n", unknown=True)
    yield _example("js", "pattern", "⟦/** @param point coordinate */⟧\n",
                   fn="function plot({x, y}) { return x + y; }", partial=True)
    yield _example("ts", "optional", "⟦/** @param x coordinate */⟧\n",
                   fn="function plot(x?: number) { return x; }", partial=True)
    yield _example("tsx", "no-args", "⟦/** @param «old» coordinate */⟧\n", fn="function plot() { return 0; }")
    for ext in ("c", "cpp"):
        yield _example(ext, "lines", "⟦/// 画线⟧\n⟦/// @param «x» width⟧\n⟦/// \\param «y» height⟧\n", crlf=True)
        yield _example(ext, "bang", "⟦/*! \\param[in] «x» amount */⟧\n")
        yield _example(ext, "bang-line", "⟦//! @param[out] «x» amount⟧\n")
        yield _example(ext, "trailing", "int scale; ///< Earlier\n")
        yield _example(ext, "redirect", "/** @file */\n", unknown=True)
        yield _example(ext, "grouped", "⟦/** @param x,y coordinates */⟧\n", partial=True)
        yield _example(ext, "preprocess", "#define STEP 3\n/** Caption */\n", unknown=True)
        yield _example(ext, "void", "⟦/** Origin */⟧\n", fn="int plot(void) { return 0; }")
    for tag, first, empty in (
        ("triple", '⟦"""画线\\n"""⟧'.replace("\\n", "\n"), False),
        ("whitespace", '⟦"""   \n    """⟧', True),
        ("raw", '⟦r"\\n"⟧', False),
        ("parenthesized", "(⟦'Label'⟧)", False),
        ("concatenated", "(⟦'x' 'y'⟧)", False),
        ("unicode", "⟦u'色彩'⟧", False),
        ("comment-first", "# comment\n    ⟦'caption'⟧", False),
        ("bytes", "b'Caption'", False),
        ("format", "f'Caption'", False),
        ("expression", "'A' + 'B'", False),
        ("second", "a = x\n    'Label'", False),
        ("tuple", "('caption',)", False),
    ):
        yield _example("py", tag, fn="def plot(x, y):\n    " + first + "\n    return x + y", empty=empty)
    yield _example("py", "preceding", "# doc\n")
    yield _example("py", "inline", fn="def plot(): ⟦' '⟧; return 1", empty=True)
    yield _example("py", "multiline", fn="def plot(x):\n    ⟦'''画布\n    @param z\n    '''⟧\n    return x", crlf=True)
    yield _example("py", "escaped", fn="def plot(x):\n    '\\x20'\n    return x", unknown=True)
    yield _example("go", "group", "⟦// Plot 画布⟧\n⟦// @param z unused text⟧\n", crlf=True)
    yield _example("go", "block", "⟦/* Plot steps. */⟧\n")
    yield _example("go", "blank", "// Old\n\n")
    yield _example("go", "restart", "// Old\n\n⟦// New⟧\n")
    yield _example("go", "trailing", "func pad() {} // for pad\n")
    yield _example("go", "after-trailing", "func pad() {} // for pad\n⟦// Plot new⟧\n")
    yield _example("go", "empty", "⟦//⟧\n⟦//   ⟧\n", empty=True)
    yield _example("go", "directive", "//go:noinline\n", unknown=True)
    yield _example("go", "same-line", "/* Above */ ")
    yield _example("rs", "outer", "⟦/// Line⟧\n⟦/// @param z⟧\n")
    yield _example("rs", "module", "//! File only\n")
    yield _example("rs", "inner-block", "/*! File only */\n")
    yield _example("rs", "ordinary", "//// Caption\n/***/\n")
    yield _example("rs", "group", "⟦/// 颜色⟧\n\n// gap\n⟦/** Size */⟧\n", crlf=True)
    yield _example("rs", "empty", "⟦///⟧\n⟦/** */⟧\n", empty=True)
    yield _example("rs", "blank", "⟦/// Label⟧\n\n")
    yield _example("rs", "attribute", '#[doc = "caption"]\n', unknown=True)
    yield _example("rs", "other-owner", "/// Caption\nfn pad() {}\n")
    yield _example("rs", "inner", fn="fn plot() {\n//! Inside\n}", unknown=True)
    yield _example("rs", "many", "/// mark\n" * 33, unknown=True)
    yield _example("js", "large", "/** " + "x" * 8192 + " */\n", unknown=True)
    yield _example("java", "tag-budget", "⟦/**\n" + " * @param x mark\n" * 65 + " */⟧\n", partial=True)


def _encode(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def register():
    cases = list(_cases())
    queries = [q for q, _ in cases]
    labels = {q["id"]: label for q, label in cases}
    if len(labels) != len(queries) or len({_digest((q["file"], q["source"], q["site"])) for q in queries}) != len(cases):
        raise ValueError("duplicate registration")
    hashes = [_digest(queries), _digest(labels)]
    if hashes != [_INPUTS, _LABELS]:
        raise ValueError(f"registration changed {hashes}")
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(queries),
                     byLanguage=dict(Counter(q["file"].split(".")[-1] for q in queries)),
                     status=dict(Counter(label["status"] for label in labels.values())),
                     empty=sum(label["empty"] is True for label in labels.values()),
                     blocks=sum(len(label["documentation"]) for label in labels.values()),
                     checks=dict(Counter(label["parameters"]["status"] for label in labels.values())),
                     sites={k: sum(len(label["parameters"][k]) for label in labels.values())
                            for k in ("formals", "tags", "missing", "duplicate", "unmatched")})
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode):
    file = q["file"]
    if mode == "public":
        return view.at(file, **q["site"], facts="doc_bindings")["facts"]["doc_bindings"]
    node = view.evaluator.exact_node(file, **q["site"])
    if mode == "old":
        # A deliberately simple spelling-independent control, separate from
        # the old APIs. It has no knowledge of language-specific ownership.
        prior = node.prev_sibling
        nearby = prior is not None and prior.type in {"comment", "block_comment", "line_comment"}
        old = view.at(file, **q["site"], facts="syntax,symbols,parameters")
        return dict(public=old, precedingComment=nearby)
    from jstring.doc_bindings import describe
    return describe(view._ensure_flow(), file, node, view._unit(node, view.evaluator.language_of(file)))


def _score(answer, label, counts):
    site = label["declaration"]
    params = answer.get("parameters", {})
    match = (answer.get("kind") == "doc-bindings" and answer.get("byteOffset") == site["byteOffset"]
             and answer.get("line") == site["line"] and answer.get("complete") is label["complete"]
             and all(k in answer and answer[k] == v for k, v in label.items() if k != "parameters")
             and bool(answer.get("reasons")) != label["complete"]
             and (label["status"] == "unknown" or bool(answer.get("assumptions"))))
    binding = (all(params.get(k) == v for k, v in label["parameters"].items())
               and bool(params.get("reasons")) == (label["parameters"]["status"] == "unknown"))
    ok = match and binding
    if answer.get("status") != label["status"]:
        counts["directionMismatch"] += 1
    if not binding:
        counts["parameterMismatch"] += 1
    group = "partial" if label["status"] == "attached" and not label["complete"] else label["status"]
    counts[group + ("Exact" if ok else "Failed")] += 1
    return ok


def replay(data, mode, reverse=False):
    from jstring.inspection import Inspector

    cases, counts = {}, Counter()
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        view = Inspector({q["file"]: q["source"]})
        expected = data["labels"][q["id"]]
        answer = _read(view, q, mode)
        if mode == "old":
            facts = answer["public"]["facts"]
            counts["rolesComplete"] += bool(facts["parameters"].get("complete"))
            counts["nativeDocumentation"] += any("documentation" in row for row in facts.values())
            if expected["status"] != "unknown":
                predicted = "attached" if answer["precedingComment"] else "absent"
                counts[expected["status"] + ("Correct" if predicted == expected["status"] else "Miss")] += 1
            else:
                counts["outside"] += 1
            ok = answer["public"].get("byteOffset") == q["site"]
        else:
            ok = _score(answer, expected, counts)
        if answer != _read(view, q, mode):
            counts["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(ok=ok, response=answer)
    return dict(inventory=data["inventory"], counts=dict(counts), digest=_digest(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    ledger = register()
    result = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse)
    raw = _encode(result)
    with args.output.open("xb") as file:
        file.write(raw)
    print(json.dumps({k: v for k, v in result.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full output differs")
    if any(not row["ok"] for row in result.get("cases", {}).values()):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
