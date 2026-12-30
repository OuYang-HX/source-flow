"""Position-only Java method facts on empty classroom declarations."""
import json
import unittest

from evaluation.quality import serialization_methods as oracle
from jstring.inspection import Inspector
from jstring.serialization_methods import describe


_FILE = "Figure.java"
_HEAD = "final class Figure implements java.io.Serializable"


def _query(view, *, at_name=False):
    root = view.evaluator.root_of(_FILE)
    record = next(n for n in root.named_children if n.type == "class_declaration")
    node = record.child_by_field_name("name") if at_name else record
    return describe(view._ensure_flow(), _FILE, node, view._unit(root, "java"))


def _ask(body="", head=_HEAD, prefix="", *, at_name=False):
    return _query(Inspector({_FILE: prefix + head + " {\n" + body + "\n}\n"}), at_name=at_name)


def _slice(source, location):
    bounds = location["byteOffset"]
    return source.encode()[bounds["start"]:bounds["end"]].decode()


class SerializationMethodsTest(unittest.TestCase):
    def assertUnknown(self, answer):
        self.assertFalse(answer["complete"])
        self.assertEqual(answer["status"], "unknown")
        self.assertEqual(answer["rows"], [])
        self.assertIsNone(answer["declaration"])
        self.assertIsNone(answer["marker"])
        self.assertTrue(answer["reasons"])

    def test_defaults_independent_of_substitution(self):
        empty = _ask()
        self.assertEqual(empty["status"], "default")
        self.assertEqual([r["status"] for r in empty["rows"]],
                         ["default", "default", "absent", "absent", "absent"])
        explicit = _ask("Object writeReplace() {return this;} public java.lang.Object readResolve() {return null;}")
        self.assertEqual(explicit["status"], "explicit")
        self.assertEqual([r["status"] for r in explicit["rows"]],
                         ["default", "default", "absent", "declared", "declared"])

    def test_invalid_names_and_markers_do_not_create_a_match(self):
        result = _ask("@java.io.Serial public static int readObject(int width) {return 0;}\n"
                      "private void readObject(java.io.ObjectInput paper) {}\n"
                      "private String writeReplace() {return null;}")
        self.assertEqual(result["status"], "default")
        row = result["rows"][1]
        self.assertIsNone(row["matched"])
        self.assertEqual(row["status"], "default")
        self.assertEqual([r["mismatches"] for r in row["nonmatching"]],
                         [["static", "access", "result", "parameters"], ["parameters"]])
        self.assertIsNotNone(row["nonmatching"][0]["annotation"])
        self.assertEqual(result["rows"][3]["nonmatching"][0]["mismatches"], ["result"])

    def test_qualified_and_simple_type_identity(self):
        source = ("import java.io.Serializable;\nimport java.io.ObjectOutputStream;\nimport java.io.Serial;\n"
                  "import java.io.IOException;\n")
        report = _ask("@Serial private final void writeObject(final ObjectOutputStream paper) throws IOException {}\n"
                      "private void readObject(java.io.ObjectInputStream other) "
                      "throws java.lang.ClassNotFoundException, java.io.IOException {}",
                      head="public final class Figure implements Serializable", prefix=source)
        self.assertEqual([r["status"] for r in report["rows"][:2]], ["declared", "declared"])
        self.assertUnknown(_ask("private void writeObject(ObjectOutputStream paper) {}"))
        self.assertUnknown(_ask("private void writeObject(java.io.ObjectOutputStream paper) throws Exception {}"))

    def test_ordinary_overload_alongside_match(self):
        report = _ask("private void writeObject(java.io.ObjectOutputStream first) {}\n"
                      "private void writeObject(int... lengths) {}\n"
                      "private void writeObject(java.io.OutputStream extra) {}\n"
                      "private void writeObject(int side, int shade) {}")
        row = report["rows"][0]
        self.assertEqual(row["status"], "declared")
        self.assertEqual(len(row["nonmatching"]), 3)
        self.assertTrue(all(other["mismatches"] == ["parameters"] for other in row["nonmatching"]))

    def test_duplicate_canonical_signatures_refused(self):
        for first, second in (
            ("int[] size", "int... measures"),
            ("int size[]", "int[] lengths"),
            ("java.lang.Object hue", "Object note"),
            ("final java.io.ObjectInputStream channel", "ObjectInputStream stream"),
        ):
            with self.subTest(first=first):
                self.assertUnknown(_ask(f"private void readObject({first}) {{}} "
                                        f"public static int readObject({second}) {{return 0;}}",
                                        prefix="import java.io.ObjectInputStream;\n"))

    def test_no_shadow_or_inherited_guess(self):
        for head in ("class Figure implements java.io.Serializable",
                     "final class Figure extends Object implements java.io.Serializable",
                     "final class Figure implements Serializable",
                     "final class Figure implements java.io.Externalizable",
                     "final class Figure implements java.io.Serializable, Runnable",
                     "final class java implements java.io.Serializable"):
            with self.subTest(head=head):
                self.assertUnknown(_ask(head=head))
        for prefix in ("import java.io.*;\n", "import other.Object;\n", "package drawing;\n"):
            self.assertUnknown(_ask(prefix=prefix))
        self.assertUnknown(_ask("static final class ObjectInputStream {}"))
        self.assertUnknown(_ask("Object readResolve() { int shade = 1; return null; }"))

    def test_coordinates_no_identifier_disclosure(self):
        method = "@java.io.Serial private void writeObject(java.io.ObjectOutputStream palette) {}"
        source = "// 画布\r\n" + _HEAD + " {\r\n  " + method + "\r\n}\r\n"
        view = Inspector({_FILE: source})
        result = _query(view, at_name=True)
        self.assertEqual(result["rows"], _query(view)["rows"])
        self.assertEqual(_slice(source, result["declaration"]), "Figure")
        self.assertEqual(_slice(source, result["marker"]), "java.io.Serializable")
        match = result["rows"][0]["matched"]
        self.assertEqual(_slice(source, match["method"]), method)
        self.assertEqual(_slice(source, match["site"]), "writeObject")
        self.assertEqual(_slice(source, match["annotation"]), "@java.io.Serial")
        self.assertEqual(match["site"]["line"], 3)
        for spelling in ("Figure", "java.io", "Serializable", "writeObject", "palette", "ObjectOutputStream"):
            self.assertNotIn(spelling, json.dumps(result))

    def test_snapshot_identity_and_complete_input(self):
        source = _HEAD + " { private void readObjectNoData() {} }\n"
        view = Inspector({_FILE: source})
        root = view.evaluator.root_of(_FILE)
        record = root.named_children[0]
        result = _query(view)
        self.assertEqual(result["rows"][2]["status"], "declared")
        result["rows"][2]["matched"]["site"].clear()
        self.assertIn("byteOffset", _query(view)["rows"][2]["matched"]["site"])
        changed = view.updated({_FILE: source.replace("private", "public ")})
        self.assertEqual(_query(changed)["rows"][2]["status"], "absent")
        unit = changed._unit(changed.evaluator.root_of(_FILE), "java")
        self.assertUnknown(describe(changed._ensure_flow(), _FILE, record, unit))
        self.assertUnknown(_query(view.updated({_FILE: source, "Grid.java": "final class Grid {}"})))
        self.assertUnknown(_query(view.updated({_FILE: source, "Grid.java": "class Grid {"})))
        method = record.child_by_field_name("body").named_children[0]
        self.assertUnknown(describe(view._ensure_flow(), _FILE, method.child_by_field_name("name"),
                                    view._unit(root, "java")))

    def test_bounded_classes_and_signatures(self):
        def methods(n):
            return "".join(f"void draw{i}() {{}}\n" for i in range(n))

        self.assertTrue(_ask(methods(32))["complete"])
        self.assertUnknown(_ask(methods(33)))
        self.assertUnknown(_ask("/*" + "x" * 16384 + "*/"))
        self.assertUnknown(_ask(";" * 4100))
        for count, expected in ((8, True), (9, False)):
            values = ", ".join(f"int scale{i}" for i in range(count))
            answer = _ask(f"private void readObject({values}) {{}}")
            self.assertEqual(answer["complete"], expected)

    def test_registration(self):
        data = oracle.register()
        report = oracle.replay(data, "typed")
        self.assertEqual(report["counts"], dict(rowExact=430, explicitExact=37, defaultExact=49, unknownExact=35))
        self.assertEqual(report, oracle.replay(data, "typed", reverse=True))


if __name__ == "__main__":
    unittest.main()
