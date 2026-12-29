"""Local instruction reuse must preserve complete public responses across edits."""
import gc
import json
import unittest
import weakref

from jstring import Evaluator, Inspector


GRID = "# 列宽\ndef size(r, c):\n    delta = r * 10 + c\n    return delta\n"
PANEL = "from grid import size\ndef draw():\n    return size(1, 4)\n"
GLOBAL = ("calls", "types", "callers", "contexts", "all", "full")


def key(file, source, expression):
    token = expression.encode()
    start = source.encode().rindex(token)
    return file, start, start + len(token)


def serialized(data):
    # In Python True == 1. Compare the typed, ordered JSON evidence instead.
    return json.dumps(data, sort_keys=True, allow_nan=False)


def functions(count, expression="1"):
    blocks, spans = [], []
    start = 0
    for i in range(count):
        prefix = f"def row{i}(): return "
        block = prefix + expression + "\n"
        spans.append((start + len(prefix), start + len(block) - 1))
        start += len(block)
        blocks.append(block)
    return {"rows.py": "".join(blocks)}, spans


class SnapshotEquivalenceTests(unittest.TestCase):
    def check_cold(self, view, files, point, names=GLOBAL, languages=None):
        for fact in names:
            with self.subTest(fact=fact):
                expected = Inspector(files, languages=languages).at(*point, facts=fact)
                actual = view.at(*point, facts=fact)
                self.assertEqual(serialized(actual), serialized(expected))
                self.assertEqual(serialized(view.at(*point, facts=fact)), serialized(expected))

    def test_local_ir_then_global_calls_across_sibling_and_serial_edits(self):
        point = key("grid.py", GRID, "delta")
        base = {"grid.py": GRID, "panel.py": PANEL}
        original = Inspector(base)
        original.at(*point, facts="ir")
        changed = {"grid.py": GRID.encode(), "panel.py": PANEL.replace("1, 4", "6, 3")}
        sibling = original.updated({"grid.py": GRID, "sheet.py": PANEL.replace("1, 4", "4, 1")})
        view = original.updated(changed)
        saved = []
        for files, values in (
            (changed, {"panel.py": 63}),
            ({**changed, "sheet.py": "\n" + PANEL}, {"panel.py": 63, "sheet.py": 14}),
            ({"grid.py": GRID}, {}),
            ({"grid.py": GRID, "panel.py": PANEL[:-3]}, {}),
            ({"grid.py": GRID, "sheet.py": "\n" + PANEL}, {"sheet.py": 14}),
            (base, {"panel.py": 14}),
        ):
            if files is not changed:
                view = view.updated(files)
            self.check_cold(view, files, point)
            report = view.at(*point, facts="contexts")["facts"]["contexts"]
            self.assertIs(report["complete"], bool(values))
            self.assertEqual({r["calls"][0]["file"]: r["value"] for r in report["contexts"]
                              if r["complete"]}, values)
            saved.append((view, serialized(view.at(*point, facts="full"))))
        for prior, expected in saved:
            self.assertEqual(serialized(prior.at(*point, facts="full")), expected)
        for prior, value in ((original, 14), (sibling, 41)):
            answer = prior.at(*point, facts="full")["facts"]
            self.assertEqual(answer["contexts"]["contexts"][0]["value"], value)

    def test_unchanged_function_sees_new_remote_return_type(self):
        page = "class Page { static long draw() { var width = Grid.size(); return width; } }"
        grid = "class Grid { static int size(){return 7;} }"
        point = key("Page.java", page, "width")
        files = {"Page.java": page, "Grid.java": grid}
        original = view = Inspector(files)
        view.at(*point, facts="ir,reaching")
        for dependency, expected in (
            (grid.replace("int size", "long size").replace("7;", "7L;"), "long"),
            (None, None), (grid, "int"),
        ):
            current = {"Page.java": page}
            if dependency:
                current["Grid.java"] = dependency
            view = view.updated(current)
            self.check_cold(view, current, point, reversed(GLOBAL))
            types = view.at(*point, facts="types")["facts"]["types"]
            if expected:
                self.assertTrue(types["complete"])
                self.assertEqual(types["type"], expected)
                self.assertIn("Grid.java", {e["file"] for e in types["evidence"]})
            else:
                self.assertFalse(types["complete"])
        self.assertEqual(original.at(*point, facts="types")["facts"]["types"]["type"], "int")

    def test_identical_bytes_under_new_language_and_omitted_override(self):
        source = "function size(x){ let width = x + 2; return width; }"
        files = {"grid.js": source}
        point = key("grid.js", source, "width")
        view = Inspector(files)
        view.at(*point, facts="ir")
        for languages, expected in (({"grid.js": "ts"}, "typescript"),
                                    ({"grid.js": "typescript"}, "typescript"),
                                    (None, "javascript")):
            view = view.updated(files, languages=languages)
            self.check_cold(view, files, point, languages=languages)
            row = view.at(*point, facts="ir")
            self.assertEqual(row["language"], expected)

    def test_removed_target_parse_failure_and_utf8_shifted_recovery(self):
        point = key("grid.py", GRID, "delta")
        initial = {"grid.py": GRID, "panel.py": PANEL}
        view = Inspector(initial)
        old = serialized(view.at(*point, facts="full"))
        for damaged in (None, GRID + "if (", b"\xff", GRID + "if ("):
            files = {"panel.py": PANEL}
            if damaged is not None:
                files["grid.py"] = damaged
            view = view.updated(files)
            self.check_cold(view, files, point, ("ir", "contexts", "full"))
            answer = view.at(*point, facts="full")
            self.assertTrue(all(not item["complete"] and item["reasons"]
                                for item in answer["facts"].values()))
        shifted = "# 变化\n" + GRID
        files = {**initial, "grid.py": shifted}
        view = view.updated(files)
        self.check_cold(view, files, key("grid.py", shifted, "delta"))
        self.check_cold(view, files, point, ("ir", "full"))
        restored = view.updated(initial)
        self.assertEqual(serialized(restored.at(*point, facts="full")), old)

    def test_detached_nested_results_and_previous_owners_released(self):
        point = key("grid.py", GRID, "delta")
        files = {"grid.py": GRID, "panel.py": PANEL}
        evaluator = Evaluator(files, explain=True)
        previous = Inspector(evaluator)
        owners = (weakref.ref(evaluator), weakref.ref(previous))
        previous.at(*point, facts="ir,reaching")
        view = previous.updated(files)
        items = view.at_many(point[0], [point[1:], point[1:]], facts="full")
        original = serialized(items[1])
        for value in items[0]["facts"].values():
            for child in value.values():
                if isinstance(child, (dict, list)):
                    child.clear()
        self.assertNotEqual(serialized(items[0]), original)
        self.assertEqual(serialized(items[1]), original)
        for instance in (previous, view):
            self.assertEqual(serialized(instance.at(*point, facts="full")), original)
        del instance, evaluator, previous
        gc.collect()
        self.assertTrue(all(owner() is None for owner in owners))
        self.assertEqual(serialized(view.at(*point, facts="full")), original)

    def test_dormant_units_do_not_spend_the_next_snapshots_quota(self):
        # White-box counters are limited to these last two tests. Exhaust the
        # public quota with fresh declarations distinct from the reused units.
        files, spans = functions(2048 + 130)
        previous = Inspector(files)
        previous.at_many("rows.py", spans[2048:], facts="ir")
        view = previous.updated(files)
        self.assertEqual(len(view._unit._local), 128)
        self.assertEqual(len(view._unit.units), 0)
        cold = Inspector(files)
        for inspector in (view, cold):
            batch = inspector.at_many("rows.py", spans[:2048], facts="syntax")
            self.assertTrue(all("kind" in row["facts"]["syntax"] for row in batch))
            over = inspector.at("rows.py", *spans[-1], facts="syntax")
            self.assertFalse(over["facts"]["syntax"]["complete"])
            self.assertIn("analysis unit limit exceeded", over["facts"]["syntax"]["reasons"])
            again = inspector.at("rows.py", *spans[0], facts="syntax")
            self.assertEqual(again, batch[0])

    def test_large_units_bound_total_retained_nodes_and_share_only_local_graph(self):
        expression = "1"
        for _ in range(7):
            expression = f"({expression} + {expression})"
        files, spans = functions(100, expression)
        old = Inspector(files)
        old.at_many("rows.py", spans, facts="ir")
        new = old.updated(files)
        self.assertGreater(sum(n.descendant_count for n in old._unit.units), 65_536)
        self.assertTrue(new._unit._local)
        self.assertLessEqual(sum(n.descendant_count for n in new._unit._local), 65_536)
        for node, unit in new._unit._local.items():
            self.assertIsNot(unit, old._unit.units[node])
            self.assertIs(unit.ir, old._unit.units[node].ir)
        selected = ("rows.py", *spans[-1])
        expected = Inspector(files).at(*selected, facts="ir")
        self.assertEqual(new.at(*selected, facts="ir"), expected)


if __name__ == "__main__":
    unittest.main()
