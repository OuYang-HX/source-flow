import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tree_sitter import Parser

from jstring import sequence_state as state
from jstring.languages import grammar


def example(rhs="[1,2,0]"):
    text = f"def f():\n a={rhs}\n b=a\n b[0]=2\n return a[0]"
    fn = Parser(grammar("python")).parse(text.encode()).root_node.named_children[0]
    target = fn.named_children[-1].named_children[-1].named_children[-1]
    return target, SimpleNamespace(lang="python", node=fn)


class SequenceRepeat(unittest.TestCase):
    def test_fresh_render(self):
        args = example()
        expected = state.describe(None, "x", *example())
        for _ in range(3):
            row = state.describe(None, "x", *args)
            self.assertEqual(expected, row)
            for key in ("aliasDeclarations", "origin", "writes"):
                row[key][0]["byteOffset"].clear()
                row[key].clear()
            row["allocation"]["byteOffset"].clear()
            row["initial"].clear()
            row["final"].clear()
            row["assumptions"].clear()
        other = state.describe(None, "y", *args, contract=("preserve", 1))
        self.assertEqual("y", other["allocation"]["file"])
        self.assertEqual("differs", other["comparison"])

    def test_unsupported_local_to_one_point(self):
        node, unit = example("[]")
        with patch.object(state, "_query", wraps=state._query) as query:
            first = state.describe(None, "x", node, unit)
            self.assertEqual("unsupported", first["status"])
            first["reasons"].clear()
            self.assertTrue(state.describe(None, "x", node, unit)["reasons"])
            self.assertEqual(1, query.call_count)
            state.describe(None, "x", node.parent, unit)
            state.describe(None, "x", node, unit)
            state.describe(None, "x", *example("[]"))
            self.assertEqual(4, query.call_count)

    def test_retry(self):
        args = example()
        with patch.object(state, "_query", side_effect=[RuntimeError(), state.Exhausted()]):
            with self.assertRaises(RuntimeError):
                state.describe(None, "x", *args)
            self.assertEqual("exhausted", state.describe(None, "x", *args)["status"])
        self.assertTrue(state.describe(None, "x", *args)["complete"])

    def test_projection_contract(self):
        root = Parser(grammar("sql")).parse(b"SELECT 1, 2").root_node
        unit = SimpleNamespace(lang="sql", node=root)
        node = root.named_children[0].named_children[0]
        bad = state.describe(None, "x", node, unit, contract=("preserve", 1))
        self.assertEqual("unsupported", bad["status"])
        good = state.describe(None, "y", node, unit, contract=("length-prefix", None))
        self.assertEqual("matches", good["comparison"])

    def test_independent_positions_at_every_boundary(self):
        from jstring import Inspector, Request

        code = b"def f():\n a=[2,3,4]\n b=a\n a[0]=a[1]\n return b[0]\n"
        offset = code.index(b"b[0]")
        span = (offset, offset + 4)
        view = Inspector({"page.py": code})
        fact = "sequence_state"
        basic = Request("page.py", *span, fact)
        checked = Request("page.py", *span, fact, {"require": "length-prefix"})
        request = [basic, checked, basic, checked]
        results = [d.answer for d in view.decide_many(request)]
        results += view.at_many("page.py", [span, span], facts=fact)
        results.append(view.decide(basic).answer)
        for row in results:
            seq = row["facts"][fact]
            self.assertEqual(seq["final"], [3, 3, 4])
            self.assertIn("start", seq["aliasDeclarations"][0]["byteOffset"])
            self.assertTrue(seq["assumptions"])
            seq["final"].clear()
            seq["aliasDeclarations"][0]["byteOffset"].clear()
            seq["assumptions"].clear()
        self.assertEqual(view.decide(checked).answer["facts"][fact]["final"], [3, 3, 4])
