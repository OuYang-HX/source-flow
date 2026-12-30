"""Source-only checks of Python module storage and builtin fallback."""
from collections import Counter
import json
import unittest

from evaluation.quality import module_bindings as ledger
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.module_bindings import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def parts(marked):
    before, selected, after = marked.split("§")
    return before + selected + after, (len(before.encode()), len((before + selected).encode()))


def inspect(marked, fact="module_bindings"):
    text, span = parts(marked)
    view = Inspector({"sheet.py": text})
    return view.at("sheet.py", *span, facts=fact)["facts"][fact]


def direct(view, span):
    ev = view.evaluator
    node = ev.exact_node("sheet.py", *span)
    unit = view._unit(enclosing(node), "python")
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), "sheet.py", node, unit


class ModuleBindingTests(unittest.TestCase):
    def test_frozen_ledger(self):
        result = ledger.run()
        self.assertEqual(result["inventory"]["sha256"],
                         "958fae4d050014cf9a4b6a0cf3da66656605e78cb29392bda7309be6390d2334")
        self.assertEqual(result["grades"], {"conditional": 52, "protected": 30})
        self.assertEqual(Counter(r["status"] for r in result["rows"]),
                         {"assigned": 29, "missing": 16, "mixed": 7, "unknown": 30})

    def test_builtin_presence_and_deletion_are_distinct(self):
        self.assertEqual(inspect("n=§print§")["namespaceStatus"], "missing")
        self.assertEqual(inspect("print = 1\ndel print\nn=§print§")["sourceKinds"], ["builtin"])
        self.assertFalse(inspect("del print\nn=§print§")["complete"])
        result = inspect("from grid import wide\nif wide: print=2\nn=§print§")
        self.assertEqual((result["status"], result["namespaceStatus"]), ("assigned", "mixed"))
        self.assertEqual(result["sourceKinds"], ["builtin", "module"])
        self.assertTrue(result["opaqueControl"])
        self.assertTrue(any("builtins" in a for a in result["assumptions"]))

    def test_automatic_name_and_unverified_context(self):
        self.assertEqual(inspect("title = §__name__§")["sourceKinds"], ["module"])
        for text in ("n = §__file__§", "del __name__\nn=§__name__§", "n=§exit§",
                     "n = §unknown§", "__annotations__ = None\nheight: int\nn=§height§",
                     "__debug__ = 0\nn = §__debug__§", "x: width\nz = §x§"):
            with self.subTest(text=text):
                row = inspect(text)
                self.assertEqual(row["status"], "unknown")
                self.assertTrue(row["reasons"])
                self.assertFalse(row["sourceKinds"] or row["evidence"])

    def test_indirect_writes_in_callbacks(self):
        for statement in ("del page.color", "page.color = 1", "page.color, tone = (1, 2)",
                          "for page.color in (2,): pass", "page[0] = 1", "globals()"):
            with self.subTest(statement=statement):
                script = "import sheet as page\ndef edit():\n    " + statement + "\ncolor = 1\nedit()\nn = §color§"
                self.assertFalse(inspect(script)["complete"])
        self.assertFalse(inspect("import builtins as b\ndef clear(): del b.abs\nclear()\nn=§abs§")["complete"])
        self.assertTrue(inspect("def row(table): return table.color\nk = §row§")["complete"])

    def test_inert_declarations_and_eager_expressions(self):
        for statement in ("def tone(x: int=2) -> int: return x", "class tone:\n    def get(self): return 2"):
            self.assertEqual(inspect(statement + "\nt = §tone§")["status"], "assigned")
        for statement in ("def tone(x=y): pass", "def tone(x=step()): pass", "class tone(Base): pass",
                          "class tone:\n    def show(self, x=label): pass",
                          "@paint\ndef tone(x): pass", "def tone(x, x): pass"):
            with self.subTest(statement=statement):
                self.assertEqual(inspect(statement + "\nt = §tone§")["status"], "unknown")

    def test_prior_failure_stops_successors(self):
        self.assertEqual(inspect("r = §n§\nn = 2")["status"], "missing")
        for code in ("r = n\nm = §x§\nn = x = 2", "r = (n, §x§)\nn = x = 2",
                     "n = 3\ndel n\nr=n\nm=§n§", "try: pass\nexcept: m=§n§\nn=2"):
            self.assertEqual(inspect(code)["status"], "unknown")
        self.assertEqual(inspect("try: x = missing\nexcept: x = 3\nn=§x§\nmissing=4")["status"], "assigned")

    def test_import_prefix_and_handler_alias_cleanup(self):
        first = inspect("try: import rows as r, cols as c\nexcept: n=§r§")
        self.assertEqual(first["sourceKinds"], ["absent", "module"])
        second = inspect("try: import rows as r, cols as c\nexcept: n=§c§")
        self.assertEqual(second["sourceKinds"], ["absent"])
        alias = inspect("max=3\ntry: raise NameError\nexcept NameError as max: pass\nn=§max§")
        self.assertEqual(alias["sourceKinds"], ["builtin"])
        self.assertIn("handler-cleanup", {s["role"] for s in alias["evidence"]})

    def test_repeat_read_inside_one_statement(self):
        data = inspect("for size in (1, 2):\n    try: val=§item§\n    except: item=1")
        self.assertEqual((data["status"], data["namespaceStatus"]), ("mixed", "mixed"))
        self.assertEqual(sum(v["role"] == "read" for v in data["evidence"]), 1)
        self.assertTrue(data["conditional"])
        self.assertFalse(data["opaqueControl"])

    def test_utf8_positions_and_query_isolation(self):
        marked = "# 线\n色阶=3\n位置=§色阶§"
        source, span = parts(marked)
        view = Inspector({"sheet.py": source})
        def read(v):
            return v.at("sheet.py", *span, facts=ledger.LOOKUP)["facts"][ledger.LOOKUP]
        row = read(view)
        self.assertEqual(row["line"], 3)
        self.assertEqual(row["byteOffset"], dict(start=span[0], end=span[1]))
        self.assertEqual(row["evidence"][-1]["role"], "read")
        self.assertNotIn("色阶", json.dumps(row, ensure_ascii=False))
        row["sourceKinds"].clear()
        row["evidence"][-1]["byteOffset"].clear()
        self.assertEqual(read(view), read(Inspector({"sheet.py": source})))
        changed = view.updated({"sheet.py": source.replace("色阶=3", "间距=3") + "\n色阶=4"})
        self.assertEqual(read(changed)["status"], "missing")
        self.assertEqual(read(view)["status"], "assigned")
        self.assertFalse(inspect(marked, "binding_paths")["complete"])

    def test_exact_snapshot_and_scope_eviction(self):
        source, span = parts("x = 2\ny = §x§")
        files = {"sheet.py": source, **{f"grid{i}.py": source for i in range(19)}}
        view = Inspector(files)
        flow, file, node, unit = direct(view, span)
        foreign = direct(Inspector(files), span)
        self.assertFalse(describe(flow, file, foreign[2], unit)["complete"])
        self.assertFalse(describe(flow, file, node, foreign[3])["complete"])
        self.assertFalse(describe(flow, file, None, unit)["complete"])
        expected = describe(flow, file, node, unit)
        for key in files:
            site = view.evaluator.exact_node(key, *span)
            result = describe(flow, key, site, view._unit(enclosing(site), "python"))
            self.assertTrue(result["complete"])
        self.assertLessEqual(len(flow._module_binding_scopes), 16)
        self.assertEqual(describe(flow, file, node, unit), expected)

    def test_budget_failure_has_no_partial_binding(self):
        for code in ("pass\n" * 2100, "#" + "a" * 131072 + "\n", "tile=2\n" * 70, "x=" * 17 + "0\n"):
            row = inspect(code + "tile=2\nn=§tile§")
            self.assertEqual(row["status"], "unknown")
            self.assertIn("limit", row["reasons"][0])
            self.assertFalse(row["sourceKinds"] or row["evidence"])

    def test_prefixes_never_cross_the_read_or_an_opaque_operation(self):
        head = "width = 2\nheight = 4\n"
        line = "row = width\n"
        source = head + line * 80 + "del width\n" + line * 20
        starts = [i + 6 for i in range(len(source)) if source.startswith(line, i)]
        ev = Inspector({"sheet.py": source}).evaluator

        def read(view, i):
            return view.at("sheet.py", starts[i], starts[i] + 5, facts=ledger.LOOKUP)

        ids = (79, 80, 81, 1, 60, 30, 0, 40)
        cold = {i: read(Inspector(ev), i) for i in ids}
        for order in (ids, reversed(ids)):
            view = Inspector(ev)
            for i in order:
                self.assertEqual(cold[i], read(view, i))
        self.assertEqual(cold[80]["facts"][ledger.LOOKUP]["status"], "missing")
        self.assertEqual(cold[81]["facts"][ledger.LOOKUP]["status"], "unknown")
        for prefix in ("width=2\n", "width=2+1\n", "import grid as width\n"):
            text = prefix + "pass\n" * 145 + "final=§width§"
            raw, span = parts(text)
            args = direct(Inspector({"sheet.py": raw}), span)
            self.assertEqual(describe(*args)["status"], "assigned")
            scope, = args[0]._module_binding_scopes.values()
            self.assertEqual(len(scope.prefixes), 16 if prefix == "width=2\n" else 0)

    def test_cached_state_never_renews_the_transfer_budget(self):
        values = "[" + "2," * 32 + "]"
        loop = f"for i in {values}:\n    for j in {values}:\n        cell = 2\n"
        source = "tag=3\n" + ("n=tag\n" * 16) + (loop + "n=tag\n" * 9) * 3
        starts = [i + 2 for i in range(len(source)) if source.startswith("n=tag", i)]
        ev = Inspector({"sheet.py": source}).evaluator
        warm = Inspector(ev)
        for i in (15, 24, 33, 42):
            span = starts[i], starts[i] + 3
            cached = warm.at("sheet.py", *span, facts=ledger.LOOKUP)
            self.assertEqual(cached, Inspector(ev).at("sheet.py", *span, facts=ledger.LOOKUP))
        self.assertEqual(cached["facts"][ledger.LOOKUP]["reasons"], ["binding path limit"])

    def test_protocol_rejects_missing_evidence_and_unstable_answers(self):
        sample = ledger.cases()[0]
        def detached(view, key, span):
            answer = ledger.public(view, key, span)
            answer["facts"][key]["evidence"].clear()
            return answer
        def changing(view, key, span):
            answer = ledger.public(view, key, span)
            view.repeats = getattr(view, "repeats", 0) + 1
            return dict(answer, sequence=view.repeats)
        self.assertEqual(ledger.read(sample["source"], sample, ledger.LOOKUP, detached)["status"], "invalid")
        self.assertEqual(ledger.read(sample["source"], sample, ledger.LOOKUP, changing)["status"], "unstable")


if __name__ == "__main__":
    unittest.main()
