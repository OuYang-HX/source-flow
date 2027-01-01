"""Top-level Java owners in small, inert drawing lessons."""

from unittest import TestCase
from unittest.mock import patch

from jstring.direct_calls import Unresolved
from jstring.engine import Evaluator
from jstring.result_owners import ResultOwners


def _class(ev, file, name="Studio"):
    return next(n for n in ev.root_of(file).named_children
                if n.type == "class_declaration" and n.child_by_field_name("name").text == name.encode())


def _method(owner):
    return next(n for n in owner.child_by_field_name("body").named_children
                if n.type == "method_declaration")


_FILE = "art/Studio.java"
_INK = "package color; public class Ink {}"


class ResultOwnersTest(TestCase):
    def test_declaring_file_and_parent_import_context(self):
        ev = Evaluator({
            _FILE: "package art; import tools.Brush; class Studio extends Brush { Ink show(){return null;} }",
            "art/Ink.java": "package art; class Ink {}",
            "tools/Brush.java": "package tools; public abstract class Brush extends color.Ink {}",
            "color/Ink.java": _INK,
        })
        lookup = ResultOwners(ev)
        scene = _class(ev, _FILE)
        method = _method(scene)
        self.assertEqual(lookup.owner(_FILE, method), scene)
        self.assertRaises(Unresolved, lookup.owner, "art/Ink.java", method)
        chain = lookup.lineage(scene)
        self.assertEqual(tuple(map(lookup.file_of, chain)), (_FILE, "tools/Brush.java", "color/Ink.java"))
        self.assertIs(lookup.lineage(scene), chain)
        self.assertEqual(lookup.lineage(chain[1]), chain[1:])
        self.assertEqual(lookup.resolve(scene, "Ink"), _class(ev, "art/Ink.java", "Ink"))
        self.assertEqual(lookup.resolve(scene, "color.Ink"), chain[-1])

    def test_imports(self):
        for imports in ("import color.Ink;", "import color.*; import paper.*;",
                        "import color.Ink; import paper.*;"):
            with self.subTest(imports=imports):
                ev = Evaluator({
                    _FILE: "package art; " + imports + " class Studio {}",
                    "color/Ink.java": _INK,
                    "paper/Sheet.java": "package paper; public class Sheet {}",
                })
                lookup = ResultOwners(ev)
                self.assertEqual(lookup.file_of(lookup.resolve(_class(ev, _FILE), "Ink")), "color/Ink.java")

    def test_competitors_and_missing_types(self):
        for imports in ("import color.*; import paper.*;", "import color.Ink; import paper.Ink;",
                        "import static color.Ink.*;", "import static paper.Ink.tint; import color.Ink;",
                        "import missing.Ink;", ""):
            with self.subTest(imports=imports):
                ev = Evaluator({
                    _FILE: "package art; " + imports + " class Studio {}",
                    "color/Ink.java": _INK,
                    "paper/Ink.java": "package paper; public class Ink { public static int tint; }",
                })
                with self.assertRaises(Unresolved) as caught:
                    ResultOwners(ev).resolve(_class(ev, _FILE), "Ink")
                self.assertNotIn("Ink", str(caught.exception))

    def test_ambiguous_prefix_and_shadowing(self):
        for body, spelling in (
            ("class Studio { class Ink {} }", "Ink"),
            ("class Base { class Ink {} } class Studio extends Base {}", "Ink"),
            ("class Studio { class color {} }", "color.Ink"),
            ("class color {} class Studio {}", "color.Ink"),
            ("class Studio<Ink> {}", "Ink"),
        ):
            ev = Evaluator({_FILE: "package art; import color.Ink; " + body, "color/Ink.java": _INK})
            self.assertRaises(Unresolved, ResultOwners(ev).resolve, _class(ev, _FILE), spelling)
        ev = Evaluator({_FILE: "package art; class Studio {}",
                        "paint/box.java": "package paint; public class box {}",
                        "paint/box/Ink.java": "package paint.box; public class Ink {}"})
        self.assertRaises(Unresolved, ResultOwners(ev).resolve, _class(ev, _FILE), "paint.box.Ink")

    def test_unsupported_targets_and_ancestry(self):
        for declaration in ("interface Ink {}", "class Ink<T> {}", "class Ink {} class Ink {}",
                            "class Ink extends Tint {}", "class Ink extends Tint {} class Tint extends Ink {}",
                            "class Ink implements Mark {} interface Mark {}",
                            "class Ink extends Tint<Ink> {} class Tint<T> {}"):
            with self.subTest(declaration=declaration):
                ev = Evaluator({_FILE: "class Studio {} " + declaration})
                self.assertRaises(Unresolved, ResultOwners(ev).resolve, _class(ev, _FILE), "Ink")

    def test_method_type_parameter_and_nested_method(self):
        ev = Evaluator({_FILE: "class Studio { <Ink> Ink draw(Ink x){return x;} "
                               "class Brush { void paint() {} } }"})
        scene = _class(ev, _FILE)
        brush = scene.child_by_field_name("body").named_children[-1]
        lookup = ResultOwners(ev)
        for owner in (scene, brush):
            self.assertRaises(Unresolved, lookup.owner, _FILE, _method(owner))

    def test_cached_parent_still_counts_toward_depth(self):
        source = "class Hue0 {} " + " ".join(f"class Hue{i} extends Hue{i-1} {{}}" for i in range(1, 9))
        ev = Evaluator({_FILE: source})
        lookup = ResultOwners(ev)
        self.assertEqual(len(lookup.lineage(_class(ev, _FILE, "Hue7"))), 8)
        self.assertRaises(Unresolved, lookup.lineage, _class(ev, _FILE, "Hue8"))

    def test_limits_and_snapshot_identity(self):
        ev = Evaluator({_FILE: "class Studio { void draw() {} }"})
        owner = _class(ev, _FILE)
        lookup = ResultOwners(ev)
        self.assertRaises(Unresolved, lookup.owner, _FILE,
                          _method(_class(Evaluator({_FILE: "class Studio { void draw() {} }"}), _FILE)))
        for limit in ("_FILES", "_NAMES"):
            with patch("jstring.result_owners." + limit, 0):
                limited = ResultOwners(ev)
                for _ in range(2):
                    self.assertRaises(Unresolved, limited.file_of, owner)
