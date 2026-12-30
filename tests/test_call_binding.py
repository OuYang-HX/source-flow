"""Python argument shape at an exact source call. All snippets remain plain text."""
import json
from types import SimpleNamespace
import unittest

from jstring import Inspector
from jstring.call_binding import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def direct(source, span, fact="call_binding"):
    assert fact == "call_binding"
    file = "paper.py"
    ev = Inspector({file: source}).evaluator
    node = ev.exact_node(file, *span)
    if node is None:
        return dict(contract="unknown", complete=False, reasons=["no exact selection"])
    return describe(TypedCalls(ev), file, node, SimpleNamespace(node=enclosing(node), lang="python"))


def binding(signature, actuals, prefix=""):
    header = prefix + f"def paint({signature}): return 1\n"
    call = "paint(" + actuals + ")"
    source = header + call
    return direct(source, (len(header.encode()), len(source.encode())))


class PythonCallBinding(unittest.TestCase):
    def test_frozen_independent_vectors(self):
        from evaluation.quality.call_binding import assess
        result = assess("call_binding", direct)
        self.assertEqual(result["inventory"]["sha256"],
                         "5b894c7d18d064f8ec8c38731ac246bf0a4c2cf4f2fa75a25148a510a555c9b0")
        self.assertEqual(result["outcomes"], {"conditional": 56, "protected": 30})

    def test_keywords_after_positional_expansion(self):
        data = binding("x, y=2, /, z=4, *, tint", "tint=7, *(3,), **{'z':1}")
        self.assertTrue(data["complete"])
        self.assertEqual(data["contract"], "compatible")
        self.assertTrue(data["assumptions"])
        self.assertEqual([a["writtenIndex"] for a in data["arguments"]], [1, 0, 2])
        self.assertEqual([a["parameter"] for a in data["arguments"]], [0, 3, 2])
        self.assertEqual([p["binding"] for p in data["parameters"]], ["bound", "default", "bound", "bound"])
        self.assertEqual([p["required"] for p in data["parameters"]], [True, False, False, True])
        self.assertEqual([p["arguments"] for p in data["parameters"]], [[0], [], [2], [1]])

    def test_keyword_names_and_runtime_mapping_keys_are_distinct(self):
        self.assertEqual(binding("K", "K=3")["contract"], "compatible")
        mapped = binding("K", "**{'K':3}")
        self.assertEqual(mapped["issues"], ["missingRequired", "unexpectedKeyword"])
        variadic = binding("x, /, *more, **meta", "1, *(2,), **{'x':3, 'tone level':4}")
        self.assertEqual([a["parameter"] for a in variadic["arguments"]], [0, 1, 2, 2])
        self.assertEqual(variadic["parameters"][2]["binding"], "collected")

    def test_mapping_overwrite_keeps_first_key_order_and_last_value_site(self):
        header = "def paint(色, 量): return 1\n"
        text = header + "paint(**{'色': 1, '量': 2, '色': 37})"
        raw = text.encode()
        data = direct(text, (len(header.encode()), len(raw)))
        self.assertEqual((data["written"], data["keywords"], data["replaced"]), (1, 2, 1))
        self.assertEqual(data["issues"], [])
        self.assertEqual([a["parameter"] for a in data["arguments"]], [0, 1])
        first = data["arguments"][0]
        self.assertEqual(first["line"], 2)
        self.assertEqual(first["byteOffset"], dict(start=raw.index(b"37"), end=raw.index(b"37") + 2))
        self.assertEqual(first["key"]["byteOffset"]["start"], raw.rindex("'色'".encode()))

    def test_multiple_sources_target_the_same_slot_at_distinct_stages(self):
        for expr, stage, issue in (
            ("x=1, x=2", "syntax", "duplicateKeyword"),
            ("x=1, **{'x': 2}", "expansion", "duplicateKeyword"),
            ("**{'x': 2}, **{'x': 1}", "expansion", "duplicateKeyword"),
            ("x=1, *(2,)", "binding", "duplicateBinding"),
            ("1, **{'x': 2}", "binding", "duplicateBinding"),
        ):
            with self.subTest(expr=expr):
                row = binding("x, **rest", expr)
                self.assertEqual((row["stage"], row["issues"]), (stage, [issue]))
                self.assertEqual(row["contract"], "incompatible")
                if stage != "binding":
                    self.assertEqual([a["parameter"] for a in row["arguments"]], [None, None])

    def test_positional_only_slot_and_required_keyword_only_slot(self):
        row = binding("first, /, *, last", "first=1, extra=2")
        self.assertEqual(row["issues"], ["missingRequired", "positionalOnlyKeyword", "unexpectedKeyword"])
        self.assertEqual([p["kind"] for p in row["parameters"]], ["positional-only", "keyword-only"])
        self.assertEqual([a["issue"] for a in row["arguments"]], ["positionalOnlyKeyword", "unexpectedKeyword"])

    def test_no_inference_from_dynamic_unpacking_or_callable_names(self):
        for expr in ("*other", "**other", "**{attr: 1}", "*(1, *rest)", "1, **other",
                     "**{'x': 2, **other}", "x=5, *other", "**{1: 2}", "**dict(x=1)"):
            with self.subTest(expr=expr):
                row = binding("x", expr)
                self.assertFalse(row["complete"])
                self.assertTrue(row["reasons"])
                self.assertEqual(row["contract"], "unknown")
                self.assertFalse(row["issues"] or row["arguments"])
        for head in ("def paint(x): return 1\n", "@style\n", "from other import paint\n"):
            with self.subTest(head=head):
                self.assertFalse(binding("x", "x=3", head)["complete"])

    def test_capacity_is_checked_before_merging(self):
        for count in (64, 65):
            with self.subTest(count=count):
                data = binding("x", "**{" + "'x':1," * count + "}")
                self.assertEqual(data["complete"], count == 64)
                if data["complete"]:
                    self.assertEqual(data["replaced"], 63)
                else:
                    self.assertEqual(data["contract"], "unknown")

    def test_evidence_does_not_emit_actual_or_identifier_text(self):
        row = binding("violetBrush", "violetBrush='cyan-chip'")
        self.assertTrue(row["complete"])
        for term in ("violetBrush", "cyan-chip"):
            self.assertNotIn(term, json.dumps(row))

    def test_same_spelling_across_modules_is_isolated(self):
        prefix = "def set_scale(x=1): return x\n"
        text = prefix + "set_scale()"
        ev = Inspector({"a.py": text, "b.py": text + "\nset_scale.__defaults__=()\n"}).evaluator
        resolver = TypedCalls(ev)
        for file in ("a.py", "b.py", "a.py"):
            node = ev.exact_node(file, len(prefix), len(text))
            unit = SimpleNamespace(node=enclosing(node), lang="python")
            row = describe(resolver, file, node, unit)
            self.assertEqual(row["complete"], file == "a.py")
            row["arguments"].append("changed")
            self.assertNotIn("changed", describe(resolver, file, node, unit)["arguments"])


