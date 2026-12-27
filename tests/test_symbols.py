import unittest

from tree_sitter import Language, Parser
import tree_sitter_java

from jstring.model import text
from jstring.symbols import Owner, Symbols


LABELS = """package ui;
public interface Labels {
    String OK = "OK", CANCEL = "Cancel";
    static String title() { return OK; }
    static String label(final String left, java.lang.String right) {
        /* compose the caption */ return left + " " + right;
    }
}
"""


class TestSymbols(unittest.TestCase):
    def load(self, app, **others):
        parser = Parser(Language(tree_sitter_java.language()))
        sources = {"App": app, "Labels": LABELS, **others}
        self.roots = {file: parser.parse(src.encode()).root_node for file, src in sources.items()}
        for file, root in self.roots.items():
            self.assertFalse(root.has_error, file)
        self.symbols = Symbols(self.roots)
        self.app = app

    def owner(self, marker="return"):
        start = self.app.encode().index(marker.encode())
        target = self.roots["App"].descendant_for_byte_range(start, start + len(marker.encode()))
        return self.symbols.owner("App", target)

    def test_declaring_scope_and_signature(self):
        self.load("""package screen; import ui.Labels;
            class App {
                static final String OK = "Continue";
                String show() { return Labels.title(); }
            }""")
        owner = self.owner()
        self.assertEqual(owner.qualified_name, "screen.App")
        labels, params, expr = self.symbols.method(owner, "Labels", "title", 0)
        self.assertEqual((labels.qualified_name, params, text(expr)), ("ui.Labels", (), "OK"))
        self.assertEqual(text(self.symbols.field(labels, None, "OK")[1]), '"OK"')
        self.assertEqual(text(self.symbols.field(owner, None, "OK")[1]), '"Continue"')
        self.assertEqual(text(self.symbols.field(owner, "ui.Labels", "CANCEL")[1]), '"Cancel"')
        _, params, expr = self.symbols.method(owner, "Labels", "label", 2)
        self.assertEqual((params, text(expr)), (("left", "right"), 'left + " " + right'))

    def test_cached_signature_still_checks_arity_and_caller_scope(self):
        self.load("""package ui;
            class App {
                String show() { return Labels.title(); }
                String hide(Other Labels) { return Labels.title(); }
            }""")
        visible = self.owner("show")
        hidden = self.owner("hide")
        first = self.symbols.method(visible, "Labels", "title", 0)
        self.assertIsInstance(first, tuple)
        self.assertIsInstance(self.symbols.method(visible, "Labels", "title", 1), str)
        self.assertIn("shadowed", self.symbols.method(hidden, "Labels", "title", 0))
        self.assertIs(self.symbols.method(visible, "Labels", "title", 0), first)

    def test_same_package_and_explicit_static_imports(self):
        self.load("""package ui; import static ui.Labels.OK; import static ui.Labels.label;
            class App { String show() { return label(OK, Labels.CANCEL); } }""")
        owner = self.owner()
        self.assertEqual(text(self.symbols.field(owner, "Labels", "CANCEL")[1]), '"Cancel"')
        self.assertEqual(text(self.symbols.field(owner, None, "OK")[1]), '"OK"')
        self.assertEqual(self.symbols.method(owner, None, "label", 2)[1], ("left", "right"))

    def test_only_returns_expression_not_a_claim_of_constancy(self):
        self.load("""class App {
            static final String TITLE = loadTitle();
            static String caption() { return loadTitle(); }
        }""")
        owner = self.owner()
        self.assertEqual(self.symbols.field(owner, None, "TITLE")[1].type, "method_invocation")
        self.assertEqual(self.symbols.method(owner, None, "caption", 0)[2].type, "method_invocation")

    def test_ambiguous_and_missing_types(self):
        for imports, extras, qualifier in [
            ("", {}, "Labels"),
            ("import ui.Labels; import other.Labels;", {}, "Labels"),
            ("import ui.Labels;", {"copy": LABELS}, "Labels"),
            ("", {"copy": LABELS}, "ui.Labels"),
            ("", {"ui": "class ui {}"}, "ui.Labels"),
        ]:
            with self.subTest(imports=imports, extras=extras):
                self.load(imports + ' class App { String show() { return "OK"; } }', **extras)
                self.assertIsInstance(self.symbols.field(self.owner(), qualifier, "OK"), str)

    def test_receiver_shadowing_is_scoped_to_the_referencing_member(self):
        self.load("""import ui.Labels; class App {
            String first(Object Labels) { return Labels.OK; }
            String second() { Object ui = null; return ui.Labels.OK; }
            String third() { return Labels.OK; }
        }""")
        self.assertIsInstance(self.symbols.field(self.owner("first"), "Labels", "OK"), str)
        self.assertIsInstance(self.symbols.field(self.owner("second"), "ui.Labels", "OK"), str)
        self.assertEqual(text(self.symbols.field(self.owner("third"), "Labels", "OK")[1]), '"OK"')

    def test_object_and_nested_type_receivers(self):
        for member in ("Object Labels;", "class Labels {}"):
            with self.subTest(member=member):
                self.load("import ui.Labels; class App {" + member +
                          " String show() { return Labels.title(); } }")
                for qualifier in ("Labels", "this", "getLabels()", "super"):
                    self.assertIsInstance(self.symbols.method(self.owner(), qualifier, "title", 0), str)

    def test_inheritance_and_nested_owners(self):
        self.load("""package ui; class App implements Labels {
            String show() { return OK; }
            class Inner { String local() { return OK; } }
            Object panel = new Object() { String anonymous() { return OK; } };
        }""")
        self.assertIsInstance(self.owner(), Owner)
        self.assertIsInstance(self.symbols.field(self.owner(), None, "OK"), str)
        self.assertIsInstance(self.owner("local"), str)
        self.assertIsInstance(self.owner("anonymous"), str)

    def test_refuse_mutable_instance_array_and_uninitialized_fields(self):
        self.load("""class App {
            static String mutable = "OK";
            final String instance = "OK";
            static final String array[] = {"OK"};
            static final Object object = "OK";
            static final String pending;
            String show() { return "OK"; }
        }""")
        for name in ("mutable", "instance", "array", "object", "pending", "missing"):
            with self.subTest(name=name):
                self.assertIsInstance(self.symbols.field(self.owner(), "App", name), str)

    def test_refuse_unsupported_or_ambiguous_methods(self):
        self.load("""class App {
            String instance() { return "OK"; }
            static String many() { String s = "OK"; return s; }
            static String pick() { return "OK"; }
            static String pick(String arg) { return arg; }
            static String array(String s[]) { return s[0]; }
            static String spread(String... s) { return s[0]; }
            static String number(int n) { return "OK"; }
            static Object object() { return "OK"; }
            static native String nativeTitle();
            static String simple() { return "OK"; }
        }""")
        for name, arity in [
            ("instance", 0), ("many", 0), ("pick", 0), ("pick", 1), ("array", 1),
            ("spread", 1), ("number", 1), ("object", 0), ("nativeTitle", 0), ("simple", 1),
        ]:
            with self.subTest(name=name, arity=arity):
                self.assertIsInstance(self.symbols.method(self.owner(), None, name, arity), str)

    def test_type_parameters_and_unsupported_top_level_declarations(self):
        self.load("""import ui.Labels;
            enum Action { OK, CANCEL }
            record Item(String title) {}
            @interface Icon {}
            class App<Labels> {
                String show() { return Labels.OK; }
                <Labels> String title() { return Labels.title(); }
            }
        """)
        for marker in ("Action", "Item", "Icon"):
            self.assertIsInstance(self.owner(marker), str)
        self.assertIsInstance(self.symbols.field(self.owner("show"), "Labels", "OK"), str)
        self.assertIsInstance(self.symbols.method(self.owner("title()"), "Labels", "title", 0), str)

    def test_shadowed_string_type_and_static_wildcard(self):
        for prefix in ("import other.String;", "class String {}", "import static ui.Labels.*;"):
            with self.subTest(prefix=prefix):
                self.load(prefix + """class App {
                    static final String OK = "Continue";
                    static String title() { return OK; }
                }""")
                self.assertIsInstance(self.symbols.field(self.owner(), None, "OK"), str)
                self.assertIsInstance(self.symbols.method(self.owner(), None, "title", 0), str)

    def test_pattern_in_single_return_shadows_field(self):
        self.load("""class App {
            static final String OK = "Continue";
            static Object choice;
            static String title() { return choice instanceof String OK ? OK : "Cancel"; }
        }""")
        self.assertIsInstance(self.symbols.field(self.owner(), None, "OK"), str)
        self.assertEqual(text(self.symbols.field(self.owner(), "App", "OK")[1]), '"Continue"')
