"""Snapshot-only Python links for integer drawing helpers."""

from unittest import TestCase

from jstring import Inspector, Request


PAGE = "art/page.py"
HUE = "art/hue.py"
GAIN = "def gain(tone):\n    return tone + 1\n"
DOMAIN = dict(minParameter=-1, maxParameter=6, helpers="snapshot")
RANGE = dict(DOMAIN, selection="argument", argument=0, minAllowed=0, maxAllowed=7)


def observe(source, files, selected, fact="guarded_range", options=RANGE):
    start = source.encode().rindex(selected.encode())
    request = Request(PAGE, start, start + len(selected.encode()), fact, options)
    return Inspector({**files, PAGE: source}).decide(request).answer["facts"][fact]


def drawing(header, name, files, tail=""):
    call = f"emit({name}(x))"
    source = f"{header}\ndef paint(x):\n    {call}\n{tail}"
    return observe(source, files, call)


class PythonRangeLinks(TestCase):
    def test_named_and_qualified_imports_use_siblings(self):
        for header, name in (("from hue import gain", "gain"),
                             ("from hue import gain as lift", "lift"),
                             ("import hue", "hue.gain"), ("import hue as h", "h.gain")):
            with self.subTest(header=header):
                f = drawing(header, name, {HUE: GAIN, "other/hue.py": GAIN.replace("1", "9")})
                self.assertEqual(f["comparison"], "absent", f.get("reasons"))
                self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (8, 0, 7))
                call, = f["calls"]
                self.assertEqual((call["sourceFile"], call["targetFile"]), (PAGE, HUE))

    def test_each_nested_call_uses_its_own_module(self):
        header = "from hue import shade\ndef line(x):\n    return shade(x)"
        helper = "import tone as t\ndef shade(v):\n    return t.gain(v) + 1\n"
        f = drawing(header, "line", {HUE: helper, "art/tone.py": GAIN})
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["minimum"], f["maximum"], f["above"]), (1, 8, 1))
        self.assertCountEqual([(c["sourceFile"], c["targetFile"]) for c in f["calls"]],
                              [(PAGE, PAGE), (PAGE, HUE), (HUE, "art/tone.py")])

    def test_condition_uses_the_same_links(self):
        stmt = "if h.gain(x) < 0:\n        return"
        source = f"import hue as h\ndef paint(x):\n    {stmt}\n"
        f = observe(source, {HUE: GAIN}, stmt, "condition_state",
                    dict(DOMAIN, property="always-false"))
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual((f["trueCount"], f["falseCount"]), (0, 8))
        self.assertEqual(f["calls"][0]["targetFile"], HUE)

    def test_later_local_writes_shadow_earlier_uses(self):
        for header, name, tail in (("import hue as h", "h.gain", "    h = 2\n"),
                                   ("import hue", "hue.gain", "    hue.gain = 3\n"),
                                   ("from hue import gain", "gain", "    gain = 1\n")):
            with self.subTest(tail=tail):
                self.assertEqual(drawing(header, name, {HUE: GAIN}, tail)["comparison"], "unknown")

    def test_missing_ambiguous_and_executable_modules_are_not_linked(self):
        for files in ({}, {"other/hue.py": GAIN}, {HUE: GAIN, "art/hue/__init__.py": GAIN},
                      {HUE: GAIN + GAIN}, {HUE: GAIN + "gain = 4\n"},
                      {HUE: "mix()\n" + GAIN}, {HUE: "import page\n" + GAIN},
                      {HUE: "def gain(v=brush()):\n    return v\n"}):
            with self.subTest(files=files):
                f = drawing("from hue import gain", "gain", files)
                self.assertEqual(f["comparison"], "unknown")

    def test_indirect_and_rebound_imports_are_not_links(self):
        for header, name in (("from hue import *", "gain"),
                             ("from hue import gain\nfrom hue import gain", "gain"),
                             ("import hue\nhue = 3", "hue.gain"),
                             ("hue = __import__('hue')", "hue.gain"),
                             ("from hue import missing", "missing")):
            with self.subTest(header=header):
                self.assertEqual(drawing(header, name, {HUE: GAIN})["comparison"], "unknown")
