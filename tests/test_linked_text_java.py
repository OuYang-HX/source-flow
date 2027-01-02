"""Origins of drawing titles forwarded between ordinary Java classes."""
from unittest import TestCase

from jstring import Inspector, Reason, Request


FACT = "argument_sources"
POLICY = dict(boundary="snapshot", selection="argument", returns="text", linkage="snapshot")
VIEW, LABELS, BOARD = "art/View.java", "art/Labels.java", "art/Board.java"
TERM = "Labels.badge(title)"
FILES = {
    VIEW: """package art;
// 画板标题
class View { static void paint(String title) { emit(Labels.badge(title)); } }""",
    LABELS: """package art;
class Labels {
    static String badge(String shade) {
        String label = "ink" + shade;
        return label;
    }
}""",
    BOARD: 'package art; class Board { static void draw() { View.paint("blue"); } }',
}


def ask(files, term=TERM, **options):
    start = files[VIEW].encode().index(term.encode())
    item = Request(VIEW, start, start + len(term.encode()), FACT, dict(POLICY, **options))
    return Inspector(files).decide(item)


class LinkedTextJava(TestCase):
    def token(self, site, file):
        self.assertEqual(site["file"], file)
        span = site["byteOffset"]
        return FILES[file].encode()[span["start"]:span["end"]].decode()

    def test_return_and_incoming_sites_belong_to_their_sources(self):
        f = ask(FILES).answer["facts"][FACT]
        self.assertEqual(f["comparison"], "literal-only")
        nodes = f["nodes"]
        call, = [n for n in nodes if n["kind"] == "call-return"]
        self.assertEqual(self.token(call["site"], VIEW), TERM)
        self.assertIn("badge(String shade)", self.token(call["target"], LABELS))
        self.assertEqual(self.token(call["returned"], LABELS), "label")
        binding, = [n for n in nodes if n["kind"] == "return-argument"]
        self.assertEqual(self.token(binding["site"], LABELS), "shade")
        self.assertEqual(self.token(binding["formal"], LABELS), "shade")
        self.assertNotEqual(binding["site"], binding["formal"])
        self.assertEqual(self.token(binding["argument"], VIEW), "title")
        incoming, = [n for n in nodes if n["kind"] == "incoming-parameter"]
        self.assertEqual(self.token(incoming["site"], VIEW), "title")
        self.assertEqual(self.token(incoming["edges"][0]["call"], BOARD), 'View.paint("blue")')

    def test_open_title_remains_an_input(self):
        files = {VIEW: FILES[VIEW], LABELS: FILES[LABELS]}
        f = ask(files, agreement="expressions").answer["facts"][FACT]
        self.assertEqual(f["comparison"], "parameter-component")
        self.assertEqual(f["agreement"]["comparison"], "input")

    def test_independent_literal_callers(self):
        for color, expected in (("blue", "uniform"), ("gold", "divergent")):
            with self.subTest(color=color):
                files = dict(FILES)
                files["art/Card.java"] = (
                    'package art; class Card { static void draw() { View.paint("' + color + '"); } }')
                f = ask(files, agreement="expressions").answer["facts"][FACT]
                self.assertEqual(f["comparison"], "literal-only")
                self.assertEqual(f["agreement"]["comparison"], expected)

    def test_two_expansions_keep_distinct_actuals(self):
        term = 'Labels.badge("red") + Labels.badge(title)'
        files = {VIEW: FILES[VIEW].replace(TERM, term), LABELS: FILES[LABELS]}
        f = ask(files, term).answer["facts"][FACT]
        self.assertEqual(f["comparison"], "parameter-component")
        bindings = [n for n in f["nodes"] if n["kind"] == "return-argument"]
        self.assertCountEqual([n["comparison"] for n in bindings], ["literal-only", "parameter-component"])
        self.assertCountEqual([n["argument"]["file"] for n in bindings], [VIEW, VIEW])
        self.assertNotEqual(bindings[0]["argument"], bindings[1]["argument"])

    def test_unconfirmed_helper_is_unsupported(self):
        helper = FILES[LABELS]
        for replacement in (None, helper.replace("static String", "String"),
                            helper.replace("class Labels {", 'class Labels { static String badge(int i) { return "rim"; }'),
                            helper.replace("return label;", "return badge(label);")):
            with self.subTest(helper=replacement):
                files = {VIEW: FILES[VIEW], BOARD: FILES[BOARD]}
                if replacement:
                    files[LABELS] = replacement
                self.assertEqual(ask(files).reason, Reason.UNSUPPORTED)

    def test_instance_and_shadowed_owner(self):
        for name in ("brush", "Labels"):
            with self.subTest(name=name):
                term = name + ".badge(title)"
                source = FILES[VIEW].replace(TERM, term).replace("String title", "String title, Labels " + name)
                helper = FILES[LABELS] if name == "Labels" else FILES[LABELS].replace("static String", "String")
                files = {VIEW: source, LABELS: helper}
                self.assertEqual(ask(files, term).reason, Reason.UNSUPPORTED)
