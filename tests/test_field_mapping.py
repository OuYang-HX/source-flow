"""Bounded record correspondence tests. Every example is inert source text."""

from __future__ import annotations

from dataclasses import replace
from itertools import product
from unittest import TestCase

from jstring import Inspector
from jstring.field_mapping import FieldMappingContract, describe, validate_fields
from jstring.predicates import parts

_SINGLE = (("r", "wide", -2, 2),)
_PY = 'def bend(p):\n    return {"wide": p["r"]}\n'


def _view(source, ext="py", rows=_SINGLE, other=False):
    file = "Board." + ext
    inputs = {file: source}
    if other:
        inputs["Extra." + ext] = source
    view = Inspector(inputs)
    ev = view.evaluator
    node = next(
        t for t in parts(ev.root_of(file)) if t.type in {"function_definition", "function_declaration"}
    )
    unit = view._unit(node, ev.language_of(file))
    return (view._ensure_flow(), file, node, unit), FieldMappingContract(file, node, rows)


def _reply(*args, **kwargs):
    scope, c = _view(*args, **kwargs)
    return describe(*scope, contract=c)


class FieldMappingTests(TestCase):
    def check_unknown(self, answer):
        self.assertIs(answer["complete"], False)
        self.assertTrue(answer["reasons"])
        self.assertEqual(answer["comparison"], "unknown")
        self.assertEqual(answer["fields"], [])
        self.assertEqual(answer["missing"], [])
        self.assertEqual(answer["assumptions"], [])
        for name in ("witness", "parameter", "expression", "shape"):
            self.assertIsNone(answer[name])

    def test_identity_source_and_result_isolation(self):
        source = '// 画布\nfunction move(sheet) { const image = sheet; const hue = image["tint"]; return {color:hue}; }\n'
        scope, c = _view(source, "js", (("tint", "color", -1, 9),))
        answer = describe(*scope, contract=c)
        self.assertEqual(answer["comparison"], "equivalent")
        self.assertEqual(len(answer["fields"][0]["via"]), 2)
        self.assertNotIn("tint", str(answer))
        answer["fields"][0]["via"].clear()
        self.assertEqual(len(describe(*scope, contract=c)["fields"][0]["via"]), 2)
        self.check_unknown(describe(*scope))
        _, other = _view(source, "js", c.fields)
        self.check_unknown(describe(*scope, contract=other))
        self.check_unknown(describe(*scope, contract=replace(c, file="other.js")))
        self.check_unknown(_reply(_PY, other=True))

    def test_contract(self):
        for rows in (
            (),
            list(_SINGLE),
            (("r", True, 0, 1),),
            (("r", 1, 0, 1),),
            (("r", "a", True, 1),),
            (("r", "a", -2, 2**53),),
            (("r", "a", 2, 1),),
            (("r", "a", 0, 1), ("b", 1, 0, 1)),
            (("r", "a", 0, 1), ("r", "b", 0, 1)),
            (("r", "a", 0, 1), ("b", "a", 0, 1)),
            (("r", "a", 0, 1), ("b", "__proto__", 0, 1)),
            tuple(("n" + str(i), i, 0, 1) for i in range(9)),
        ):
            with self.assertRaises(ValueError):
                validate_fields(rows)
            self.check_unknown(_reply(_PY, rows=rows))

    def test_constant_and_schema(self):
        a = _reply("def frame(shape):\n    return {'wide': -2}\n")
        self.assertEqual(
            a["witness"], dict(cause="value", field=0, target=0, inputs=[-1], expected=-1, actual=-2)
        )
        b = _reply("def frame(shape):\n    return {}\n")
        self.assertEqual(b["witness"]["cause"], "missing")
        c = _reply("def frame(shape):\n    return [-1, shape['r']]\n", rows=(("r", 0, -1, -1),))
        self.assertEqual(c["witness"]["cause"], "extra")
        d = _reply("def frame(shape):\n    return (shape['r'],)\n", rows=(("r", 0, -2, 2),))
        self.assertEqual(d["comparison"], "equivalent")

    def test_scope_and_bindings(self):
        for body in (
            'color = color\n    return {"wide": color}',
            'q = p\n    p = q\n    return {"wide": p["r"]}',
            'q = p\n    return {"wide": q}',
            'if p["r"]:\n        return {"wide": 1}\n    return {"wide": 2}',
            'return {"wide": p["r"] if p["r"] else 1}',
            'return {"wide": p["r",]}',
            'return {"wide": True}',
            'return {"wide": 0e1}',
            'return {"wide": p["r"]}\n    x = 2',
        ):
            self.check_unknown(_reply("def bend(p):\n    " + body + "\n"))
        self.check_unknown(_reply("def bend(p):\n    return {'wide': 0}\n" + _PY))

    def test_declared_script_types(self):
        for ext in ("ts", "tsx"):

            def result(annotation):
                return _reply("function move(p: " + annotation + ") { return {wide: p.r}; }\n", ext)

            self.assertEqual(result("{r: number}")["comparison"], "equivalent")
            for annotation in (
                "{r?: number}",
                "{r: string}",
                "{r: number, t: number}",
                "{r: number, r: number}",
                "{readonly r: number}",
                "unknown",
                "Shape",
            ):
                self.check_unknown(result(annotation))

    def test_script_boundaries(self):
        for body in (
            "const x = y; const y = p.r; return {wide: x};",
            "let x = p.r; return {wide: x};",
            "return {wide: p?.r};",
            "return {wide: p.r, 'wide': p.r};",
            "return {wide: p.r.toFixed};",
            "return {wide: p.prototype};",
            "return {wide: -0};",
            "return {wide: 01};",
            "return {wide: null};",
            "return { [p.r]: 1 };",
            "return {get wide() {return p.r;}};",
            "return {__proto__: p, wide: p.r};",
            "return\n {wide: p.r};",
        ):
            self.check_unknown(_reply("function draw(p) {" + body + "}\n", "js"))
        self.check_unknown(_reply("function slot(p) { return [, p.r]; }\n", "js", (("r", 0, 0, 1),)))

    def test_budget_and_non_enumeration(self):
        n = (1 << 53) - 1
        roles = tuple(("tone" + str(i), i, -n, n) for i in range(8))
        source = (
            "function shade(w) { return [" + ", ".join("w.tone" + str(7 - i) for i in range(8)) + "]; }\n"
        )
        scope, c = _view(source, "js", roles)
        a = describe(*scope, contract=c)
        self.assertEqual(a["witness"]["inputs"], [-n] * 7 + [1 - n])
        self.assertEqual(a["witness"]["target"], 0)
        self.assertLess(a["work"], 8192)
        self.assertEqual(describe(*scope, contract=c, max_work=a["work"]), a)
        for cap in (a["work"] - 1, 1, 0, False, None, 8193):
            self.check_unknown(describe(*scope, contract=c, max_work=cap))
        self.check_unknown(_reply("#" + "x" * 16384 + "\n" + _PY))

    def test_full_two_role_boxes(self):
        from jstring.field_mapping import _compare

        bounds = [(lo, hi) for lo in (-1, 0, 1) for hi in (-1, 0, 1) if lo <= hi]
        for box in product(bounds, repeat=2):
            inputs = list(product(*(range(lo, hi + 1) for lo, hi in box)))
            roles = tuple((str(i), i, *axis) for i, axis in enumerate(box))
            for terms in product(range(5), repeat=2):
                rows = [
                    dict(index=i, target=i, source=t if t < 2 else None, constant=None if t < 2 else t - 3)
                    for i, t in enumerate(terms)
                ]
                expected = next(
                    (
                        (list(point), j)
                        for point in inputs
                        for j, t in enumerate(terms)
                        if (point + (-1, 0, 1))[t] != point[j]
                    ),
                    None,
                )
                missing, witness = _compare(rows, roles)
                self.assertEqual(missing, [])
                self.assertEqual(
                    None if witness is None else (witness["inputs"], witness["target"]), expected
                )
