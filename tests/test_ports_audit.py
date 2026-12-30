import unittest

from evaluation.quality.ports_audit import rows


def case(language, entry, *targets, helper="", width=1):
    text = "\n".join([helper, entry, *targets])
    if language == "java":
        text = "class Drawing {\n" + text + "\n}"
    raw = text.encode()

    def span(decl):
        start = raw.index(decl.encode())
        return [start, start + len(decl.encode())]

    return dict(language=language, source=text, inputs=width,
                entry=span(entry), components=list(map(span, targets)))


class PortsAuditTest(unittest.TestCase):
    def test_python_forwarding_and_return(self):
        c = case("python", "def start(a, b): route(b, not a)",
                 "def end(): pass", "def mark(x): opaque(x)",
                 helper="""# 绘图
def route(x, y):
    if x and (not y or False):
        mark(x)
        mark(y)
        return
    end()""", width=2)
        self.assertEqual(rows(c), [[0, 1, 2], [3]])

    def test_java_changed_state_recursion(self):
        c = case("java", "static void start(boolean a) { go(a); }",
                 "static void dot() { opaque(); }",
                 "static void line() {}",
                 helper="""// 绘图
static void go(boolean x) {
    if (!(x || false)) { go(true); return; }
    else if (x && true) dot();
    else line();
}""")
        self.assertEqual(rows(c), [[0, 1], []])

    def test_only_reached_calls_and_short_circuit(self):
        c = case("python", """def start(a):
    if True or missing():
        dot()
    else:
        wrong()""", "def dot(): pass")
        self.assertEqual(rows(c), [[0, 1]])
        c["source"] = c["source"].replace("True or", "a   and")
        self.assertIsNone(rows(c))

    def test_no_partial_answers(self):
        for tail in ["missing()", "start(a)", "dot(a)", "while a: pass"]:
            with self.subTest(tail=tail):
                c = case("python", "def start(a):\n    dot()\n    if a:\n        " + tail,
                         "def dot(): pass")
                self.assertIsNone(rows(c))
        c = case("java", "static void start(boolean a) { dot(); if (a) unknown(); }",
                 "static void dot() {}")
        self.assertIsNone(rows(c))
