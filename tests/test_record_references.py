"""Local Java paint jars held by reference in plain classroom records."""

from unittest import TestCase

from jstring import Inspector, Request


_PATH = "Studio.java"
_FACT = "argument_dependency"
_TRAY = """class Tray {
    Jar cup;
    Tray(Jar chosen) { this.cup = chosen; }
}
"""
_TWO_JARS = """
        Jar warm = new Jar();
        warm.ink = x;
        Jar cool = new Jar();
        cool.ink = y;
        Tray tray = new Tray(warm);
"""


def _inspect(body, tray=_TRAY):
    source = """// 绘画课 · 调色盘
class Jar { int ink; }
""" + tray + """class Studio {
    static void draw(int pigment) {}
    static void sketch(int x, int y) {
""" + body + """
    }
}
"""
    data = source.encode("utf-8")
    start = data.rindex(b"draw(")
    end = data.index(b";", start)
    request = Request(_PATH, start, end, _FACT, dict(
        entry="sketch", inputMask=1, outputMask=1, storage="fields", writes="local",
    ))
    return Inspector({_PATH: source}).decide(request).to_dict()


class RecordReferences(TestCase):
    def check_dependency(self, body, comparison, mask):
        fact = _inspect(body)["answer"]["facts"][_FACT]
        self.assertEqual((fact["comparison"], fact["dependencies"]), (comparison, [mask]))

    def test_constructor_keeps_the_existing_jar(self):
        self.check_dependency("""
        Jar red = new Jar();
        red.ink = y;
        Tray tray = new Tray(red);
        red.ink = x;
        draw(tray.cup.ink);
        """, "present", 1)

    def test_write_through_member_reaches_original_jar(self):
        body = """
        Jar gold = new Jar();
        gold.ink = x;
        Tray tray = new Tray(gold);
        tray.cup.ink = y;
        """
        for value in ("gold.ink", "tray.cup.ink"):
            with self.subTest(value=value):
                self.check_dependency(body + f"draw({value});", "absent", 2)

    def test_rebind_member_to_other_jar(self):
        self.check_dependency(_TWO_JARS + """
        tray.cup = cool;
        draw(tray.cup.ink);
        """, "absent", 2)

    def test_saved_jar_survives_rebinding(self):
        self.check_dependency(_TWO_JARS + """
        Jar saved = tray.cup;
        tray.cup = cool;
        tray.cup.ink = 3;
        draw(saved.ink);
        """, "present", 1)

    def test_missing_or_wrong_reference(self):
        tray = "class Tray { Jar cup; }\n"
        for assignment in ("", "tray.cup = tray;", "tray.cup = x;"):
            with self.subTest(assignment=assignment):
                result = _inspect(f"""
        Tray tray = new Tray();
        {assignment}
        draw(tray.cup.ink);
        """, tray)
                self.assertEqual(result["reason"], "unsupported", result)

    def test_unresolved_or_conditional_replacement(self):
        for change in ("borrow(tray);", "if (x > 0) { tray.cup = cool; }"):
            with self.subTest(change=change):
                result = _inspect(_TWO_JARS + change + "\n        draw(tray.cup.ink);")
                self.assertEqual(result["reason"], "unsupported", result)
