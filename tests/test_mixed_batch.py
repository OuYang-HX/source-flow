"""Mixed value runs over inert classroom examples."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, Reason
from jstring.decision_errors import Exhausted


SOURCE = 'def words():\n    return "sky"\n\nmarks = ("red", "blue", "green", "gold")\n'
FILES = {"words.py": SOURCE}


def select(text):
    start = SOURCE.index(text)
    return Request("words.py", start, start + len(text), "value")


class MixedBatch(TestCase):
    def setUp(self):
        self.view = Inspector(FILES)
        self.words = [select(f'"{word}"') for word in ("red", "blue", "green", "gold")]
        self.function = select(SOURCE.split("\n\n")[0])

    def test_boundaries(self):
        a, b, c, d = self.words
        for middle, sizes in [
            (self.function, [2, 1, 2]),
            (select("def wor"), [2, 2]),
            (Request("words.py", [], 1, "value"), [2, 2]),
        ]:
            with self.subTest(sizes=sizes):
                items = [a, b, a, middle, c, a, d]
                expected = [Inspector(FILES).decide(item) for item in items]
                with patch.object(self.view, "_render", wraps=self.view._render) as calls:
                    result = self.view.decide_many(iter(items))
                self.assertEqual(result, expected)
                self.assertEqual([len(c.args[1]) for c in calls.call_args_list], sizes)
                self.assertEqual([c.kwargs.get("probe", False) for c in calls.call_args_list],
                                 [size > 1 for size in sizes])
                if middle is not self.function:
                    self.assertEqual(result[3].reason, Reason.INVALID_INPUT)
                result[0].answer["facts"]["value"].clear()
                self.assertEqual(result[2], expected[2])
                self.assertEqual(result[5], expected[5])

    def test_failed_probe_retries_only_its_run(self):
        a, b, c, d = self.words
        items = [a, b, self.function, c, d]
        expected = [Inspector(FILES).decide(item) for item in items]
        render = self.view._render
        sizes = []

        def limited(file, nodes, names, **kwargs):
            sizes.append(len(nodes))
            if kwargs.get("probe") and nodes[0].start_byte == a.start:
                raise Exhausted("limited")
            return render(file, nodes, names, **kwargs)

        with patch.object(self.view, "_render", limited):
            self.assertEqual(self.view.decide_many(items), expected)
        self.assertEqual(sizes, [2, 1, 1, 1, 2])
