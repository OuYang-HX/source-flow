"""Reusing local syntax-based graphs must not reuse cross-file answers."""
import gc
import weakref
import unittest

from jstring import Inspector
from jstring.structure import enclosing


def render(view, files, token, facts="ir,reaching,calls,state,types"):
    path = next(iter(files))
    start = files[path].index(token)
    return view.at(path, start, start + len(token), facts=facts)


def unit(view, files, token):
    path = next(iter(files))
    start = files[path].index(token)
    node = view.evaluator.exact_node(path, start, start + len(token))
    return view._unit(enclosing(node), view.evaluator.language_of(path))


class IncrementalGraphTests(unittest.TestCase):
    def test_only_local_graphs_follow_exact_trees(self):
        files = {"layout.py": "from grid import width\ndef row():return width(3)",
                 "grid.py": "def width(n):return n+2"}
        newer = {**files, "grid.py": "def width(n):return n+7"}
        token = "width(3)"
        before = Inspector(files)
        first = render(before, files, token)
        old_unit = unit(before, files, token)
        self.assertEqual(first["facts"]["state"]["value"], 5)
        self.assertTrue(old_unit._calls)
        after = before.updated(newer)
        self.assertFalse(after._unit.units)
        local = unit(after, newer, token)
        self.assertIsNot(local, old_unit)
        self.assertIs(local.ir, old_unit.ir)
        self.assertIs(local.cfg, old_unit.cfg)
        self.assertIs(local.reaching, old_unit.reaching)
        self.assertIsNone(local._calls)
        self.assertIsNone(after._dataflow)
        second = render(after, newer, token)
        self.assertEqual(second, render(Inspector(newer), newer, token))
        self.assertEqual(second["facts"]["state"]["value"], 10)
        second["facts"]["reaching"]["uses"].clear()
        second["facts"]["ir"].clear()
        self.assertEqual(render(before, files, token), first)
        self.assertEqual(render(after, newer, token), render(Inspector(newer), newer, token))

    def test_byte_edits_reparse_even_at_an_identical_offset(self):
        files = {"row.py": "def row(x):return x+2"}
        newer = {"row.py": "def row(x):return x-2"}
        old = Inspector(files)
        render(old, files, "x+2")
        current = old.updated(newer)
        self.assertFalse(current._unit._local)
        self.assertIsNot(unit(old, files, "x+2").ir, unit(current, newer, "x-2").ir)
        self.assertEqual(render(current, newer, "x-2"), render(Inspector(newer), newer, "x-2"))

    def test_bounded_and_no_back_reference(self):
        files = {"grid.py": "\n".join(f"def row{i}(x): return x+{i}" for i in range(160))}
        old = Inspector(files)
        for n in old.evaluator.root_of("grid.py").named_children:
            old.at("grid.py", *n.byte_range, facts="ir")
        previous = [weakref.ref(o) for o in (old, old.evaluator, old._unit, *old._unit.units.values())]
        current = old.updated(files)
        self.assertFalse(current._unit.units)
        self.assertEqual(len(current._unit._local), 128)
        del old
        gc.collect()
        self.assertFalse(any(ref() for ref in previous))
        self.assertTrue(render(current, files, "x+130", "ir")["facts"]["ir"]["complete"])

    def test_failed_parses_and_language_changes_do_not_recycle_graphs(self):
        files = {"row.txt": "x=1\n"}
        view = Inspector(files, languages={"row.txt": "python"})
        render(view, files, "1", "ir")
        for result in (view.updated(files, languages={"row.txt": "js"}),
                       view.updated({"row.txt": "x=("}, languages={"row.txt": "python"}), view.updated({})):
            self.assertFalse(result._unit._local)

    def test_state_summaries_disambiguate_callable_objects(self):
        for ext, term in (("py", "lambda: None"), ("js", "()=>false"), ("ts", "()=>false")):
            raw = ("a = " if ext == "py" else "const a = ") + term
            sources = {"row." + ext: raw}
            inspector = Inspector(sources)
            result = render(inspector, sources, term, "state,constraints,value")["facts"]
            self.assertEqual(result["value"]["kind"], "return-sites")
            self.assertEqual(result["state"]["point"], "function-return")
            self.assertEqual(result["constraints"]["point"], "function-return")
            inner = render(inspector, sources, term.split()[-1] if ext == "py" else "false", "state")
            self.assertNotIn("point", inner["facts"]["state"])

    def test_ordinary_declarations_keep_their_published_fields(self):
        for name, code in (("grid.py", "def grid(): return 7"),
                           ("grid.js", "function grid() { return 7; }")):
            view = Inspector({name: code})
            answer = view.at(name, 0, len(code), facts="state")["facts"]["state"]
            self.assertEqual(answer["value"], 7)
            self.assertNotIn("point", answer)
