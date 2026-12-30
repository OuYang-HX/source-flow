"""Cross-owner lookup must guard the edge, even on a declaration cache hit."""
import unittest

from evaluation.quality import java_access
from jstring import Inspector


def _pick(view, name, code, selected, facts="value"):
    start = code.encode().rindex(selected.encode())
    return view.at(name, start, start+len(selected.encode()), facts=facts)["facts"]


class AccessTests(unittest.TestCase):
    def test_cross_product(self):
        report = java_access.run()
        self.assertEqual(report["inventory"]["inputs"],
                         "2e114dbeb7702cfa94744befc8451a4cb43ef0d6f0fd0f41ca19b692a3c9ecdf")
        self.assertEqual(report["inventory"]["labels"],
                         "bd80fe036cd279774a7dbf20166f5a8e3bf20429551c70510fb4a5d6611e533c")
        self.assertEqual(report["score"]["outcomes"], {"matched": 124, "protected": 91})

    def test_cache_is_not_caller_access(self):
        for decl, expr in (('String label(){return "rose";}', "label()"),
                           ('final String TAG="rose";', "TAG")):
            here = "class Shade {private static "+decl+" static String check(){return Shade."+expr+";}}"
            there = "class Board {static String check(){return Shade."+expr+";}}"
            sources = {"Shade.java": here, "Board.java": there}
            for reverse in (False, True):
                view = Inspector(sources)
                for name in list(sources)[::(-1 if reverse else 1)] * 2:
                    result = _pick(view, name, sources[name], "Shade."+expr)["value"]
                    self.assertIs(result["complete"], name == "Shade.java")
                    self.assertEqual(result.get("value"), "rose" if result["complete"] else None)

    def test_edits_must_invalidate_cross_file_declarations(self):
        file = "Board.java"
        here = "package board; import ink.Shade; class Board{static int run(){return Shade.scale(4);}}"
        there = ("package ink; public class Shade{public static int scale(int x){return x;}"
                 " public static int scale(boolean x){return 9;}}")
        sources = {file: here, "Shade.java": there}
        history = []
        view = Inspector(sources)
        for changes, ok in (({}, True), ({"Shade.java": there.replace("public static", "static", 1)}, False),
                            ({"Shade.java": None}, False), ({"Extra.java": "package ink; class Shade {"}, False),
                            ({"Extra.java": b"\xff"}, False), ({"Extra.py": b"\xff"}, True),
                            ({"Extra.java": "package ink; class Shade {}"}, False), ({}, True)):
            current = {f: s for f, s in {**sources, **changes}.items() if s is not None}
            view = view.updated(current)
            query = file, here, "Shade.scale(4)", "types,state,interproc,parameters"
            result = _pick(view, *query)
            self.assertEqual(result, _pick(Inspector(current), *query))
            for part in result.values():
                self.assertIs(part["complete"], ok, part)
            if ok:
                self.assertEqual(result["state"]["value"], 4)
            history.append((view, result))
        for previous, wanted in history:
            self.assertEqual(_pick(previous, *query), wanted)

    def test_implicit_public_interface_overloads(self):
        here = "package board; import ink.Shade; class Board{static int run(){return Shade.scale(4);}}"
        there = ("package ink; public interface Shade{static int scale(int x){return x;}"
                 " static int scale(boolean x){return 9;}}")
        for restrict in (True, False):
            helper = there.replace("static", "private static", 1) if restrict else there
            view = Inspector({"Board.java": here, "Shade.java": helper})
            facts = _pick(view, "Board.java", here, "Shade.scale(4)", "state,interproc")
            self.assertEqual(facts["state"].get("value"), None if restrict else 4)
            self.assertIs(facts["interproc"]["complete"], not restrict)
