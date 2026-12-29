"""Local negative proofs are independent of unmodeled expression effects."""
import unittest

from jstring import Inspector


def query(path, source, token="paint()", *, view=None):
    raw = source.encode()
    view = view or Inspector({path: raw})
    p = raw.index(token.encode())
    return view.at(path, p, p + len(token.encode()), facts="reachability")["facts"]["reachability"]


class CompletionTests(unittest.TestCase):
    def test_unrelated_unknowns_leave_an_abrupt_exit_intact(self):
        for file, source in [
            ("a.py", "def rows():\n    yield 4\n    return\n    paint()"),
            ("a.py", "async def rows():\n    await prepare()\n    raise Error()\n    paint()"),
            ("a.py", "def rows():\n    return\n    # option\n    paint()\n    def local(): pass"),
            *((path, "function draw() { pending = true; return; paint(); }")
              for path in ("a.js", "a.ts", "a.tsx", "a.ets")),
            ("A.java", "class A { void draw() { hidden = 4; return; paint(); } }"),
        ]:
            with self.subTest(file=file, source=source):
                row = query(file, source)
                self.assertTrue(row["complete"], row)
                self.assertIs(row["mayReach"], False)
                self.assertEqual(row["basis"], "normal-completion")
                self.assertTrue(row["graphReasons"])
                self.assertEqual(row["selectedBlocks"], [])
                self.assertIn(row["evidence"][0]["role"], ("return", "throw"))

    def test_both_arms_or_forced_finally_must_transfer(self):
        for file, source, roles in [
            ("a.py", "def f(p):\n    yield 4\n    if p: return\n    else: raise E()\n    paint()",
             ["return", "throw"]),
            ("a.js", "function f(p){ unknown = 1; if (p) { return; } else throw 2; paint(); }",
             ["return", "throw"]),
            ("a.py", "def f(p):\n    try: yield p\n    finally: return\n    paint()", ["return"]),
        ]:
            with self.subTest(file=file, source=source):
                row = query(file, source)
                self.assertIs(row.get("mayReach"), False, row)
                self.assertEqual([e["role"] for e in row["evidence"]], roles)

    def test_no_inference_across_implicit_entry_or_incomplete_alternatives(self):
        for file, source in [
            ("a.py", "def f(p):\n    yield 1\n    if p: return\n    paint()"),
            ("a.py", "def f(p):\n    yield 1\n    if p: return\n    elif p: return\n    paint()"),
            ("a.py", "def f():\n    yield 1\n    try: raise E()\n    except E: pass\n    paint()"),
            ("a.py", "def f():\n    yield 1\n    with manager(): raise E()\n    paint()"),
            ("a.py", "def f():\n    return\n    def nested(): paint()"),
            ("a.js", "function f(k) { unknown=3; switch(k){case 1: return; case 2: paint();} }"),
            ("a.js", "function f() { return; function nested(){paint();} }"),
            ("a.js", "function f() { hidden=1; if (flag) return; paint(); }"),
            ("a.c", "void f(int k) { if(k)goto L; return; L:paint(); }"),
        ]:
            with self.subTest(source=source):
                self.assertIsNot(query(file, source).get("mayReach"), False)

    def test_a_partial_proof_cannot_escape_scope_or_work_limits(self):
        line = "    return\n"
        source = "def f():\n    yield 1\n" + line + "    x = 3\n" * 200 + "    paint()"
        self.assertIsNone(query("a.py", source).get("mayReach"))
        partial = "def f():\n    yield 1\n    return\n    if : pass\n    paint()"
        self.assertIsNot(query("a.py", partial).get("mayReach"), False)

    def test_eager_resolved_helpers_require_abrupt_completion_on_all_paths(self):
        for path, source in [
            ("a.py", "def stop(): raise E()\ndef work():\n    stop()\n    paint()"),
            ("a.js", "function stop(x){ if(x)throw 1; else throw 2; } function work(x){ stop(x); paint(); }"),
            ("A.java", "class A { static void stop(){ throw new Error(); } void work(){ stop(); paint(); }}"),
        ]:
            with self.subTest(path=path):
                row = query(path, source)
                self.assertIs(row["mayReach"], False, row)
                self.assertEqual(row["basis"], "normal-completion")
                self.assertEqual(set(step["role"] for step in row["evidence"]), {"call", "callee", "throw"})

    def test_normal_returns_deferred_calls_and_dynamic_binding_are_not_cuts(self):
        for header in ("def stop(): return 3",
                       "def stop():\n    if flag: return 7\n    raise E()",
                       "def stop():\n    try: raise E()\n    finally: return",
                       "def stop():\n    try: raise E()\n    except E: pass",
                       "async def stop(): raise E()",
                       "def stop():\n    raise E()\n    yield 1",
                       "def stop() -> Never: pass",
                       "@decorate\ndef stop(): raise E()",
                       "def stop(): stop()",
                       "def stop(): raise E()\nstop = other"):
            with self.subTest(header=header):
                source = header + "\ndef work():\n    stop()\n    paint()"
                self.assertIsNot(query("a.py", source).get("mayReach"), False)
        for expr in ("if flag: stop()", "flag and stop()", "lambda: stop()",
                     "try: stop()\n    except E: pass"):
            source = "def stop(): raise E()\ndef work(flag):\n    " + expr + "\n    paint()"
            self.assertIsNot(query("a.py", source).get("mayReach"), False)
        for modifier in ("async function", "function*"):
            source = modifier + " stop(){ throw 1; } function work(){ stop(); paint(); }"
            self.assertIsNot(query("a.js", source).get("mayReach"), False)

    def test_evidence_snapshot_invalidation_and_call_depth(self):
        source = "from ui import stop\ndef work():\n    stop()\n    paint()"
        files = {"a.py": source, "ui.py": "def stop(): raise E()"}
        base = Inspector(files)
        row = query("a.py", source, view=base)
        self.assertIs(row.get("mayReach"), False, row)
        self.assertIn(("ui.py", "throw"), {(s["file"], s["role"]) for s in row["evidence"]})
        updated = base.updated({**files, "ui.py": "def stop(): return"})
        self.assertIsNot(query("a.py", source, view=updated).get("mayReach"), False)
        self.assertEqual(row, query("a.py", source, view=base))
        for count, excluded in [(2, True), (12, False)]:
            source = "".join(f"def f{i}(): f{i+1}()\n" for i in range(count))
            source += f"def f{count}(): raise E()\ndef work():\n    f0()\n    paint()"
            self.assertEqual(query("a.py", source).get("mayReach") is False, excluded)
