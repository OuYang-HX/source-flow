"""Snapshot-only integer transfers between drawing modules."""
from unittest import TestCase

from jstring import Inspector, Request


GAIN = "export function gain(n) { return n * 2; }"
LINK = "import { gain } from './hue';"
SITE = "emit(gain(x))"
RANGE = dict(helpers="snapshot", selection="argument", argument=0,
             minParameter=0, maxParameter=4, minAllowed=0, maxAllowed=7)


def ask(source, modules, selected=SITE, ext="js", fact="guarded_range", options=RANGE):
    path = "art/board." + ext
    start = source.encode().index(selected.encode())
    request = Request(path, start, start + len(selected.encode()), fact, options)
    return Inspector({path: source, **modules}).decide(request).answer["facts"][fact]


class EcmaRangeLinks(TestCase):
    def test_named_alias_and_explicit_suffix(self):
        for ext in ("js", "ts", "tsx", "ets"):
            with self.subTest(ext=ext):
                kind = "" if ext == "js" else ": number"
                void = "" if ext == "js" else ": void"
                source = (f'import {{ gain as double }} from "./hue.{ext}";\n'
                          f"function paint(x{kind}){void} {{ emit(double(x)); }}")
                helper = f"export function gain(n{kind}){kind} {{ return n * 2; }}"
                f = ask(source, {"art/hue." + ext: helper}, "emit(double(x))", ext)
                self.assertEqual(f["comparison"], "present")
                self.assertEqual((f["minimum"], f["maximum"], f["above"]), (0, 8, 1))
                call, = f["calls"]
                self.assertEqual((call["sourceFile"], call["targetFile"]),
                                 ("art/board." + ext, "art/hue." + ext))

    def test_transitive_import_uses_helper_scope(self):
        source = LINK + " function paint(x) { emit(gain(x)); }"
        modules = {"art/hue.js": "import { trim } from './tone'; "
                   "export function gain(n) { return trim(n) + 1; }",
                   "art/tone.js": "export function trim(n) { return n + 2; }",
                   "other/tone.js": "export function trim(n) { return n + 9; }"}
        f = ask(source, modules)
        self.assertEqual((f["comparison"], f["minimum"], f["maximum"]), ("absent", 3, 7))
        self.assertCountEqual([(c["sourceFile"], c["targetFile"]) for c in f["calls"]],
                              [("art/board.js", "art/hue.js"), ("art/hue.js", "art/tone.js")])

    def test_whole_condition(self):
        selected = "if (gain(x) > 3) { emit(x); }"
        source = LINK + " function paint(x) { " + selected + " }"
        f = ask(source, {"art/hue.js": GAIN}, selected, fact="condition_state",
                options=dict(helpers="snapshot", property="always-true", minParameter=0, maxParameter=4))
        self.assertEqual((f["comparison"], f["trueCount"], f["falseCount"]), ("absent", 3, 2))

    def test_missing_ambiguous_or_incompatible_modules(self):
        source = LINK + " function paint(x) { emit(gain(x)); }"
        for modules in ({}, {"art/hue.ts": GAIN}, {"art/hue.js": GAIN, "art/hue.mjs": GAIN},
                        {"art/hue.js": GAIN.removeprefix("export ")},
                        {"art/hue.js": "export { gain } from './tone';", "art/tone.js": GAIN},
                        {"art/hue.js": GAIN + " tint(1);"}):
            with self.subTest(files=list(modules)):
                self.assertEqual(ask(source, modules)["comparison"], "unknown")

    def test_shadowing_and_non_static_bindings(self):
        for prefix, body in ((LINK, "let gain = x; emit(gain(x));"),
                             (LINK, "emit(gain(x)); let gain = x;"),
                             (LINK + LINK, "emit(gain(x));"),
                             (LINK, "import('./tone'); emit(gain(x));"),
                             ("import * as gain from './hue';", "emit(gain(x));"),
                             ("import { gain } from '../hue';", "emit(gain(x));")):
            with self.subTest(prefix=prefix, body=body):
                src = prefix + " function paint(x) { " + body + " }"
                self.assertEqual(ask(src, {"art/hue.js": GAIN, "hue.js": GAIN})["comparison"], "unknown")