def target_vectors():
    """Previously frozen, independent of the direct-call vectors and the public replay."""
    cases = []

    def add(family, tag, text, direction="protected", receiver=None, issues=""):
        head, tail = text.split("«")
        call, suffix = tail.split("»")
        cases.append(dict(family=family, tag=tag, source=head + call + suffix + "\n",
                          span=[len(head.encode()), len((head + call).encode())],
                          direction=direction, implicit=receiver, issues=sorted(issues.split())))

    target = "def sketch(x, /, *, ink): return x\n"
    ok, bad = "«sketch(2, ink=5)»", "«sketch(x=2)»"
    identity = "def keep(item): return item\n"
    candidate = identity + "@keep\n" + target
    add("ordinary", "ok", target + ok, "compatible", 0)
    add("ordinary", "bad", target + bad, "incompatible", 0, "positionalOnlyKeyword missingRequired")
    add("identity", "ok", candidate + ok, "compatible", 0)
    add("identity", "bad", candidate + bad, "incompatible", 0, "positionalOnlyKeyword missingRequired")
    add("identity", "multiple", identity + "@keep\n@keep\n" + target + ok, "compatible", 0)
    add("identity", "multipleReject", identity + "@keep\n@keep\n" + target + "«sketch(2, 3)»",
        "incompatible", 0, "tooManyPositional missingRequired")
    add("identity", "documented", 'def carry(value):\n    "same"\n    return value\n@carry\n' + target + ok,
        "compatible", 0)
    add("identity", "positionalOnly", "def carry(value, /): return value\n@carry\n" + target + ok,
        "compatible", 0)
    add("identity", "bodyCall", candidate + "def demo(): return " + ok, "compatible", 0)
    for tag, source in (
        ("shadowedCaller", candidate + "def demo(sketch): return " + ok),
        ("mutation", 'def keep(item):\n    item.__kwdefaults__={"ink": 1}\n    return item\n@keep\n' + target + bad),
        ("replace", "def dots(y): return y\ndef keep(item): return dots\n@keep\n" + target + ok),
        ("wrapper", "def keep(item):\n    def inner(z): return item(z,ink=2)\n    return inner\n@keep\n" + target + ok),
        ("replacementClosure", "def keep(item): return lambda x: x\n@keep\n" + target + ok),
        ("factory", "def build(): return lambda f:f\n@build()\n" + target + ok),
        ("method", "@board.keep\n" + target + ok),
        ("extraLayer", identity + "@keep\n@paint\n" + target + ok),
        ("alias", identity + "alias=keep\n@alias\n" + target + ok),
        ("mutationLocal", identity + "keep=other\n@keep\n" + target + ok),
        ("conditional", "def keep(item): return item if flag else None\n@keep\n" + target + ok),
        ("async", "async def keep(item): return item\n@keep\n" + target + ok),
        ("yield", "def keep(item): yield item\n@keep\n" + target + ok),
        ("unboundBefore", "@keep\n" + target + identity + ok),
        ("mutatedTarget", candidate + "sketch=lambda a:a\n" + ok),
        ("wrongArity", "def keep(*,item): return item\n@keep\n" + target + ok),
        ("retained", "def keep(item):\n    saved.append(item)\n    return item\n@keep\n" + target + ok),
    ):
        add("identity", tag, source)

    classic = "class Canvas:\n    def point(owner, x, *, ink=1): return x\n"
    created, method = "view=Canvas()\n", "«view.point(2)»"
    add("receiver", "inline", classic + "«Canvas().point(2)»", "compatible", 1)
    add("receiver", "local", classic + created + method, "compatible", 1)
    add("receiver", "localInBody", classic + "def demo():\n    view=Canvas()\n    return " + method, "compatible", 1)
    add("receiver", "unbound", classic + "«Canvas.point(2)»", "incompatible", 0, "missingRequired")
    add("receiver", "explicit", classic + created + "«Canvas.point(view,2)»", "compatible", 0)
    add("receiver", "extra", classic + created + "«view.point(2, 3)»", "incompatible", 1, "tooManyPositional")
    add("receiver", "duplicateFirst", classic + created + "«view.point(2, owner=1)»",
        "incompatible", 1, "duplicateBinding")
    add("receiver", "notSelf", "class Paint:\n    def pick(frame, /, width): return width\n«Paint().pick(width=3)»",
        "compatible", 1)
    add("receiver", "missing", "class Paint:\n    def pick(frame, *, width): return width\n«Paint().pick()»",
        "incompatible", 1, "missingRequired")
    add("receiver", "firstOnlyKeyword", "class Paint:\n    def pick(*, width): return width\n«Paint().pick(width=1)»",
        "incompatible", 1, "tooManyPositional")
    for tag, source in (
        ("static", "class Paint:\n    @staticmethod\n    def pick(width): return width\n«Paint().pick(2)»"),
        ("classmethod", "class Paint:\n    @classmethod\n    def pick(cls, width): return width\n«Paint().pick(2)»"),
        ("decorated", "class Paint:\n    @helper\n    def pick(owner,width): return width\n«Paint().pick(2)»"),
        ("rebind", classic + created + "view=other\n" + method),
        ("replace", classic + created + "view.point=other\n" + method),
        ("replaceType", classic + created + "Canvas.point=other\n" + method),
        ("escape", classic + created + "remember(view)\n" + method),
        ("alias", classic + created + "alias=view\nalias.point=other\n" + method),
        ("branch", classic + "view=Canvas() if flag else other\n" + method),
        ("inherited", classic + "class Sketch(Canvas): pass\nview=Sketch()\n" + method),
        ("metaclass", classic.replace("Canvas:", "Canvas(metaclass=Custom):") + created + method),
        ("dynamic", classic + "    def __getattribute__(owner, key): return other\n" + created + method),
        ("new", classic + "    def __new__(cls): return other\n" + created + method),
        ("init", classic + "    def __init__(owner): owner.point=other\n" + created + method),
        ("property", classic.replace("    def point(owner, x, *, ink=1): return x",
                                     "    @property\n    def point(owner): return other") + created + method),
    ):
        add("receiver", tag, source)
    return cases


