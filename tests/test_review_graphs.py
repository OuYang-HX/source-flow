"""Only file-local data may cross a changed dependency in a two-snapshot PR."""
from collections import Counter
import unittest
from unittest.mock import patch

from evaluation.quality import review_cost
from jstring.inspection import _UnitIndex
from jstring.review import review
from jstring.structure import units


class GraphTransferTests(unittest.TestCase):
    def test_edited_dependency_reuses_graph_and_recomputes_answers(self):
        original = _UnitIndex.reuse
        for language in ("java", "py"):
            for mode in ("mapped", "paired", "units", "local", "all-edited"):
                with self.subTest(language=language, mode=mode):
                    plans = []
                    case = (language, mode, 4)
                    before, after, options = review_cost.generate(*case)

                    def watch(index, previous, snapshot):
                        original(index, previous, snapshot)
                        plans.append(set(index._local))
                        for node, unit in index._local.items():
                            self.assertIsNot(previous.units[node], unit)
                            self.assertIs(previous.units[node].ir, unit.ir)
                            self.assertIsNone(unit._calls)

                    with patch.object(_UnitIndex, "reuse", watch):
                        result = review(before, after, **options)
                    review_cost._verify(result, mode, 4)
                    self.assertEqual([len(batch) for batch in plans], [] if mode == "all-edited" else [4])
                    with patch.object(_UnitIndex, "reuse", return_value=None), \
                            patch("jstring.review_reuse.reuse", return_value=None):
                        cold = review(before, after, **options)
                    self.assertEqual(result, cold)

    def test_nested_functions_visit_unmodified_tree_once_but_use_both_record_budgets(self):
        old = {"a.py": b"def wrap():\n def inside(): return 7\n return inside()\n",
               "b.py": b"def outside(): return 1\n"}
        new = {**old, "b.py": b"def outside(): return 2\n"}
        visits = Counter()

        def watch(root):
            visits[root.text] += 1
            return units(root)

        with patch("jstring.review.units", watch):
            result = review(old, new, facts="syntax,calls", max_records=6)
        self.assertEqual(len(result["items"]), 3)
        self.assertEqual(visits, Counter([old["a.py"], old["b.py"], new["b.py"]]))
        with self.assertRaisesRegex(ValueError, "record limit"):
            review(old, new, facts="syntax,calls", max_records=5)

    def test_mixed_languages_and_new_missing_dependencies(self):
        a, b, opts = review_cost.generate("py", "mapped", 3)
        c, d, more = review_cost.generate("java", "mapped", 3)
        opts["after_records"].extend(more["after_records"])
        base = {**a, **c}
        for head in ({**b, **c}, {**a, **d}, {**b, **d, "Ruler.java": b"class Ruler{"},
                     {**b, **{k: v for k, v in c.items() if k != "Ruler.java"}},
                     {**d, **{k: v for k, v in a.items() if k != "ruler.py"}}):
            for facts in ("state", "state,types,ir", "constraints,reachability", "all"):
                flags = dict(opts, facts=facts)
                received = review(base, head, **flags)
                with patch.object(_UnitIndex, "reuse", return_value=None):
                    self.assertEqual(received, review(base, head, **flags))
