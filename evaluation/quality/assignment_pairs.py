"""Go assignment declaration pairs. Read-only lint snippets, no source execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re

from tree_sitter import Language, Parser
import tree_sitter_go


REVISION = "0b1f1d4bc227cc2e610854f23e14696becb9e46c"
PINS = {
    "LICENSE": "2d36597f7117c38b006835ae7f537487207d8ec407aa9d9980794b2030cbc067",
    "a.go": "5c98fe200ba512b74d476b97ed2f06788b9b270ef8ad82f83f9c5054724cf6f9",
    "typeparams.go": "4449556cbb9387aa9242d5ca8150aa0562ae875057c90b902613da24f542a32e",
}
# Read-only manual correspondence: line -> declaration bytes, fixed element if any.
_PUBLIC = {
    "a.go": {18: (317, 318, None), 35: (820, 821, 0), 38: (879, 880, 0), 41: (929, 931, 1)},
    "typeparams.go": {20: (356, 357, None)},
}
_OUTSIDE = {
    "a.go": {
        20: "receiver-field", 22: "receiver-index", 25: "indexed-call", 27: "stateful-call",
        28: "channel-receive", 46: "unconfirmed-dereference", 49: "map", 50: "map", 51: "map",
        54: "named-map", 58: "map-through-pointer",
    },
    "typeparams.go": {
        22: "receiver-field", 24: "receiver-index", 27: "indexed-call", 29: "stateful-call",
        30: "channel-receive",
    },
}
HAND_HASH = "152165b2c45e4a48ba1dc0d373c1831ef774073baf9983c9e043d8acd80688e6"
PUBLIC_HASH = "a76aef8313faf620cb82de28fde77ffab3512a2fd5eb594940a7fb4001d7bbc5"


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _check(ok, why):
    if not ok:
        raise ValueError(why)


def _position(file, data, start, end):
    return dict(file=file, line=1 + data[:start].count(b"\n"), byteOffset=dict(start=start, end=end))


def _side(expression, identifier, declaration, element=None):
    return dict(expression, identifier=identifier, declaration=declaration, element=element)


def _expected(left, right):
    def identity(x):
        return x["declaration"]["byteOffset"]["start"], x["element"]
    destinations = list(map(identity, left))
    pairs = []
    for index, (a, b) in enumerate(zip(left, right, strict=True)):
        key = identity(a)
        pairs.append(dict(index=index, status="same" if key == identity(b) else "different", left=a, right=b,
                          earlierWrite=key in destinations[:index], laterWrite=key in destinations[index + 1:]))
    values = {p["status"] for p in pairs}
    return dict(status=pairs[0]["status"] if len(values) == 1 else "mixed", pairs=pairs)


def _question(file, data, start, end, key, label, *, hand=False):
    q = dict(key=key, site=_position(file, data, start, end), expected=label)
    if hand:
        q["text"] = data.decode()
    return q


def _manual(name, pattern, left, right, *, grouped=False):
    # Every declaration has an explicit identity marker, including shadowed names.
    file = "Board.go"
    head, tail = ("package board\n// 调色板\n" + pattern + "\n").split("|")
    data, slots = b"", {}
    for token in re.split(r"(@[a-z]:\w+@)", head):
        if token.startswith("@"):
            key, word = token[1:-1].split(":")
            _check(key not in slots, "duplicate declaration marker")
            encoded = word.encode()
            slots[key] = encoded, _position(file, data, len(data), len(data) + len(encoded))
            data += encoded
        else:
            data += token.encode()
    start = len(data)
    sides = []
    for items in (left, right):
        if sides:
            data += b" = "
        row = []
        sides.append(row)
        for key in items:
            if row:
                data += b", "
            name_, decl = slots[key[0]]
            element = int(key[1]) if len(key) == 2 else None
            opening = b"( /* slot */ " if grouped else b""
            begin = len(data)
            data += opening
            anchor = len(data)
            data += name_
            identifier = _position(file, data, anchor, len(data))
            if element is not None:
                data += b"[" + str(element).encode() + b"]"
            if grouped:
                data += b" )"
            row.append(_side(_position(file, data, begin, len(data)), identifier, decl, element))
    return _question(file, data + tail.encode(), start, len(data), name, _expected(*sides), hand=True)


def _guards():
    for key, header, selected in (
            ("blank", "func paint(a, b int) { ", "_, a = a, b"),
            ("compound", "func paint(a, b int) { ", "a += b"),
            ("short", "func paint(a int) { ", "b := a"),
            ("global", "var a int\nfunc paint() { ", "a = a"),
            ("missing", "func paint(a int) { ", "a = outside"),
            ("literal", "func paint(a int) { ", "a = 7"),
            ("computed", "func paint(a, b int) { ", "a = b + 0"),
            ("constant", "func paint(a int) { const b = 2; ", "a = b"),
            ("member", "func paint(a struct{ tone int }) { ", "a.tone = a.tone"),
            ("dereference", "func paint(a *int) { ", "*a = *a"),
            ("index-name", "func paint(i int) { var bins [6]int; ", "bins[i] = bins[i]"),
            ("index-range", "func paint() { var bins [6]int; ", "bins[6] = bins[6]"),
            ("slice", "func paint(bins []int) { ", "bins[2] = bins[2]"),
            ("key", "func paint() { bins:=map[int]int{4:12}; ", "bins[3] = bins[3]"),
            ("changed", "func paint() { bins:=[]int{1,2,3}; bins=bins[:1]; ", "bins[1] = bins[1]"),
            ("aliased", "func paint() { var bins [5]int; refs:=&bins; _=refs; ", "bins[2] = bins[2]"),
            ("index-pair", "func paint(n int) { var bins [8]int; ", "n, bins[3] = n, bins[3]"),
            ("different-bases", "func paint() { var first [4]int; var last [4]int; ", "first[2] = last[2]"),
            ("call", "func copyTone(i int) int { return i }\nfunc paint(a int) { ", "a = copyTone(a)"),
            ("pair-result", "func color()(int,int) { return 1,2 }\nfunc paint(a, b int) { ", "a, b = color()"),
            ("closure", "func paint(a int) { f:=func() int { return a }; _=f; ", "a = a"),
            ("depth", "func paint(a int) { ", "a = " + "(" * 18 + "a" + ")" * 18),
            ("arity", "func paint(a int) { ", ", ".join("a" * 17) + " = " + ", ".join("a" * 17)),
            ("size", "//" + " " * 16500 + "\nfunc paint(a int) { ", "a = a")):
        prefix = ("package board\n" + header).encode()
        yield _question("Board.go", prefix + selected.encode() + b" }\n", len(prefix),
                        len(prefix) + len(selected.encode()), "guard-" + key, None, hand=True)


def _independent():
    single = "func palette(@a:tint@, @b:hue@ int) { | }"
    for i, pair in enumerate(("aa", "ab", "ba", "bb")):
        yield _manual("single-" + pair, single, pair[0], pair[1], grouped=bool(i % 2))
    many = "func palette(@a:红@, @b:绿@, @c:蓝@ int) { | }"
    for i, word in enumerate(product("abc", repeat=3)):
        yield _manual("permutation-" + "".join(word), many, "abc", word, grouped=i % 3 == 0)
    for word in product("ab", repeat=2):
        yield _manual("repeat-" + "".join(word), single, "aa", word)
    for kind, text in (
            ("var", "func paint() { var @a:shade@, @b:tone@ int; | }"),
            ("var-init", "func paint() { var @a:shade@, @b:tone@ = 1, 2; | }"),
            ("short", "func paint() { @a:shade@, @b:tone@ := 1, 2; | }"),
            ("reuse", "func paint(@a:shade@ int) { shade, @b:tone@ := 2, 4; | }"),
            ("after", "func paint(@x:shade@, @b:tone@ int) { { @a:shade@:=tone; | } }"),
            ("before", "func paint(@a:shade@, @b:tone@ int) { { |; shade:=tone; _=shade } }"),
            ("outside", "func paint(@a:shade@, @b:tone@ int) { { shade:=tone; _=shade }; | }"),
            ("if-init", "func paint(@x:shade@, @b:tone@ int) { if @a:shade@:=tone; shade>0 { | } }"),
            ("results", "func paint() (@a:shade@, @b:tone@ int) { |; return }"),
            ("receiver", "type Canvas int\nfunc (@a:shade@ Canvas) paint(@b:tone@ Canvas) { | }")):
        for pattern in ("aa", "ab", "ba"):
            yield _manual(kind + "-" + pattern, text, "ab", pattern)
    for kind, init in (
            ("array", "var @a:tones@ [7]int"),
            ("list", "@a:tones@:=[]int{9, 8, 7, 6}"),
            ("box", "@a:tones@:=&[5]int{4, 7}"),
            ("copy", "var @a:tones@ = [4]int{5, 7}")):
        for right in ("a2", "a3"):
            yield _manual(kind + "-" + right, "func paint() { " + init + "; | }", ("a2",), (right,),
                          grouped=right == "a3")
    yield from _guards()


def hand():
    rows = list(_independent())
    unique = {(q["text"], encode(q["site"])) for q in rows}
    _check(len(rows) == len(unique) == len({q["key"] for q in rows}), "duplicate local assignment")
    _check(digest(rows) == HAND_HASH, "local assignment registration changed")
    return rows


def _walk(root):
    pending = [root]
    while pending:
        part = pending.pop()
        yield part
        pending.extend(reversed(part.named_children))


def _syntax(data):
    root = Parser(Language(tree_sitter_go.language())).parse(data).root_node
    _check(not root.has_error, "incomplete source syntax")
    return root


def _parts(node):
    return [c for c in node.named_children if not c.is_extra]


def _operands(node):
    if node.type != "assignment_statement" or node.child_by_field_name("operator").type != "=":
        return (), ()
    return tuple(_parts(node.child_by_field_name(k)) for k in ("left", "right"))


def _public(root):
    for name, fingerprint in PINS.items():
        _check(sha256((root / name).read_bytes()).hexdigest() == fingerprint, "unexpected fixture bytes")
    ledger, selected = [], []
    for file, eligible in _PUBLIC.items():
        data = (root / file).read_bytes()
        nodes = list(_walk(_syntax(data)))
        labels, statements = {}, {}
        for n in nodes:
            line = n.start_point.row + 1
            if n.type == "comment" and b"want" in n.text:
                _check(re.fullmatch(rb'//\s*want\s+"self-assignment[^"]*"', n.text) and line not in labels,
                       "unsupported want annotation")
                labels[line] = _position(file, data, *n.byte_range)
            if n.type == "assignment_statement":
                _check(line not in statements, "ambiguous diagnostic line")
                statements[line] = n
        _check(set(statements) == set(eligible) | set(_OUTSIDE[file]) and set(labels) <= set(statements)
               and set(eligible) <= set(labels), "unexpected assignment or annotation")
        for line, n in sorted(statements.items()):
            ledger.append(dict(site=_position(file, data, *n.byte_range), diagnostic=labels.get(line),
                               exclusion=_OUTSIDE[file].get(line)))
            if line not in eligible:
                continue
            start, end, index = eligible[line]
            decl = _position(file, data, start, end)
            _check(any(t.byte_range == (start, end) and t.type == "identifier" for t in nodes),
                   "unmatched manual declaration")

            def item(expr):
                expected = "identifier" if index is None else "index_expression"
                _check(expr.type == expected, "unexpected local selection")
                identifier = expr if index is None else expr.child_by_field_name("operand")
                _check(identifier.type == "identifier", "indirect base")
                if index is not None:
                    sub = expr.child_by_field_name("index")
                    _check(sub.type == "int_literal" and sub.text == str(index).encode(), "unexpected subscript")
                return _side(_position(file, data, *expr.byte_range), _position(file, data, *identifier.byte_range),
                             decl, index)

            (a,), (b,) = _operands(n)
            label = _expected([item(a)], [item(b)])
            selected.append(_question(file, data, *n.byte_range, f"{file}/{line}", label))
    _check(sum(row["diagnostic"] is not None for row in ledger) == 10 and len(ledger) == 21,
           "unexpected public denominator")
    return dict(revision=REVISION, fingerprints=PINS, ledger=ledger, questions=selected)


def public(root):
    manifest = _public(root)
    _check(digest(manifest) == PUBLIC_HASH, "public location manifest changed")
    return manifest


def inventory(questions):
    verdicts = Counter()
    pairs = Counter()
    for q in questions:
        label = q["expected"] or dict(status="unknown", pairs=[])
        verdicts[label["status"]] += 1
        pairs.update(item["status"] for item in label["pairs"])
    return dict(queries=len(questions), cases=verdicts, pairs=pairs, fingerprint=digest(questions))


def _selected(view, q):
    site = q["site"]
    return view.evaluator.exact_node(site["file"], **site["byteOffset"])


def _old(view, q, node):
    """Project existing public symbol declarations, never compare identifier bytes."""
    file = q["site"]["file"]
    old = view.at(file, *node.byte_range, facts="comparands")["facts"]["comparands"]
    left, right = _operands(node)
    rows, complete_uses = [], 0
    for group, access in ((left, "writes"), (right, "reads")):
        row = []
        for expr in group:
            leaf = expr
            while leaf.type == "parenthesized_expression" and len(_parts(leaf)) == 1:
                leaf = _parts(leaf)[0]
            if leaf.type != "identifier":
                break
            facts = view.at(file, *leaf.byte_range, facts="symbols,uses" if access == "writes" else "symbols")["facts"]
            complete_uses += int(facts.get("uses", {}).get("complete", False))
            symbols = facts["symbols"]
            if not symbols["complete"] or len(symbols["symbols"]) != 1:
                break
            symbol = symbols["symbols"][0]
            span = dict(line=leaf.start_point.row + 1, byteOffset=dict(start=leaf.start_byte, end=leaf.end_byte))
            if span not in symbol[access]:
                break
            outer = dict(file=file, line=expr.start_point.row + 1,
                         byteOffset=dict(start=expr.start_byte, end=expr.end_byte))
            row.append(_side(outer, dict(file=file, **span), dict(file=file, **symbol["declaration"])))
        rows.append(row)
    if left and len(left) == len(right) == len(rows[0]) == len(rows[1]):
        return dict(kind="symbol-projection", complete=True, reasons=[], assumptions=["projected local declarations"],
                    comparisonComplete=old["complete"], completeUses=complete_uses, **_expected(*rows))
    return dict(kind="symbol-projection", complete=False, reasons=["incomplete direct read/write pair"],
                comparisonComplete=old["complete"], completeUses=complete_uses, assumptions=[], status="unknown", pairs=[])


def _read(view, q, node, mode):
    file = q["site"]["file"]
    if mode == "old":
        return _old(view, q, node)
    if mode == "typed":
        from jstring.assignment_pairs import describe
        from jstring.structure import enclosing
        unit = view._unit(enclosing(node), "go")
        return describe(view._ensure_flow(), file, node, unit)
    if mode == "public":
        return view.at(file, *node.byte_range, facts="assignment_pairs")["facts"]["assignment_pairs"]
    raise ValueError("unsupported mode")


def grade(q, answer, mode):
    expected = q["expected"]
    if answer.get("complete") is False:
        if (answer.get("status") != "unknown" or not answer.get("reasons") or answer.get("pairs") != []
                or answer.get("assumptions")):
            return "invalid"
        return "protected" if expected is None else "unresolved"
    if expected is None:
        return "guard-direction"
    if answer.get("complete") is not True or answer.get("reasons") != []:
        return "invalid"
    if answer.get("status") != expected["status"]:
        return "different"
    if mode != "old":
        if (answer.get("kind") != "assignment-pairs" or answer.get("operator") != "="
                or answer.get("assignment") != q["site"] or not answer.get("assumptions")):
            return "invalid"
    if encode(answer.get("pairs")) != encode(expected["pairs"]):
        return "invalid-evidence"
    return "projected" if mode == "old" else "conditional"


def run(questions, mode, *, root=None, reverse=False):
    from jstring import Inspector

    records = []
    counts = Counter()
    positions = Counter()
    for q in (reversed(questions) if reverse else questions):
        file = q["site"]["file"]
        source = q["text"] if root is None else (root / file).read_bytes().decode()
        answer = {}
        try:
            view = Inspector({file: source})
            selected = _selected(view, q)
            if selected is None:
                verdict = "unselected"
            else:
                answer = _read(view, q, selected, mode)
                verdict = grade(q, answer, mode)
                if encode(answer) != encode(_read(view, q, selected, mode)):
                    verdict = "unstable"
        except Exception as ex:
            verdict = "error"
            answer = dict(error=type(ex).__name__)
        counts[verdict] += 1
        if q["expected"] is not None:
            for pair in q["expected"]["pairs"]:
                positions[pair["status"] + "/" + verdict] += 1
        records.append(dict(key=q["key"], grade=verdict, answer=answer))
    if reverse:
        records.reverse()
    return dict(inventory=inventory(questions), counts=counts, positions=positions, rows=records,
                rowsSha256=digest(records))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    p.add_argument("output", type=Path)
    p.add_argument("--fixtures", type=Path)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--verify", type=Path)
    args = p.parse_args()
    manifest = public(args.fixtures) if args.fixtures else dict(questions=hand())
    questions = manifest["questions"]
    if args.mode == "freeze":
        result = dict(manifest, inventory=inventory(questions))
    else:
        result = run(questions, args.mode, root=args.fixtures, reverse=args.reverse)
    data = encode(result)
    with args.output.open("xb") as out:
        out.write(data)
    print(json.dumps({k: v for k, v in result.items() if k in {"inventory", "counts", "positions", "rowsSha256"}},
                     sort_keys=True))
    if args.verify and data != args.verify.read_bytes():
        raise ValueError("answers differ")


if __name__ == "__main__":
    main()
