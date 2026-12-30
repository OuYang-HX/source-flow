"""Source-only C++ destructor queries over teaching declarations."""
import unittest

from evaluation.quality import destructor_dispatch as oracle
from jstring.destructor_dispatch import describe
from jstring.inspection import Inspector


_FILE = "Geometry.cpp"


def _class(source, name="Leaf"):
    view = Inspector({_FILE: source})
    root = view.evaluator.root_of(_FILE)
    start = source.encode().index(name.encode())
    node = view.evaluator.exact_node(_FILE, start, start + len(name.encode()))
    return view, node, view._unit(root, "cpp")


def _ask(source, name="Leaf"):
    view, node, unit = _class(source, name)
    return describe(view._ensure_flow(), _FILE, node, unit)


class DestructorDispatchTest(unittest.TestCase):
    def assertUnknown(self, result):
        self.assertIs(result["complete"], False)
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["reasons"])
        self.assertEqual(result["chain"], [])
        for key in ("form", "access", "writtenVirtual", "writtenOverride", "writtenFinal", "overrides", "classFinal"):
            self.assertIsNone(result[key])

    def test_implicit_across_private_inheritance(self):
        source = ("class Axis { protected: virtual ~Axis() {} };\n"
                  "class Grid : Axis { private: int width; };\n"
                  "class Leaf final : private Grid { private: int size; };")
        result = _ask(source)
        self.assertEqual(result["status"], "virtual")
        self.assertTrue(result["overrides"])
        self.assertTrue(result["classFinal"])
        self.assertFalse(result["writtenFinal"])
        self.assertFalse(result["writtenVirtual"])
        self.assertEqual([r["access"] for r in result["chain"]], ["protected", "public", "public"])
        self.assertEqual([r["form"] for r in result["chain"]], ["body", "implicit", "implicit"])
        self.assertIsNone(result["chain"][-1]["destructor"])

    def test_private_member_and_access_labels(self):
        root = _ask("class Leaf { virtual ~Leaf() = default; };")
        self.assertEqual((root["status"], root["access"]), ("virtual", "private"))
        changed = _ask("class Leaf { protected: double length; public: ~Leaf(); private: int shade; };")
        self.assertEqual((changed["form"], changed["access"]), ("declared", "public"))
        self.assertUnknown(_ask("class Root { virtual ~Root(); }; struct Leaf : Root {};"))

    def test_unrelated_method_and_comments(self):
        source = ("struct Frame { virtual void outline() const; /* virtual ~Frame(); */ };"
                  "struct Leaf : public Frame { /* override */ ~Leaf() {} };")
        result = _ask(source)
        self.assertEqual(result["status"], "nonvirtual")
        self.assertFalse(result["overrides"])
        self.assertFalse(result["writtenOverride"])
        self.assertFalse(result["chain"][0]["writtenVirtual"])

    def test_locations_with_comments_and_unicode(self):
        body = "inline virtual /* 标签 */ ~ /* gap */ Leaf() noexcept(true) { /* 空 */ }"
        source = "// 画布\nstruct Leaf { " + body + "; };"
        view, node, unit = _class(source)
        record = node.parent
        by_name = describe(view._ensure_flow(), _FILE, node, unit)
        by_record = describe(view._ensure_flow(), _FILE, record, unit)
        self.assertEqual(by_name["chain"], by_record["chain"])
        self.assertEqual(by_record["status"], "virtual")
        self.assertEqual(by_record["byteOffset"]["end"], len(source.encode()) - 1)
        location = by_name["chain"][0]["destructor"]
        offsets = location["byteOffset"]
        self.assertEqual(location["line"], 2)
        self.assertEqual(source.encode()[offsets["start"]:offsets["end"]], body.encode())

    def test_virtuality_can_start_in_the_middle(self):
        source = ("struct Axis { ~Axis() = default; };"
                  "struct Line : Axis { virtual ~Line(); };"
                  "struct Leaf : private Line { ~Leaf() final override = default; };")
        result = _ask(source)
        self.assertEqual([r["status"] for r in result["chain"]], ["nonvirtual", "virtual", "virtual"])
        self.assertEqual([r["overrides"] for r in result["chain"]], [False, False, True])
        self.assertTrue(result["writtenFinal"] and result["writtenOverride"])
        self.assertFalse(result["writtenVirtual"] or result["classFinal"])

    def test_no_cross_branch_effect(self):
        source = ("struct Shape {}; struct Disc : Shape { virtual ~Disc() {} };"
                  "struct Leaf : Shape { ~Leaf() {} };")
        result = _ask(source)
        self.assertEqual(result["status"], "nonvirtual")
        self.assertEqual(len(result["chain"]), 2)
        self.assertEqual(_ask(source, "Disc")["status"], "virtual")

    def test_invalid_or_unconfirmed_markers(self):
        for source in (
            "struct Top final {}; struct Leaf : Top {};",
            "struct Top { virtual ~Top() final = default; }; struct Leaf : Top {};",
            "struct Top { virtual void mark(); }; struct Leaf : Top { ~Leaf() override; };",
            "struct Leaf { ~Leaf() final; };",
            "struct Leaf { virtual ~Leaf() override; };",
            "struct Leaf { ~Leaf() const; };",
            "struct Leaf { ~Leaf(int); };",
            "struct Leaf { ~Leaf(); ~Leaf() = default; };",
            "struct Leaf { static ~Leaf(); };",
            "struct Leaf { ~Leaf() noexcept(false); };",
            "struct Leaf { void trace(); int trace; };",
        ):
            with self.subTest(source=source):
                self.assertUnknown(_ask(source))

    def test_snapshot_and_selection(self):
        text = "struct Base { virtual ~Base(); }; struct Leaf : Base {};"
        view, node, unit = _class(text)
        old = describe(view._ensure_flow(), _FILE, node, unit)
        self.assertEqual(old["status"], "virtual")
        old["chain"][0]["declaration"].clear()
        old["chain"].clear()
        self.assertEqual(len(describe(view._ensure_flow(), _FILE, node, unit)["chain"]), 2)
        # Exactly the same target offsets with a different base declaration.
        updated = view.updated({_FILE: text.replace("virtual", "       ")})
        new = updated.evaluator.exact_node(_FILE, *node.byte_range)
        fresh_unit = updated._unit(updated.evaluator.root_of(_FILE), "cpp")
        self.assertUnknown(describe(updated._ensure_flow(), _FILE, node, fresh_unit))
        result = describe(updated._ensure_flow(), _FILE, new, fresh_unit)
        self.assertEqual(result["status"], "nonvirtual")
        start = text.rindex("Base")
        reference = view.evaluator.exact_node(_FILE, start, start + 4)
        self.assertUnknown(describe(view._ensure_flow(), _FILE, reference, unit))
        self.assertUnknown(describe(view._ensure_flow(), _FILE, None, unit))

    def test_standalone_and_limits(self):
        self.assertUnknown(_ask("struct Leaf : Unknown {};"))
        self.assertUnknown(_ask("struct Leaf { /* \\ */ int width; };"))
        single = "struct Leaf { " + " ".join(f"int v{i};" for i in range(64)) + " };"
        self.assertTrue(_ask(single)["complete"])
        self.assertUnknown(_ask(single.replace("};", "int area; };")))
        prefix = "".join(f"struct Point{i} {{}};" for i in range(31))
        self.assertTrue(_ask(prefix + "struct Leaf {};")["complete"])
        self.assertUnknown(_ask(prefix + "struct Row {}; struct Leaf {};"))

    def test_registered_comparison(self):
        ledger = oracle.register()
        forward = oracle.replay(ledger, "typed")
        self.assertEqual(forward["counts"], dict(virtualExact=107, nonvirtualExact=30, guardExact=32))
        self.assertEqual(forward, oracle.replay(ledger, "typed", reverse=True))


if __name__ == "__main__":
    unittest.main()
