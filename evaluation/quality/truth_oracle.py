"""An offline, independently labelled test of truth at one exact expression."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from importlib import import_module
from itertools import product
from pathlib import Path


FILES = {"python": "Page.py", "javascript": "Page.js", "typescript": "Page.ts",
         "tsx": "Page.tsx", "arkts": "Page.ets"}
INPUTS = "35da81f52458c0eb378c1b56f9bbfd3b89e6a7b3c9f40a8352013ee20ae20387"
LABELS = "979472dc5b349f8f70bfc0df7bd59338da8edef140ee370d0d28858b480caeec"

# The three columns mean an ordinary true binding, false binding or missing
# binding. '!' denotes abrupt evaluation. Rows below are data, never executed.
_PY = {
    "scalar": {
        "TTT": ("7", "-2", "' '", "'青'", "b'0'"),
        "FFF": ("0", "-0.0", "None", "''", "b''"),
    },
    "container": {
        "TTT": ("[0]", "(None,)", "{False}", "{'a': 0}", "([[]],)"),
        "FFF": ("[]", "()", "{}"),
        "TT!": ("[shade]", "(shade,)"),
        "!!!": ("[5 % 0]", "{'a': 7 // 0}"),
    },
    "comparison": {
        "TTT": ("True == 1", "False == 0.0", "None is None", "3 < 4 < 9", "'2' != 2"),
        "FFF": ("False != 0", "'' == None", "4 > 1 > 3", "[] == ()"),
        "!!!": ("None < 2", "1 < 'a'", "3 < 4 < (2 // 0)"),
    },
    "function": {
        "TTT": ("lambda: None", "lambda: False", "lambda: 3 // 0", "lambda: shade"),
        "FFF": ("not (lambda: 1)",),
        "TT!": ("lambda p=shade: False",),
        "!!!": ("lambda p=4 // 0: True",),
    },
    "failure": {"!!!": ("9 / 0", "6 % 0", "[][1]", "not (1 // 0)", "0 * (3 % 0)")},
    "open": {
        "TF!": ("shade", "not not shade", "shade if True else 0"),
        "FT!": ("not shade",),
        "TT!": ("not shade or 'ink'", "('a', shade) and 2"),
        "FF!": ("not shade and None", "not [shade]"),
        "T!!": ("7 if shade else 1 // 0",),
        "!F!": ("(1 // 0) if shade else 0",),
    },
    "skip": {
        "TTT": ("'a' or shade", "not (0 and 2 // 0)", "3 if [1] else shade", "[1] or 7 // 0"),
        "FFF": ("4 < 2 < (3 // 0)", "[] and shade", "'' if 3 else 4 // 0", "False and shade"),
    },
}

_ECMA = {
    "scalar": {
        "TTT": ("7", "-2", "' '", "'青'", "1 / 0", "-1 / 0", "2n"),
        "FFF": ("0", "-0.0", "null", "''", "void 9", "0 / 0", "0n"),
    },
    "container": {
        "TTT": ("[]", "{}", "[false]", "({size: 0})", "[[]]"),
        "FFF": ("![]", "!{}"),
        "TT!": ("[shade]", "({value: shade})"),
        "!!!": ("[1n / 0n]", "({value: 2n % 0n})"),
    },
    "comparison": {
        "TTT": ("7 === 7", "0 === -0", "0 / 0 !== 0 / 0", "'2' < '3'"),
        "FFF": ("0 / 0 === 0 / 0", "3 > 5", "'2' === '02'", "null === void 0"),
    },
    "function": {
        "TTT": ("() => null", "() => false", "() => 2n / 0n", "() => shade",
                "function () { return false; }", "(v = 3n / 0n) => v"),
        "FFF": ("!(() => 3)",),
    },
    "failure": {"!!!": ("2n / 0n", "null.size", "void (1n % 0n)", "!(1n / 0n)", "0n * (5n % 0n)")},
    "open": {
        "TF!": ("shade", "!!shade", "true ? shade : 0"),
        "FT!": ("!shade",),
        "TT!": ("shade || 1", "shade ? 2 : 'a'"),
        "FF!": ("shade && null", "void shade", "![shade]"),
        "T!!": ("shade ? 7 : 1n / 0n",),
        "!F!": ("shade ? 1n / 0n : 0",),
    },
    "skip": {
        "TTT": ("'a' || shade", "!(0 && (1n / 0n))", "true ? 3 : shade", "[] || (1n / 0n)"),
        "FFF": ("0 ?? shade", "false && shade", "true ? '' : (1n / 0n)", "false ?? (2n / 0n)"),
    },
    "nullish": {
        "TTT": ("null ?? 2", "(void 0) ?? 'a'"),
        "FFF": ("null ?? false", "'' ?? 2"),
        "!!!": ("null ?? (1n / 0n)",),
    },
}

_JS_ONLY = {
    "comparison": {
        "TTT": ("1 == true", "'0' == 0", "null == void 0", "2n == 2"),
        "FFF": ("1 === true", "'0' === 0", "null == 0", "2n === 2"),
        "!!!": ("1n + 2", "+1n"),
    },
}

_ARK = {
    "scalar": {"TTT": ("true", "!!true"), "FFF": ("false", "!true")},
    "comparison": {
        "TTT": ("2 < 8", "3 + 4 === 7", "'a' !== 'b'", "4 >= 4"),
        "FFF": ("9 < 5", "3 + 4 === 5", "'a' === 'b'", "4 > 4"),
    },
}


# Rows are the left input and columns the right input in T, F, ! order.
_TABLE = {
    "and": ("TF!", "FFF", "!!!"),
    "or": ("TTT", "TF!", "!!!"),
}


def combine(op, left, right):
    order = "TF!"
    return "".join(_TABLE[op][order.index(a)][order.index(b)]
                   for a, b in zip(left, right, strict=True))


def choose(test, yes, no):
    return "".join({"T": a, "F": b, "!": "!"}[c]
                   for c, a, b in zip(test, yes, no, strict=True))


def label(vector):
    if len(vector) != 3 or set(vector) - set("TF!"):
        raise ValueError("unexpected witness vector")
    normal = set(vector) - {"!"}
    if not normal:
        return "abrupt", "unknown"
    if len(normal) > 1:
        return "mixed", "unknown"
    return ("normal" if "!" in vector else "closed",
            "always-true" if "T" in normal else "always-false")


def _exercise(language):
    py = language == "python"
    ark = language == "arkts"
    books = [_PY if py else _ARK if ark else _ECMA]
    if language == "javascript":
        books.append(_JS_ONLY)
    for book in books:
        for family, vectors in book.items():
            for vector, texts in vectors.items():
                for text in texts:
                    yield family, text, vector
    terms = [("True" if py else "true", "TTT"), ("False" if py else "false", "FFF")]
    if not ark:
        terms += [("4 // 0" if py else "4n / 0n", "!!!"),
                  ("not not shade" if py else "!!shade", "TF!")]
    for op, token in (("and", "&&"), ("or", "||")):
        for (a, x), (b, y) in product(terms, repeat=2):
            yield op, f"({a}) {op if py else token} ({b})", combine(op, x, y)
    for (c, test), (a, yes), (b, no) in product(terms, terms[:3], terms[:3]):
        text = f"({a}) if ({c}) else ({b})" if py else f"({c}) ? ({a}) : ({b})"
        yield "conditional", text, choose(test, yes, no)
    # Counterfactual positioning. This surrounding path is never entered.
    for text, vector in terms:
        yield "unreached-context", text, vector


def encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False) + "\n").encode()


def _digest(data):
    return sha256(encode(data)).hexdigest()


@cache
def _parser(language):
    from tree_sitter import Language, Parser

    package = "typescript" if language == "tsx" else language
    module = import_module("tree_sitter_" + package)
    provider = "language_" + language if package == "typescript" else "language"
    return Parser(Language(getattr(module, provider)()))


def _case(language, family, expr):
    py = language == "python"
    start = "tile = " if py else "const tile = "
    end = "\n" if py else ";\n"
    if family == "unreached-context":
        start = ("# 图\nif False:\n    " if py else "// 图\nif (false) { ") + start
        if not py:
            end = "; }\n"
    source = start + expr + end
    a = len(start.encode())
    b = a + len(expr.encode())
    tree = _parser(language).parse(source.encode()).root_node
    node = tree.named_descendant_for_byte_range(a, b)
    if tree.has_error or not node or node.byte_range != (a, b) or node.text != expr.encode():
        raise ValueError(f"unexpected {language} expression range in {family}")
    item = dict(language=language, file=FILES[language], source=source,
                line=node.start_point.row + 1, span=[a, b])
    return dict(id=_digest(item), **item)


def corpus():
    inputs, labels, seen = [], [], set()
    for language in FILES:
        for family, expr, vector in _exercise(language):
            item = _case(language, family, expr)
            if item["id"] in seen:
                raise ValueError(f"duplicate {language} query in {family}")
            seen.add(item["id"])
            group, verdict = label(vector)
            inputs.append(item)
            labels.append(dict(id=item["id"], family=family, vector=vector,
                               group=group, verdict=verdict))
    return inputs, labels


def totals(inputs, labels):
    report = defaultdict(Counter)
    for item, expected in zip(inputs, labels, strict=True):
        if item["id"] != expected["id"]:
            raise ValueError("label order mismatch")
        key = expected["group"] + "/" + expected["verdict"]
        report[item["language"]][key] += 1
    return report


def predict(inputs):
    if _digest(inputs) != INPUTS:
        raise ValueError("unexpected inputs")
    from jstring import Inspector

    rows = []
    for item in inputs:
        file = item["file"]
        try:
            answer = Inspector({file: item["source"]}).at(file, *item["span"], facts="truth")
            encode(answer)  # Keep one malformed response from dropping the rest.
        except Exception as exc:
            answer = {"exception": type(exc).__name__}
        rows.append(dict(id=item["id"], answer=answer))
    return dict(inputs=INPUTS, rows=rows)


def _position(value, query):
    offset = value.get("byteOffset")
    if not isinstance(offset, dict):
        return False
    pair = [offset.get("start"), offset.get("end")]
    return all(type(n) is int for n in pair) and pair == query["span"]


def _strings(items):
    return isinstance(items, list) and all(isinstance(x, str) and x.strip() for x in items)


def project(query, expected, answer):
    if not isinstance(answer, dict):
        return "invalid"
    if "exception" in answer:
        return "exception"
    if (answer.get("file") != query["file"] or answer.get("language") != query["language"]
            or type(answer.get("line")) is not int or answer["line"] != query["line"]
            or not _position(answer, query)):
        return "misplaced"
    facts = answer.get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get("truth"), dict):
        return "invalid"
    data = facts["truth"]
    if not _position(data, query):
        return "misplaced"
    verdict, reasons, assumptions = (data.get(key) for key in ("verdict", "reasons", "assumptions"))
    if not _strings(reasons) or not _strings(assumptions):
        return "invalid"
    group = expected["group"]
    if data.get("complete") is False:
        if verdict != "unknown" or not reasons:
            return "invalid"
        return "protected" if group in {"mixed", "abrupt"} else "unresolved"
    if data.get("complete") is not True or verdict not in ("always-true", "always-false") or reasons:
        return "invalid"
    if group in {"abrupt", "mixed"}:
        return "false-constant"
    if verdict != expected["verdict"]:
        return "wrong-direction"
    if group == "normal":
        if "normal evaluation" not in assumptions:
            return "missing-assumption"
        return "conditional" if set(assumptions) == {"normal evaluation"} else "extra-assumptions"
    return "extra-assumptions" if assumptions else "unconditional"


def score(inputs, labels, predictions):
    if (_digest(inputs) != INPUTS or _digest(labels) != LABELS
            or predictions.get("inputs") != INPUTS):
        raise ValueError("panel digest mismatch")
    groups, languages, families = (defaultdict(Counter) for _ in range(3))
    details = []
    for item, expected, row in zip(inputs, labels, predictions["rows"], strict=True):
        if item["id"] != row.get("id") or item["id"] != expected["id"]:
            raise ValueError("misaligned prediction or label")
        answer = row.get("answer")
        status = project(item, expected, answer)
        groups[expected["group"]][status] += 1
        languages[item["language"] + "/" + expected["group"]][status] += 1
        families[expected["family"] + "/" + expected["group"]][status] += 1
        details.append(dict(id=item["id"], group=expected["group"],
                            verdict=expected["verdict"], status=status))
    return dict(groups=groups, languages=languages, families=families, details=details)


def _load(file, digest=None):
    data = Path(file).read_bytes()
    if digest and sha256(data).hexdigest() != digest:
        raise ValueError("changed file")
    return json.loads(data)


def _write(file, data):
    with Path(file).open("xb") as stream:
        stream.write(encode(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    for mode in ("freeze", "predict", "score"):
        command = modes.add_parser(mode)
        command.add_argument("--inputs", required=True)
        if mode != "predict":
            command.add_argument("--labels", required=True)
        if mode != "freeze":
            command.add_argument("--predictions", required=True)
        if mode == "score":
            command.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.action == "freeze":
        inputs, labels = corpus()
        if (_digest(inputs), _digest(labels)) != (INPUTS, LABELS):
            raise ValueError("generated panel changed")
        _write(args.inputs, inputs)
        _write(args.labels, labels)
        print(encode(totals(inputs, labels)).decode().strip())
    elif args.action == "predict":
        _write(args.predictions, predict(_load(args.inputs, INPUTS)))
    else:
        results = score(_load(args.inputs, INPUTS), _load(args.labels, LABELS), _load(args.predictions))
        _write(args.out, results)
        print(encode(results["groups"]).decode().strip())


if __name__ == "__main__":
    main()