class PythonCallTargets(unittest.TestCase):
    def test_frozen_targets_and_evidence(self):
        import hashlib
        rows = target_vectors()
        data = json.dumps(rows, sort_keys=True, ensure_ascii=False, indent=2).encode()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "d9de2d81f3ab30bb1c88d7d818acfacaa0d379ef6c58fff94ceaf88885f1221e")
        for item in rows:
            with self.subTest(family=item["family"], tag=item["tag"]):
                answer = direct(item["source"], item["span"])
                if item["direction"] == "protected":
                    self.assertEqual(answer["contract"], "unknown")
                    self.assertTrue(answer["reasons"])
                    self.assertFalse(answer["complete"] or answer["evidence"])
                    continue
                self.assertTrue(answer["complete"] and answer["assumptions"])
                self.assertEqual(answer["contract"], item["direction"])
                self.assertEqual(answer["issues"], item["issues"])
                self.assertEqual(answer.get("implicit", 0), item["implicit"])
                self.check_evidence(item, answer)

    def check_evidence(self, item, answer):
        # Independent checks of role locations, parameter numbering and reverse links.
        source = item["source"].encode()
        start, end = item["span"]
        call = source[start:end]
        expected = [("call", call)]
        if item["family"] == "receiver":
            base, rest = call.split(b".", 1)
            name = rest.split(b"(")[0]
            owner = source.split(b"class ")[1].split(b":")[0]
            expected.extend([("declaration", name), ("class", owner)])
            if item["implicit"]:
                self.assertEqual(answer["targetKind"], "instance-method")
                self.assertEqual(answer["arguments"][0]["kind"], "receiver")
                self.assertIsNone(answer["arguments"][0]["writtenIndex"])
                expected.extend([("construction", owner + b"()"), ("receiver", base)])
            else:
                self.assertEqual(answer["targetKind"], "class-access")
        else:
            expected.append(("declaration", b"sketch"))
            if item["family"] == "identity":
                self.assertEqual(answer["targetKind"], "identity-decorated")
                for line in source.splitlines():
                    if line.startswith(b"@"):
                        expected.extend([("decorator", line[1:]),
                                         ("identity-return", b"return item" if b"item" in source else b"return value")])
        for (role, text), site in zip(expected, answer["evidence"], strict=True):
            span = site["byteOffset"]
            self.assertEqual((site["role"], site["file"]), (role, "paper.py"))
            self.assertEqual(source[span["start"]:span["end"]], text)
            self.assertEqual(site["line"], source[:span["start"]].count(b"\n") + 1)
        vector = {"bad": [None], "multipleReject": [0, None], "unbound": [0], "extra": [0, 1, None],
                  "duplicateFirst": [0, 1, 0], "missing": [0], "firstOnlyKeyword": [None, 0]}
        slots = vector.get(item["tag"], [0, 1])
        self.assertEqual([a["parameter"] for a in answer["arguments"]], slots)
        for i, param in enumerate(answer["parameters"]):
            self.assertEqual(param["arguments"], [j for j, slot in enumerate(slots) if slot == i])

    def test_definition_time_rebinding_is_open(self):
        for head, call in (
            ("def keep(f): return f\n@keep\ndef paint(x): return x\ndef reset(y=(paint:=2)): return y\n", "paint(1)"),
            ("class Board:\n    def paint(me,x): return x\ndef reset(y=(Board:=2)): return y\n", "Board().paint(1)"),
            ("class Board:\n    def paint(me,x): return x\n    def reset(me,y=(paint:=2)): return y\n", "Board().paint(1)"),
            ("class Board:\n    def paint(me,x): return x\nreturn ", "Board().paint(1)"),
        ):
            with self.subTest(head=head):
                answer = direct(head + call, (len(head), len(head + call)))
                self.assertEqual(answer["contract"], "unknown")
