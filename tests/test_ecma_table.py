"""Static, own-string fields only. These fixtures require no JS runtime."""
import unittest

from jstring import Evaluator


class EcmaTableTests(unittest.TestCase):
    def check(self, marked, expected=None, ext="js"):
        path = "panel." + ext
        prefix, rest = marked.split("«")
        expr, suffix = rest.split("»")
        start = len(prefix.encode())
        for explain in (False, True):
            with self.subTest(ext=ext, explain=explain):
                ev = Evaluator({path: prefix + expr + suffix}, explain=explain)
                self.assertIsNone(ev.source_error(path))
                result = ev.at(path, start, start + len(expr.encode()), text=expr)
                if expected is None:
                    self.assertEqual(result.kind, "unknown", result)
                else:
                    self.assertEqual(result.values, (expected,), result)
                    if explain:
                        ops = [s["op"] for s in result.to_dict()["explanation"]["steps"]]
                        self.assertIn("field", ops)

    def test_own_fields_by_key_or_name(self):
        for ext in ("js", "tsx", "ts", "ets"):
            self.check('''const home = "首页";
                const labels = Object.freeze({ home: home, "tab-2": "目录" });
                const key = "tab-" + "2";
                const title = «labels.home + " · " + labels[key]»;
            ''', "首页 · 目录", ext)

    def test_nested_and_shadowed_bindings(self):
        self.check('''function panel() {
                const labels = Object.freeze({home: '首页'});
                return «labels["home"]»;
            }''', "首页")
        self.check('''const labels = Object.freeze({home: '首页'});
            function panel() { return «labels.home»; }''', "首页")
        self.check('''const labels = Object.freeze({home: '首页'});
            function panel(labels) { return «labels.home»; }''')

    def test_dynamic_unknown_or_unavailable_key(self):
        for expr in ("labels", "labels[dynamic]", "labels[flag ? 'home' : 'tab']",
                     "labels.missing", "labels.toString", "labels.home()"):
            with self.subTest(expr=expr):
                self.check('const labels = Object.freeze({home:"A", tab:"B"}); «' + expr + '»;')

    def test_only_direct_frozen_literals(self):
        for init in ['{home:"A"}', 'Object.freeze(other)', 'Object.freeze({home:"A"}, extra)',
                     'Object.seal({home:"A"})', 'custom.freeze({home:"A"})',
                     'Object.freeze?.({home:"A"})']:
            with self.subTest(init=init):
                self.check('const labels = ' + init + '; «labels.home»;')
        self.check('let labels = Object.freeze({home:"A"}); «labels.home»;')

    def test_reject_entire_table_on_unsupported_fields(self):
        for extra in ['...other', 'get tab() { return "B"; }', 'tab() {}', 'tab',
                      'tab: {name:"B"}', 'tab: dynamic', 'tab: 3', '[key]: "B"',
                      '"home": "B"', '__proto__: "B"', 'constructor: "B"', 'prototype: "B"',
                      ', '.join('field%d: "B"' % i for i in range(32))]:
            with self.subTest(extra=extra):
                self.check('const labels = Object.freeze({home: "A", ' + extra + '}); «labels.home»;')

    def test_writes_and_deletions(self):
        for stmt in ['labels.home = "B";', 'delete labels.home;', 'labels[key] += "B";',
                     'function edit() { labels.home = "B"; }']:
            with self.subTest(stmt=stmt):
                self.check('const labels = Object.freeze({home:"A"}); ' + stmt + ' «labels.home»;')

    def test_shadowed_or_replaced_object(self):
        declaration = 'const labels = Object.freeze({home: "A"}); «labels.home»;'
        for before in ['const Object = other;', 'import Object from "./custom";',
                       'Object.freeze = custom;', 'globalThis.Object = other;',
                       'this.Object.freeze = custom;', 'const alias = {Object}; alias.Object.freeze = custom;',
                       'const alias = Object; alias.freeze = custom;']:
            with self.subTest(before=before):
                self.check(before + declaration)
        self.check('function panel(Object) {' + declaration + '}')
        self.check('function panel({Object}) {' + declaration + '}')
        self.check('const Object = other; function panel() {' + declaration + '}')
