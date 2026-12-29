"""Frozen Go shift examples. Read source text without building or running it."""
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
import json

import tree_sitter_go
from tree_sitter import Language, Parser


CORPUS_HASH = "70a7ad9bda27fbec3158013b42ca0cc7afba3a46e53f668b85dec86ee492dd7d"
FILE = "Grid.go"


@dataclass(frozen=True)
class Example:
    family: str
    files: dict[str, str]
    span: tuple[int, int]
    operator: str
    bits: int | None
    count: int | tuple[int, int] | None


def example(family, params, result, body, bits=None, count=None, *, decl="", sibling=None):
    before, selected, after = body.split("@")
    head = "package ui\n// 布局\n" + decl + f"func place({params}) {result} {{\n    " + before
    files = {FILE: head + selected + after + "\n}\n"}
    if sibling:
        files["Width.go"] = "package ui\n" + sibling + "\n"
    start = len(head.encode())
    op, = [part for part in selected.split() if part in {"<<", ">>", "<<=", ">>="}]
    return Example(family, files, (start, start + len(selected.encode())), op, bits, count)


def corpus():
    rows = []
    for prefix in ("int", "uint"):
        for width in (8, 16, 32, 64):
            name = prefix + str(width)
            rows.append(example("parameter", "x " + name, name,
                                f"return @x << {width - 1}@", width, width - 1))
            rows.append(example("compound", "x " + name, name,
                                f"@x >>= {width}@; return x", width, width))
    rows.extend([
        example("shared_type", "x, y uint16", "uint16", "return @(x + y) >> 17@", 16, 17),
        example("byte", "x byte", "byte", "return @x >> 0@", 8, 0),
        example("rune", "x rune", "rune", "return @x << 32@", 32, 32),
        example("named", "x Pixel", "Pixel", "return @x << 8@", 8, 8, decl="type Pixel uint8\n"),
        example("alias", "x Band", "Band", "return @x >> 15@", 16, 15,
                decl="type (Span uint16; Band = Span)\n"),
        example("cross_file", "x Tile", "Tile", "return @x << Cap@", 32, 34,
                sibling="type Tile = uint32\nconst Cap = 17 * 2"),
        example("named_count", "x Pixel, n Gap", "Pixel", "return @x >> n@", 16, (0, 255),
                decl="type Pixel uint16\ntype Gap uint8\n"),
        example("local_type", "", "uint16",
                "type Cell uint16; var x Cell = 4; @x <<= 16@; return uint16(x)", 16, 16),
        example("inferred_copy", "x uint32", "uint32",
                "y := x; z := y + 1; @z >>= 31@; return z", 32, 31),
        example("local_implicit", "", "int8",
                "var n = int8(4); var v int8 = 9; return @v << n@", 8, 4),
        example("count_local_int", "x uint64", "uint64",
                "k := 65; @x >>= k@; return x", 64, 65),
        example("negative_variable", "x uint8", "uint8", "k := -1; return @x >> k@", 8, -1),
        example("count_signed", "x uint64, n int8", "uint64", "return @x << n@", 64, (-128, 127)),
        example("count_constant", "x int8", "int8", "const d = 0o10; return @x << d@", 8, 8),
        example("constant_math", "x uint8", "uint8",
                "const n = 3; const p = n * 2; return @x << (p + 2)@", 8, 8),
        example("return_context", "n uint8", "uint16", "return @1 << n@", 16, (0, 255)),
        example("variable_context", "n int8", "uint32",
                "var z uint32 = @2 << n@; return z", 32, (-128, 127)),
        example("assignment_context", "n uint8", "uint64",
                "var z uint64; z = @1 << n@; return z", 64, (0, 255)),
        example("cast_context", "n uint8", "int16", "return int16(@1 << n@)", 16, (0, 255)),
        example("peer_context", "n uint8, x uint16", "bool",
                "return (@1 << n@) == x", 16, (0, 255)),
        example("constant_context", "n uint8", "Tag",
                "const one = 1; return @one << n@", 8, (0, 255), decl="type Tag uint8\n"),
        example("named_conversion", "x uint32", "Badge", "return @Badge(x) >> 9@", 8, 9,
                decl="type Badge uint8\n"),
        example("typed_constant_variable_count", "n uint8", "uint16",
                "const c uint16 = 2; return @c << n@", 16, (0, 255)),
        example("typed_constant_valid", "", "uint16", "return @uint16(1) << 15@", 16, 15),
        example("typed_constant_zero", "", "uint8", "return @uint8(0) >> 12@", 8, 12),
        example("updated_operand", "x uint16", "uint16", "x += 3; return @x >> 17@", 16, 17),
        example("shadow_local", "x uint8", "uint16",
                "{ x := uint16(3); @x <<= 16@; return x }", 16, 16),
        example("explicit_import", "x uint8", "uint8", "return @x << 7@", 8, 7,
                decl='import _ "example/colors"\n'),
        # Deliberate controls include syntactically valid, ill-typed expressions.
        example("int", "x int", "int", "return @x >> 32@"),
        example("uint", "x uint", "uint", "@x >>= 64@; return x"),
        example("uintptr", "x uintptr", "uintptr", "return @x << 7@"),
        example("default_int", "", "int", "x := 3; return @x << 2@"),
        example("architecture_alias", "x Index", "Index", "return @x >> 32@", decl="type Index int\n"),
        example("architecture_count", "x uint8, n uint", "uint8", "return @x << n@"),
        example("pure_untyped_constant", "", "uint32", "return @1 << 8@"),
        example("negative_constant", "x uint8", "uint8", "return @x >> -1@"),
        example("constant_overflow", "", "uint8", "return @uint8(1) << 8@"),
        example("unrepresentable_context", "n uint8", "int8", "return @200 << n@"),
        example("unresolved", "x Tile", "Tile", "return @x >> 8@"),
        example("type_cycle", "x Tile", "Tile", "return @x >> 8@", decl="type Tile Tile\n"),
        example("generic", "x Span", "Span", "return @x >> 8@", decl="type Span interface{ ~uint8 | ~uint16 }\n"),
        example("conversion_shadow", "x uint8", "uint16",
                "uint16 := func(v uint8) uint16 { return 0 }; return @uint16(x) >> 12@"),
        example("named_import", "x m.Pixel", "m.Pixel", "return @x >> 8@",
                decl='import m "example/measure"\n'),
        example("implicit_import", "x uint8", "uint8", "return @x >> 8@",
                decl='import "example/measure"\n'),
        example("dot_import", "x uint8", "uint8", "return @x >> 8@",
                decl='import . "example/measure"\n'),
        example("mutable_count", "x uint8, b bool", "uint8",
                "n := 3; if b { n = 8 }; return @x >> n@"),
        example("function_shift", "n uint8", "uint8", "return @pixel() >> n@",
                decl="func pixel() uint8 { return 3 }\n"),
    ])
    return rows


