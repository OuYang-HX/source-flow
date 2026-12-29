"""Held-out local transfer observations with hand-certified four-column traces."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from textwrap import indent
from typing import NamedTuple

from . import truth_oracle as prior


INPUTS = "53b6bbd1f2c30d1a4c147774e3cf1ab841e9b6e3de5bb9493490938db6bd7634"
LABELS = "75976d956b2ac40e52af3ec22323f112d7815085eb6f7bc1a0ff0a4d76c6e621"
Pair = str | tuple[str, str]


class Card(NamedTuple):
    name: str
    python: str
    javascript: str
    left: Pair
    op: str
    right: Pair
    arms: str
    proof: Pair


# Handwritten witnesses, independent of any parser or flow query.
# Four words per card: potential left read, potential right read, relation,
# then choice. Positions 00, 01, 10, 11 denote normalized (u, v).
# T and F are Boolean values, ! is an exception. @ marks the observation.
_CARDS = (
    Card("copy-chain",
         "a = u\nb = a\nc = b\n@",
         "let a = u; let b = a; let c = b; @",
         "a", "eq", "c", "!F", "FFTT FFTT TTTT !!!!"),
    Card("source-reset",
         "a = u\nb = a\nc = b\na = not a\n@",
         "let a = u; let b = a; let c = b; a = !a; @",
         "a", "eq", "c", "T!", "TTFF FFTT FFFF !!!!"),
    Card("middle-reset",
         "a = u\nb = a\nc = b\nb = v\n@",
         "let a = u; let b = a; let c = b; b = v; @",
         "b", "eq", "c", "T!", "FTFT FFTT TFFT T!!T"),
    Card("branch-copy",
         "a = u\nif v:\n    b = a\nelse:\n    b = not a\n@",
         "let a = u; let b; if (v) { b = a; } else { b = !a; } @",
         "a", "eq", "b", "!F", "FFTT TFFT FTFT F!F!"),
    Card("branch-agreement",
         "a = v\nb = not v\nif u:\n    b = v\nelse:\n    a = not v\n@",
         "let a = v; let b = !v; if (u) { b = v; } else { a = !v; } @",
         "a", "eq", "b", "T!", "TFFT TFFT TTTT TTTT"),
    Card("branch-opposition",
         "a = u\nb = u\nif v:\n    a = not u\nelse:\n    b = not u\n@",
         "let a = u; let b = u; if (v) { a = !u; } else { b = !u; } @",
         "a", "eq", "b", "!F", "FTTF TFFT FFFF FFFF"),
    Card("simultaneous-inversion",
         "a = u\nb = not u\nif v:\n    a = not a\n    b = not b\n@",
         "let a = u; let b = !u; if (v) { a = !a; b = !b; } @",
         "a", "and", "b", "F!", "FTTF TFFT FFFF !!!!"),
    Card("two-writes",
         "a = u\nb = v\nif a:\n    b = a\nif v:\n    a = not a\n@",
         "let a = u; let b = v; if (a) { b = a; } if (v) { a = !a; } @",
         "a", "eq", "b", "!F", "FTTF FTTT TTTF !!!F"),
    Card("swap",
         "a = u\nb = v\nold = a\na, b = b, a\n@",
         "let a = u; let b = v; let old = a; [a, b] = [b, a]; @",
         "old", "eq", "b", "F!", "FFTT FFTT TTTT FFFF"),
    Card("sequential",
         "a = u\nb = v\nold = a\na = b\nb = a\n@",
         "let a = u; let b = v; let old = a; a = b; b = a; @",
         "old", "eq", "b", "F!", "FFTT FTFT TFFT F!!F"),
    Card("partial-write",
         "if u:\n    ink = v\n@",
         "let ink; if (u) { ink = v; } @",
         ("ink", "!!ink"), "eq", "v", "T!",
         ("!!FT FTFT !!TT !!TT", "FFFT FTFT TFTT T!TT")),
    Card("gated-read",
         "if u:\n    ink = True\n@",
         "let ink; if (u) { ink = true; } @",
         "u", "and", ("ink", "!!ink"), "!T",
         ("FFTT !!TT FFTT TT!!", "FFTT FFTT FFTT TT!!")),
    Card("opposite-gate",
         "if u:\n    ink = False\n@",
         "let ink; if (u) { ink = false; } @",
         "u", "or", ("ink", "!!ink"), "!F",
         ("FFTT !!FF !!TT !!!!", "FFTT FFFF FFTT FF!!")),
    Card("later-shadow",
         "key = u\ndef crop():\n    @\n    key = v\nreturn crop",
         "let key = u; { @ let key = v; }",
         "key", "eq", "u", "F!", "!!!! FFTT !!!! !!!!"),
    Card("shadow-gate",
         "key = u\ndef crop():\n    @\n    key = v\nreturn crop",
         "let key = u; { @ let key = v; }",
         "u", "and", "key", "!T", "FFTT !!!! FF!! TT!!"),
    Card("captured-copy",
         "a = u\nlink = a\ndef crop():\n    b = not u\n    @\nreturn crop",
         "let a = u; let link = a; function crop() { let b = !u; @ } return crop;",
         "b", "eq", "link", "!T", "TTFF FFTT FFFF TTTT"),
    Card("captured-and-local",
         "a = u\nlink = a\ndef crop():\n    a = v\n    @\nreturn crop",
         "let a = u; let link = a; function crop() { let a = v; @ } return crop;",
         "a", "eq", "link", "!T", "FTFT FFTT TFFT !TT!"),
    Card("captured-object",
         "tile = {'tone': u}\npeer = tile\ndef crop():\n    peer['tone'] = not u\n    @\nreturn crop",
         "let tile = {tone: u}; let peer = tile; function crop() { peer.tone = !u; @ } return crop;",
         ("tile['tone']", "tile.tone"), "eq", "u", "T!", "TTFF FFTT FFFF !!!!"),
    Card("copy-before-write",
         "tile = {'tone': u}\nold = tile['tone']\npeer = tile\npeer['tone'] = v\n@",
         "let tile = {tone: u}; let old = tile.tone; let peer = tile; peer.tone = v; @",
         "old", "eq", ("tile['tone']", "tile.tone"), "!F", "FFTT FTFT TFFT !FF!"),
    Card("new-object",
         "tile = {'tone': u}\npeer = tile\ntile = {'tone': v}\npeer['tone'] = not v\n@",
         "let tile = {tone: u}; let peer = tile; tile = {tone: v}; peer.tone = !v; @",
         ("tile['tone']", "tile.tone"), "eq", ("peer['tone']", "peer.tone"), "!T", "FTFT TFTF FFFF TTTT"),
    Card("choose-peer",
         "a = {'tone': u}\nb = {'tone': not u}\npeer = a if v else b\npeer['tone'] = not peer['tone']\n@",
         "let a = {tone: u}; let b = {tone: !u}; let peer = v ? a : b; peer.tone = !peer.tone; @",
         ("a['tone']", "a.tone"), "eq", ("b['tone']", "b.tone"), "!F", "FTTF FTTF TTTT !!!!"),
    Card("nested-array",
         "row = [u]\ngrid = [row]\nleaf = grid[0]\nleaf[0] = v\n@",
         "let row = [u]; let grid = [row]; let leaf = grid[0]; leaf[0] = v; @",
         "row[0]", "eq", "v", "F!", "FTFT FTFT TTTT FFFF"),
    Card("drop-key",
         "tile = {'tone': u}\npeer = tile\ndel peer['tone']\nopposite = not u\n@",
         "let tile = {tone: u}; let peer = tile; delete peer.tone; let opposite = !u; @",
         ("tile['tone']", "!!tile.tone"), "eq", "opposite", "T!",
         ("!!!! TTFF !!!! !!!!", "FFFF TTFF FFTT !!TT")),
    Card("conditional-drop",
         "tile = {'tone': u}\npeer = tile\nif u:\n    del peer['tone']\n@",
         "let tile = {tone: u}; let peer = tile; if (u) { delete peer.tone; } @",
         ("tile['tone']", "!!tile.tone"), "eq", "u", "!T",
         ("FF!! FFTT TT!! !!!!", "FFFF FFTT TTFF !!TT")),
    Card("conditional-rebind",
         "tile = {'tone': v}\npeer = tile\ncopy = peer\nif u:\n    peer = {'tone': v}\npeer['tone'] = not v\n@",
         "let tile = {tone: v}; let peer = tile; let copy = peer; if (u) { peer = {tone: v}; } peer.tone = !v; @",
         ("copy['tone']", "copy.tone"), "eq", ("peer['tone']", "peer.tone"), "!F", "TFFT TFTF TTFF !!FF"),
    Card("complementary-deletion",
         "a = {'tone': True}\nb = {'tone': True}\npeer = a if u else b\ndel peer['tone']\n@",
         "let a = {tone: true}; let b = {tone: true}; let peer = u ? a : b; delete peer.tone; @",
         ("a['tone']", "!!a.tone"), "eq", ("b['tone']", "!!b.tone"), "!F",
         ("TT!! !!TT !!!! !!!!", "TTFF FFTT FFFF FFFF")),
)


def _pick(value, py):
    return value if isinstance(value, str) else value[0 if py else 1]


def _read(op, a, b):
    if a == "!" or (op == "eq" and b == "!"):
        return "!"
    if op == "eq":
        return "T" if a == b else "F"
    if op == "and":
        return b if a == "T" else "F"
    if op == "or":
        return b if a == "F" else "T"
    raise ValueError("unexpected operator")


def certify(card, py):
    left, right, plain, choice = _pick(card.proof, py).split()
    if any(len(v) != 4 or set(v) - set("TF!") for v in (left, right, plain, choice)):
        raise ValueError("invalid observation columns")
    if card.arms not in ("T!", "F!", "!T", "!F"):
        raise ValueError("expected one exceptional alternative")
    for a, b, p, c in zip(left, right, plain, choice, strict=True):
        if _read(card.op, a, b) != p or {"T": card.arms[0], "F": card.arms[1], "!": "!"}[p] != c:
            raise ValueError("witnesses disagree")
    return left, right, plain, choice


def _texts(card, py):
    token = {"eq": ("==", "==="), "and": ("and", "&&"), "or": ("or", "||")}
    plain = f"{_pick(card.left, py)} {_pick(token[card.op], py)} {_pick(card.right, py)}"
    outputs = {"T": "8", "F": "0", "!": "{}['blank']" if py else "null.blank"}
    yes, no = (outputs[c] for c in card.arms)
    choice = f"{yes} if {plain} else {no}" if py else f"{plain} ? {yes} : {no}"
    return plain, choice


def _select(card, py, text):
    language = "python" if py else "javascript"
    if py:
        body = card.python.replace("@", "sample = @")
        template = "def palette(p, q):\n    u = not not p\n    v = not not q\n" + indent(body, "    ") + "\n"
    else:
        body = card.javascript.replace("@", "const sample = @;")
        template = "function palette(p, q) {\n  const u = !!p; const v = !!q;\n  " + body + "\n}\n"
    head, tail = template.split("@")
    source = head + text + tail
    start = len(head.encode())
    end = start + len(text.encode())
    root = prior._parser(language).parse(source.encode()).root_node
    node = root.named_descendant_for_byte_range(start, end)
    if (root.has_error or not node or node.byte_range != (start, end) or node.text != text.encode()
            or not node.parent or node.parent.child_by_field_name("right" if py else "value") != node):
        raise ValueError("invalid selected expression")
    query = dict(language=language, file=prior.FILES[language], source=source, span=[start, end],
                 line=node.start_point.row + 1)
    return dict(id=prior._digest(query), **query)


def label(table):
    if len(table) != 4 or set(table) - set("TF!"):
        raise ValueError("invalid four-world table")
    if "T" in table and "F" in table:
        return "mixed", "unknown"
    if table == "!!!!":
        return "abrupt", "unknown"
    return ("normal" if "!" in table else "closed",
            "always-true" if "T" in table else "always-false")


def corpus():
    inputs, labels, seen = [], [], set()
    for card in _CARDS:
        for py in (True, False):
            left, right, plain, choice = certify(card, py)
            for mode, text, table in zip(("relation", "choice"), _texts(card, py), (plain, choice), strict=True):
                query = _select(card, py, text)
                if query["id"] in seen:
                    raise ValueError("duplicate position")
                seen.add(query["id"])
                group, verdict = label(table)
                expected = dict(id=query["id"], case=card.name, mode=mode, left=left, right=right,
                                op=card.op, arms=card.arms, table=table, group=group, verdict=verdict)
                inputs.append(query)
                labels.append(expected)
    return inputs, labels


def predict(inputs, inspector_class):
    if prior._digest(inputs) != INPUTS:
        raise ValueError("changed query panel")
    rows = []
    for item in inputs:
        file = item["file"]
        try:
            answer = inspector_class({file: item["source"]}).at(file, *item["span"], facts="truth")
            prior.encode(answer)
        except Exception as exc:
            answer = dict(exception=type(exc).__name__)
        rows.append(dict(id=item["id"], answer=answer))
    return dict(inputs=INPUTS, rows=rows)


def score(inputs, labels, run):
    if (prior._digest(inputs), prior._digest(labels), run.get("inputs")) != (INPUTS, LABELS, INPUTS):
        raise ValueError("input or label digest mismatch")
    groups, languages, modes = (defaultdict(Counter) for _ in range(3))
    pairs = defaultdict(dict)
    details = []
    for item, expected, result in zip(inputs, labels, run["rows"], strict=True):
        if item["id"] != expected["id"] or item["id"] != result.get("id"):
            raise ValueError("changed position or order")
        status = prior.project(item, expected, result.get("answer"))
        group, mode, language = expected["group"], expected["mode"], item["language"]
        groups[group][status] += 1
        languages[language + "/" + group][status] += 1
        modes[mode + "/" + group][status] += 1
        pairs[language + "/" + expected["case"]][mode] = status
        details.append(dict(id=item["id"], group=group, verdict=expected["verdict"], status=status))
    return dict(groups=groups, languages=languages, modes=modes, pairs=pairs, details=details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("freeze", "predict", "score"):
        command = commands.add_parser(action)
        command.add_argument("--inputs", required=True)
        if action != "predict":
            command.add_argument("--labels", required=True)
        if action != "freeze":
            command.add_argument("--predictions", required=True)
        if action == "score":
            command.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.action == "freeze":
        inputs, labels = corpus()
        if (prior._digest(inputs), prior._digest(labels)) != (INPUTS, LABELS):
            raise ValueError("frozen set changed")
        prior._write(args.inputs, inputs)
        prior._write(args.labels, labels)
        print(prior.encode(prior.totals(inputs, labels)).decode().strip())
    elif args.action == "predict":
        inputs = prior._load(args.inputs, INPUTS)
        from jstring import Inspector
        prior._write(args.predictions, predict(inputs, Inspector))
    else:
        report = score(prior._load(args.inputs, INPUTS), prior._load(args.labels, LABELS),
                       prior._load(args.predictions))
        prior._write(args.out, report)
        print(prior.encode(report["groups"]).decode().strip())


if __name__ == "__main__":
    main()
