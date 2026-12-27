import unittest
from unittest.mock import Mock

from jstring import Evaluator
from jstring.model import literal, unknown
from jstring.snapshot import Memo, Paths


class SnapshotTests(unittest.TestCase):
    def test_ambiguity_and_transitive_relative_lookup(self):
        paths = Paths(["ui/page.ts", "ui/other.ts", "lib/title.ts", "lib/title.js"])
        self.assertEqual(paths.relative("ui/page.ts", "../lib/title.ts"), "lib/title.ts")
        self.assertIsNone(paths.select("ui/page.ts", ["../lib/title.ts", "../lib/title.js"]))
        self.assertIsNone(paths.relative("ui/page.ts", "../lib/missing.ts"))
        self.assertEqual(paths.siblings("ui/page.ts"), ("ui/page.ts", "ui/other.ts"))
        self.assertIsNone(Paths(["x.ts", "./x.ts"]).relative("page.ts", "./x.ts"))

    def test_snapshot_cache_keys_and_cycles(self):
        memo = Memo()
        callback = Mock(return_value=literal("a"))
        a = ("frame", (literal("x"),))
        b = ("frame", (literal("y"),))
        self.assertEqual(memo.resolve(a, callback), memo.resolve(a, callback))
        callback.assert_called_once()
        self.assertEqual(memo.resolve(b, lambda: literal("b")), literal("b"))
        self.assertIn("cyclic", memo.resolve("loop", lambda: memo.resolve("loop", callback)).reason)
        self.assertEqual(memo.resolve("loop", lambda: unknown("no")).reason, "no")
        self.assertEqual(memo.resolve("loop", callback), literal("a"))

    def test_header_inference_and_conflict(self):
        files = {"ui.c": '#include "inc/first.h"\nvoid draw(void){caption(TITLE);}',
                 "inc/first.h": '#include "../base.h"\n',
                 "base.h": 'static const char TITLE[] = "Now";'}
        start = files["ui.c"].index("TITLE")
        e = Evaluator(files)
        self.assertEqual(e.language_of("base.h"), "c")
        self.assertEqual(e.at("ui.c", start, start + 5).values, ("Now",))
        files["ui.cpp"] = '#include "inc/first.h"\n'
        for sources in [files, dict(reversed(files.items()))]:
            e = Evaluator(sources)
            self.assertIsNone(e.language_of("inc/first.h"))
            self.assertIsNone(e.language_of("base.h"))
            self.assertEqual(e.at("ui.c", start, start + 5).kind, "unknown")

    def test_position_selects_callable_name_or_argument(self):
        src = "from labels import frame\ncaption(frame('abc'))"
        e = Evaluator({"ui.py": src, "labels.py": 'def frame(t):\n    return "[" + t + "]"'})
        self.assertEqual(e.at_position("ui.py", 2, 10).values, ("[abc]",))
        self.assertEqual(e.at_position("ui.py", 2, 17).values, ("abc",))
