"""Closure scope, erasure and definite assignment in strict TypeScript."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import type_alias_trial
from jstring import Inspector


def check(source):
    before, text, after = source.split("§")
    return Inspector({"file.ts": before+text+after}).at(
        "file.ts", len(before.encode()), len((before+text).encode()),
        facts="declared_truth")["facts"]["declared_truth"]


class AliasProofTests(unittest.TestCase):
    def test_independent_holdout_and_unremoved_excess_assumptions(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = type_alias_trial.run(root)
            self.assertEqual(result["cases"], 221)
            self.assertEqual(result["outcomes"], {"declared":75, "independent":42, "protected":100,
                                                 "extra-assumptions":4})
            self.assertEqual(result["transitions"]["unsupported/unsupported-direction/protected/protected"], 1)
            with self.assertRaises(ValueError):
                type_alias_trial.run(root)

    def test_browser_exotic_is_not_a_nullish_value(self):
        fact = check("type A=string|null; function f(v:A) {if (v!=null) return;return §v ?? true§;}")
        self.assertEqual((fact["verdict"], fact["assumptions"]), ("always-true", ["declared TypeScript types"]))
        fact = check("type A=string|null; function f(v:A) {if (v!=null) return;return §!v§;}")
        self.assertEqual((fact["verdict"], fact["assumptions"]), ("always-true", []))

    def test_alias_namespace_and_boundaries(self):
        intro = "type A=3;function outer(){type B=A;function inner(x:B){return §x§;}return inner;}"
        self.assertEqual(check(intro)["verdict"], "always-true")
        # B is a closed local type. A cannot resolve B from the outer scope.
        outer_reference = intro.replace("type A=3", "type A=B").replace("type B=A", "type B=3")
        self.assertEqual(check(outer_reference)["verdict"], "always-true")
        for sample in (
            outer_reference.replace("x:B", "x:A"),
            intro.replace("type B=A", "type B=A;type A=0"),
            intro.replace("type A=3", "type A=A|0"),
            "type A=false;type A=true;function f(x:A){return §x§;}",
            "type A=true;function f(){let x:A;return §x§;}",
            "type A=true;function f(flag:boolean){let x:A;if(flag)x=true;return §x§;}",
            "function undefined(){return §undefined§;}",
            "const undefined=12;function f(){return §!undefined§;}",
            "function outer(undefined:number){ function f(){return §undefined§;}return f;}",
            "function f(){const undefined=3;return §undefined§;}",
        ):
            with self.subTest(sample=sample):
                self.assertFalse(check(sample)["complete"])
        for n, valid in ((16, True), (17, False)):
            text = "type A0=1;" + "".join(f"type A{i}=A{i-1};" for i in range(1, n))
            self.assertEqual(check(text+f"function f(x:A{n-1}){{return §x§;}}")["complete"], valid)
