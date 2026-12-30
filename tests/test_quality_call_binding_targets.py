"""Target identity, lexical shadowing, and the independent replay protocol."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from evaluation.quality import call_binding_targets as replay
from jstring import Inspector
from jstring.call_binding import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def inspect_one(resolver, file, span):
    node = resolver.ev.exact_node(file, *span)
    return describe(resolver, file, node, SimpleNamespace(node=enclosing(node), lang="python"))


def inspect_many(file, source, spans, fact):
    assert fact == "call_binding"
    resolver = TypedCalls(Inspector({file: source}).evaluator)
    return [inspect_one(resolver, file, span) for span in spans]


def selected(prefix, call):
    span = (len(prefix.encode()), len((prefix + call).encode()))
    return inspect_many("labels.py", prefix + call, [span], "call_binding")[0]


class CallBindingTargetReplay(unittest.TestCase):
    def test_locked_inputs_and_outcomes(self):
        self.assertEqual(len(replay.examples()), 51)
        rows = replay.assess(inspect_many)
        self.assertEqual(rows, replay.assess())
        self.assertEqual(replay._summary(rows), {"conditional": 19, "protected": 32})
        self.assertNotIn(b'"source":', replay.encode(rows))
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "reference.json"
            destination.write_bytes(replay.encode(rows))
            replay.compare(rows, destination)
            rows[0]["answer"]["evidence"][0]["byteOffset"]["end"] += 1
            with self.assertRaisesRegex(ValueError, "full-response"):
                replay.compare(rows, destination)
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                replay.examples(destination)

    def test_same_name_assignment_inside_an_argument(self):
        decorated = "def keep(f): return f\n@keep\ndef label(x): return x\n"
        owner = "class Tile:\n    def label(view, x): return x\n"
        for prefix, call in (
            (decorated + "def show(): return ", "label((label:=2))"),
            (owner + "def show(): return ", "Tile().label((Tile:=2))"),
            (owner + "def show(): return ", "Tile.label((Tile:=2),3)"),
            (owner + "def show():\n    view=Tile()\n    return ", "view.label((Tile:=2))"),
        ):
            with self.subTest(call=call):
                answer = selected(prefix, call)
                self.assertEqual(answer["contract"], "unknown")
                self.assertTrue(answer["reasons"])
        self.assertEqual(selected(decorated + "def show(): return ", "label((count:=2))")["contract"],
                         "compatible")
        self.assertEqual(selected(owner + "def show():\n    view=Tile()\n    return ",
                                  "view.label((count:=2))")["contract"], "compatible")

    def test_private_formals_do_not_match_external_keywords_by_spelling(self):
        prefix = "class Tile:\n    def draw(self, __tone): return __tone\n"
        for call in ("Tile().draw(__tone=2)", "Tile().draw(_Tile__tone=2)", "Tile.draw(0, __tone=2)"):
            with self.subTest(call=call):
                row = selected(prefix, call)
                self.assertEqual(row["contract"], "unknown")
                self.assertFalse(row["evidence"])
        public = prefix.replace("__tone", "__tone__")
        self.assertEqual(selected(public, "Tile().draw(__tone__=2)")["contract"], "compatible")

    def test_module_return_is_not_an_invocation_context(self):
        row = selected("def plot(n): return n\nreturn ", "plot(1)")
        self.assertEqual(row["contract"], "unknown")

    def test_snapshot_replacement_keeps_cached_failures_local(self):
        text = "def stamp(x=1): return x\nstamp()"
        file = "labels.py"
        start = text.index("stamp()")
        old = Inspector({file: text + "\nmeta=stamp.__defaults__\n"})
        new = old.updated({file: text})
        for view, status in ((old, "unknown"), (new, "compatible"), (old, "unknown")):
            result = view.at(file, start, len(text), facts="call_binding")
            self.assertEqual(result["facts"]["call_binding"]["contract"], status)

    def test_guard_failure_caches_only_text_and_eviction_is_transparent(self):
        base = "def trace(x=0): return x\n"
        call = "trace()"
        sources = {f"row{i}.py": base + ("meta=trace.__defaults__\n" if i % 2 else "") + call
                   for i in range(130)}
        resolver = TypedCalls(Inspector(sources).evaluator)
        initial = {}
        for i in [*range(130), 0, 1]:
            file = f"row{i}.py"
            end = len(sources[file])
            answer = inspect_one(resolver, file, (end - len(call), end))
            self.assertEqual(answer["contract"], "unknown" if i % 2 else "compatible")
            self.assertEqual(answer, initial.setdefault(i, answer))
            self.assertLessEqual(len(resolver._call_binding_modules), 128)
        for checks in resolver._call_binding_modules.values():
            for guard in checks.values():
                self.assertNotIsInstance(guard, BaseException)
