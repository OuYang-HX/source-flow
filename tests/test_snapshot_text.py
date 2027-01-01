"""An earlier read owns its width even when a later read is queried first."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Reason, accumulator_origins as storage
from jstring.review_queue import select
from tests.test_accumulator_origins import FACT, QUERY, ask, graph, picture


STEPS = '''def picture():
    b = ["moss"]
    alias = b
    first = "".join(alias)
    alias.append("y")
    later = "".join(b)
    b.append(first)
    draw("".join(b))
'''


class SnapshotText(TestCase):
    def test_immutable_content_and_independent_reports(self):
        flat = 'def picture():\n    b = ["mossymoss"]\n    draw("".join(b))\n'
        p = picture(flat, STEPS)
        self.assertEqual(p["items"][0]["textDelta"]["comparison"], "equal")
        self.assertFalse(select(p, "text-change")[0])
        final, early = [n for n in graph(p)["nodes"] if n["kind"] == "text-join"]
        self.assertEqual([len(n["edges"]) for n in (final, early)], [3, 1])
        self.assertEqual(final["edges"][0]["to"], early["edges"][0]["to"])
        self.assertEqual([e["action"] for e in final["storageEvents"]],
                         ["create", "alias", "snapshot", "append", "snapshot", "append"])
        self.assertEqual(len(early["storageEvents"]), 2)
        single = picture(after=STEPS)
        self.assertFalse(select(single, "argument-agreement")[0])
        for k, bad in (("identity", 1), ("count", 1), ("action", "remove")):
            altered = deepcopy(single)
            graph(altered)["nodes"][0]["storageEvents"][2][k] = bad
            self.assertTrue(select(altered, "argument-agreement")[0])

    def test_linear_replay_in_both_orders(self):
        prefix = STEPS[:STEPS.index("    b.append(first)")]
        for target, widths in (("first + later", [1, 2]), ("later + first", [2, 1])):
            seen = []
            original = storage._Prefix.statement

            def track(self, stmt):
                seen.append(stmt.start_byte)
                original(self, stmt)

            with patch.object(storage._Prefix, "statement", track):
                result = ask(prefix + f"    draw({target})\n", target, opts=QUERY)
            self.assertEqual(result.reason, Reason.SOLVED)
            joins = [n for n in result.answer["facts"][FACT]["nodes"] if n["kind"] == "text-join"]
            self.assertEqual([len(n["edges"]) for n in joins], widths)
            self.assertEqual(len(seen), 4)
            self.assertEqual(seen, sorted(set(seen)))

    def test_rebinding_between_reads_and_replacing_a_scalar(self):
        src = '''function label() {
            let a = ["m"];
            const old = a;
            let x = old.join("");
            a = ["s"];
            old.push("d");
            x = a.join("");
            old.push(x);
            draw(old.join(""));
        }'''
        r = ask(src, 'old.join("")', 'Label.js', QUERY)
        self.assertEqual(r.reason, Reason.SOLVED)
        nodes = r.answer["facts"][FACT]["nodes"]
        self.assertEqual([(n["identity"], len(n["edges"])) for n in nodes if n["kind"]=="text-join"],
                         [(0, 3), (1, 1)])

    def test_unsupported_effects_before_a_read(self):
        for stmt in ('part = ":".join(alias)', 'part = "".join(other)',
                     'part = side(alias)', 'alias = "".join(alias)', 'part = "".join([alias])'):
            source = STEPS.replace('later = "".join(b)', stmt)
            with self.subTest(stmt=stmt):
                self.assertEqual(ask(source).reason, Reason.UNSUPPORTED)
                self.assertTrue(select(picture(STEPS, source), "text-change")[0])

    def test_width_limit_applies_to_nested_snapshots(self):
        src = STEPS.replace("moss", "a"*800).replace("    draw(",
            '    again = "".join(b)\n    b.append(again)\n    b.append(again)\n    draw(')
        p = picture(src, src)
        self.assertTrue(graph(p)["complete"])
        self.assertEqual(p["items"][0]["textDelta"]["comparison"], "unknown")
        self.assertTrue(select(p, "text-change")[0])