def inventory(cases):
    parser = Parser(Language(tree_sitter_go.language()))
    for case in cases:
        roots = {name: parser.parse(text.encode()).root_node for name, text in case.files.items()}
        if any(root.has_error for root in roots.values()):
            raise ValueError(f"syntax error in {case.family}")
        node = roots[FILE].descendant_for_byte_range(*case.span)
        if (node.type not in {"binary_expression", "assignment_statement"}
                or node.byte_range != case.span or node.child_by_field_name("operator").type != case.operator):
            raise ValueError(f"invalid shift position in {case.family}")
    return json.dumps([asdict(case) for case in cases], sort_keys=True, separators=(",", ":"))


def _expected(case):
    if type(case.count) is int:
        low = high = case.count
        count = {"values": [low]}
    else:
        low, high = case.count
        count = {"intervals": [{"lower": low, "upper": high}]}
    negative = "all" if high < 0 else "none" if low >= 0 else "some"
    wide = "all" if low >= case.bits else "none" if high < case.bits else "some"
    outside = "all" if high < 0 or low >= case.bits else "none" if 0 <= low and high < case.bits else "some"
    return count, negative, wide, outside


def grade(case, report):
    if report.get("complete") is False and report.get("reasons"):
        return "abstained" if case.bits is None else "unknown"
    if report.get("complete") is not True or report.get("reasons") != []:
        return "error"
    if case.bits is None:
        return "unexpected"
    count, negative, wide, outside = _expected(case)
    actual = report.get("negative"), report.get("atLeastWidth"), report.get("outside")
    valid = (report.get("operator") == case.operator and report.get("operand", {}).get("bits") == case.bits
             and report.get("count") == count and actual == (negative, wide, outside)
             and report.get("behavior") == dict(negative="panic", atLeastWidth="defined")
             and report.get("effectiveCount") == (count if negative == "none" else None))
    return "exact" if valid else "wrong"


def query(view, case, mode):
    if mode == "public":
        answer = view.at(FILE, *case.span, facts="shifts")
        if answer["byteOffset"] != dict(start=case.span[0], end=case.span[1]):
            raise ValueError("wrong selected position")
        return answer["facts"]["shifts"]
    from jstring.dataflow import DataFlow
    from jstring.go_integers import describe
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    ev = view.evaluator
    node = ev.exact_node(FILE, *case.span)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return describe(flow, FILE, node, view._unit(enclosing(node), "go"))


def evaluate(cases, mode):
    from jstring import Inspector

    rows = []
    for case in cases:
        try:
            view = Inspector(case.files)
            result = query(view, case, mode)
            if query(view, case, mode) != result:
                raise ValueError("response changed on repeat")
            status = grade(case, result)
        except Exception as exc:
            status, result = "error", {"error": f"{type(exc).__name__}: {exc}"}
        rows.append(dict(family=case.family, operator=case.operator, span=case.span,
                         expectedBits=case.bits, grade=status, result=result))
    return dict(sha256=CORPUS_HASH, mode=mode, totals=Counter(item["grade"] for item in rows), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("inventory", "public", "candidate"))
    args = parser.parse_args()
    cases = corpus()
    payload = inventory(cases)
    if sha256(payload.encode()).hexdigest() != CORPUS_HASH:
        parser.error("manifest mismatch")
    if args.mode == "inventory":
        print(payload, end="")
    else:
        print(json.dumps(evaluate(cases, args.mode), sort_keys=True, indent=2))
