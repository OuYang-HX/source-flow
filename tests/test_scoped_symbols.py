"""An exact occurrence is the key, even when several locals reuse the name."""
import unittest

from jstring import Inspector
from jstring.inspection import STANDARD
from jstring.review import _Site

def marked(source, path="Pad.java", **others):
    before, focus, after = source.split("§")
    start = len(before.encode())
    data = {path: before+focus+after, **others}
    return Inspector(data), (path, start, start+len(focus.encode()))


def lookup(body):
    view, site = marked("class Pad { int r; void f(int n) { "+body+" } }")
    return view.at(*site, facts="scoped_symbols")["facts"]["scoped_symbols"]


class ScopedSymbolsTests(unittest.TestCase):
    def test_handler_identity_and_external_writes(self):
        view, site = marked("""class Pad { int e;
        void f(int count) { try { count++; }
            catch (IllegalStateException §e§) { e = null; use(e); }
            catch (RuntimeException e) { use(e); }
            finally { this.e = count; }
        }}""")
        facts = view.at(*site, facts="scoped_symbols,symbols")["facts"]
        self.assertFalse(facts["symbols"]["complete"])
        row = facts["scoped_symbols"]
        self.assertTrue(row["complete"], row)
        x, = row["symbols"]
        self.assertEqual((x["kind"], x["name"], x["stable"]), ("parameter", "e", False))
        self.assertNotIn("initializer", x)
        self.assertEqual([v["line"] for v in x["writes"]+x["reads"]], [3, 3])
        raw = view.evaluator.root_of(site[0]).text
        scope = x["scope"]["byteOffset"]
        self.assertEqual(raw[scope["start"]:scope["end"]], b"{ e = null; use(e); }")

    def test_multi_catch_and_disjoint_uses(self):
        answer = lookup("try { f(n); } catch (ArithmeticException | ClassCastException r) { use(§r§); }")
        self.assertTrue(answer["complete"], answer)
        x, = answer["symbols"]
        self.assertEqual((len(x["reads"]), x["writes"]), (1, []))
        self.assertFalse(lookup("try{} catch(Exception r){} use(§r§);")["complete"])

    def test_direct_label_crossing_is_not_stable(self):
        row = lookup("switch(n){ case 2: int r=0; use(r); break; default: §r§=n; use(r); }")
        self.assertTrue(row["complete"], row)
        s, = row["symbols"]
        self.assertEqual((s["stable"], len(s["reads"]), len(s["writes"])), (False, 2, 2))
        bare = lookup("switch(n){ case 2: int r=1; use(§r§); }")
        self.assertFalse(bare["symbols"][0]["stable"])

    def test_braces_separate_two_locals_and_a_field(self):
        r = lookup("switch(n){ case 1: {int r=4; use(§r§); break;} default: {int r=3; r++;} } r=2;")
        x, = r["symbols"]
        self.assertEqual((x["stable"], len(x["writes"]), len(x["reads"])), (True, 1, 1))

    def test_label_is_not_a_variable_read(self):
        r = lookup("int §root§=1; root: while(n>0){ n--; if(n==2)break root; use(root); }")
        s, = r["symbols"]
        self.assertEqual(len(s["reads"]), 1)

    def test_rejects_partial_answers(self):
        for clause in ("Runnable a = () -> use(r);", "class Nested { void run(){ use(r); } }",
                       "try(Stream s = load()){ use(r); }", "if(x instanceof String y){ use(r); }",
                       "{int r=3;}", "switch(n) {default -> use(r);}"):
            with self.subTest(clause=clause):
                result = lookup("int §r§=1; "+clause)
                self.assertEqual((result["complete"], result["symbols"]), (False, []))
                self.assertTrue(result["reasons"])
        for token in ("this.§r§", "§n+1§", "§missing§"):
            self.assertFalse(lookup("use("+token+");")["complete"])

    def test_scope_cache_is_detached_and_review_redacts_names(self):
        view, (f, a, b) = marked("class Pad { void f(){ int §paperSize§=3; use(paperSize); }}")
        def facts():
            return view.at(f,a,b,facts="scoped_symbols")["facts"]
        r = facts()
        r["scoped_symbols"]["symbols"][0]["reads"].clear()
        self.assertEqual(len(facts()["scoped_symbols"]["symbols"][0]["reads"]), 1)
        entry = _Site(f, None, "expr", (a,b), (a,b), facts=facts())
        self.assertNotIn("paperSize", str(entry.render(False)))
        self.assertIn("paperSize", str(entry.render(True)))
        self.assertNotIn("scoped_symbols", STANDARD)

    def test_formal_parameter_and_unsupported_language(self):
        r = lookup("try { use(§n§); } catch (Exception ex){n++;}")
        self.assertEqual(len(r["symbols"][0]["reads"]), 2)
        view, site = marked("def f(t): return §t§", path="x.py")
        self.assertFalse(view.at(*site, facts="scoped_symbols")["facts"]["scoped_symbols"]["complete"])
