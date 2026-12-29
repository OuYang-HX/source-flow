"""Type-dependent answers must never erase an unresolved branch or an effect."""
import unittest

from jstring import Inspector
from jstring.review import review


def selected(source, file="x.ts"):
    left, site, right = source.split("§")
    text = (left + site + right).encode()
    start = len(left.encode())
    return {file: text}, (file, start, start + len(site.encode()))


class DeclaredTruthTests(unittest.TestCase):
    def check(self, source, expected, conditional=False, file="x.ts"):
        data, args = selected(source, file)
        view = Inspector(data)
        before = view.at(*args, facts="truth")
        answer = view.at(*args, facts="declared_truth")["facts"]["declared_truth"]
        self.assertEqual(view.at(*args, facts="truth"), before)
        self.assertEqual(answer["verdict"], expected, source)
        self.assertIs(answer["complete"], expected != "unknown")
        self.assertEqual(bool(answer["reasons"]), expected == "unknown")
        self.assertEqual(answer["assumptions"], ["declared TypeScript types"] if conditional else [])
        self.assertEqual(answer["byteOffset"], dict(start=args[1], end=args[2]))
        self.assertLessEqual(answer["steps"], 4096)
        self.assertLessEqual(answer["states"], 128)
        self.assertLessEqual(len(answer["evidence"]), 64)
        return answer

    def test_infinite_primitive_partitions(self):
        self.check("function f(n: number) {return §n === n§;}", "unknown")
        self.check("function f(n: number) {return §n != null§;}", "always-true", True)
        self.check("function f(n: number) {return §n || true§;}", "always-true")
        self.check("function f(n: bigint) {return §n === n§;}", "always-true", True)
        self.check("function f(n: 0 | false | '') {return §n === 0§;}", "unknown")
        self.check("function f(n: string) {return §typeof n === 'string'§;}", "always-true", True)
        self.check("function f(n: 0n | 1n) {return §n === 1n§;}", "unknown")
        self.check("function f(s: symbol) {return §!s§;}", "always-false", True)

    def test_numeric_type_zero_includes_both_signs(self):
        for typ in ("0", "-0", "0 | -0", "1e999"):
            self.check("function f(n: " + typ + ") { return §1/n > 0§; }", "unknown")
        for init, direction in (("-0", "always-false"), ("0", "always-true")):
            self.check("let n: 0 = " + init + "; if (§1/n > 0§) {}", direction)

    def test_optional_undefined_and_non_null_falsy(self):
        self.check("const f = (x?: 0) => §x ?? true§;", "unknown", file="x.tsx")
        self.check("const f = (x?: false) => §x === null§;", "always-false", True)
        self.check("function f(x: 0|null) { return §x ?? 1§; }", "unknown")
        self.check("function f(x: null|undefined) {return §x ?? 1§;}", "always-true", True)
        self.check("function f(x: false | null) {return §x§;}", "always-false", True)
        self.check("function f(x?: boolean) {return §x !== undefined§;}", "unknown")

    def test_reachability_and_writes(self):
        self.check("function f(x: boolean){ if (!x) return; return §x§; }", "always-true")
        self.check("function f(x: true){ if (!x) return §true§; }", "unknown")
        self.check("function f(x: true){ return !x && §false§; }", "unknown")
        self.check("function f(x: number){ if (x) { x=0; return §x§; } }", "always-false")
        self.check("function f(x: boolean){let k=true; if(x) k=false; return §k§;}", "unknown")
        self.check("function f(x: boolean){const k=x; x=false; return §k§;}", "unknown")
        self.check("function f(x: 0|1){if (x===0) return false;return §x§;}", "always-true", True)

    def test_bailouts(self):
        for source in (
            "function f(x: any){return §x§;}",
            "function f(x: unknown){return §x as true§;}",
            "function f(x: string){const x=1;return §x§;}",
            "function f(x: string){return §x!§;}",
            "function f(){return §x§;let x=true;}",
            "function f(){return §!undefined§;var undefined=1;}",
            "function f(undefined: 0){return §!undefined§;}",
            "function f(x: string){p(); return §x == null§;}",
            "function f(x:true){while(x){return §x§;}}",
            "function f(x:true){return §0n+1§;}",
            "const z = false; if (§z§) { function g(){} }",
        ):
            with self.subTest(source=source):
                self.check(source, "unknown")
        self.check("function f(){return §true§;}", "unknown", file="x.js")

    def test_incremental_snapshot_recomputes_declarations(self):
        first, args = selected("// 界面\nfunction f(x: 'ab') { return §x§; }")
        second, q = selected("// 界面\nfunction f(x: null) { return §x§; }")
        self.assertEqual(args, q)
        old = Inspector(first)
        a = old.at(*q, facts="declared_truth")
        self.assertEqual(a["facts"]["declared_truth"]["verdict"], "always-true")
        a["facts"]["declared_truth"]["evidence"].clear()
        updated = old.updated(second)
        self.assertEqual(updated.at(*q, facts="declared_truth")["facts"]["declared_truth"]["verdict"],
                         "always-false")
        self.assertTrue(old.at(*q, facts="declared_truth")["facts"]["declared_truth"]["evidence"])

    def test_review_preserves_type_assumptions(self):
        files, (file, start, end) = selected("function f(x: 1) {return §x§;}")
        hit = dict(text="x", range=dict(byteOffset=dict(start=start, end=end)))
        record = dict(hit, file=file, metaVariables=dict(single=dict(N=hit)))
        msg = review(files, files, [record], captures="N", before_records=[record], facts="declared_truth")
        item, = msg["items"]
        self.assertTrue(item["needsReview"])
        self.assertIn("after-declared_truth-conditional-domain", item["reasons"])
        self.assertNotIn("verdict", item["after"]["facts"]["declared_truth"])
