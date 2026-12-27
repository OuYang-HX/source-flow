"""Only fresh, bounded Python string tables can be folded."""
import unittest

from jstring import Evaluator


def lookup(source, expr, *, explain=False):
    start = source.encode().rindex(expr.encode())
    return Evaluator({"panel.py": source}, explain=explain).at(
        "panel.py", start, start + len(expr.encode()), text=expr)


class PythonTableTests(unittest.TestCase):
    def test_direct_literal_and_concatenation(self):
        expr = r'{"home": "首\u9875", "tab": "📚"}["home"] + "!"'
        self.assertEqual(lookup(f"caption({expr})", expr).values, ("首页!",))
        for value, expected in [('""', ''), ('"标题"', '标题'), (r'r"\n"', r'\n')]:
            expr = '{"🔖": ' + value + '}["🔖"]'
            self.assertEqual(lookup(f"caption({expr})", expr).values, (expected,))

    def test_adjacent_local_read(self):
        expr = 'labels["home"]'
        for use in [f"return {expr}", f"caption({expr})", f"title = {expr}\n    return title"]:
            source = 'def draw():\n    labels = {"home": "首页"}\n    # UI\n    ' + use
            with self.subTest(use=use):
                self.assertEqual(lookup(source, expr).values, ("首页",))
        source = 'def draw():\n    labels = {"home": "首页"}; return labels["home"]'
        self.assertEqual(lookup(source, expr).values, ("首页",))

    def test_known_key_and_source_positions(self):
        source = '''def draw():
    key = "ho" + "me"
    labels = {
        "news": "新闻",
        "home": "首页",
    }
    title = labels[key]
    return title
'''
        value = lookup(source, "title", explain=True)
        self.assertEqual(value.values, ("首页",))
        self.assertEqual(value, lookup(source, "title"))
        steps = value.to_dict()["explanation"]["steps"]
        locations = [(s["op"], s.get("line")) for s in steps]
        self.assertIn(("field", 5), locations)
        self.assertIn(("lookup", 7), locations)
        self.assertNotIn(4, [s.get("line") for s in steps])
        self.assertIn(2, [s.get("line") for s in steps])

    def test_nonliteral_or_duplicate_entries_never_give_a_partial_answer(self):
        for items in ['**overrides', '"home": "目录"', r'"h\u006fme": "首页"', 'k: "标题"',
                      'load(): "标题"', '"extra": load()', '"nested": {"k": "v"}',
                      '"other": f"{name}"', '"data": b"data"', '"other": 5']:
            expr = '{"home": "首页", ' + items + '}["home"]'
            with self.subTest(items=items):
                self.assertEqual(lookup(f"caption({expr})", expr).kind, "unknown")

    def test_unsupported_keys_and_missing_entries(self):
        for key in ['"absent"', "k", "flag", "get_key()", '"home",', '"home","x"', '1:', 'b"home"']:
            expr = '{"home":"首页", "other":"其他"}[' + key + ']'
            source = 'def draw(k, compact):\n    flag = "home" if compact else "other"\n    return ' + expr
            with self.subTest(key=key):
                self.assertEqual(lookup(source, expr).kind, "unknown")

    def test_mutation_alias_and_escape(self):
        expr = 'labels["home"]'
        for stmt in ['labels["home"] = "目录"', 'del labels["home"]', 'labels.clear()',
                     'labels.update({"home":"目录"})', 'other = labels', 'send(labels)',
                     'if compact: labels["home"] = "目录"', 'labels = alias', 'pass']:
            source = 'def draw(compact):\n    labels = {"home": "首页"}\n    ' + stmt + '\n    return ' + expr
            with self.subTest(stmt=stmt):
                self.assertEqual(lookup(source, expr).kind, "unknown")

    def test_scope_and_same_statement_effects(self):
        expr = 'labels["home"]'
        for source in [
            'labels = {"home":"首页"}\ncaption(labels["home"])',
            'def draw():\n    alias = labels = {"home":"首页"}\n    return labels["home"]',
            'def draw():\n    labels = {"home":"首页"}\n    return labels.pop("home") + labels["home"]',
            'def draw():\n    labels = {"home":"首页"}\n    caption(clear(labels), labels["home"])',
            'def draw():\n    labels = {"home":"首页"}\n    caption(labels["home"], labels)',
            'def draw():\n    labels = {"home":"首页"}\n    if compact: return labels["home"]',
        ]:
            with self.subTest(source=source):
                self.assertEqual(lookup(source, expr).kind, "unknown")

    def test_table_entry_limit(self):
        for count in [32, 33]:
            entries = ", ".join(f'"k{i}": "v{i}"' for i in range(count))
            expr = '{' + entries + '}["k0"]'
            result = lookup(f"caption({expr})", expr)
            self.assertEqual(result.kind, "constant" if count == 32 else "unknown")
