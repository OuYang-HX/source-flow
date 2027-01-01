"""Public position queries over source only."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, native_text_choices
from jstring.review import review
from jstring.review_queue import select
from tests.test_dfa_questions import table, influence
from tests.test_review_contract import record

PAINT = {
    "plot.cpp": 'void paint(bool hot, bool wide){ const char *t = hot ? "蓝" "青" : "灰白"; draw(t); }',
    "plot.c": 'void paint(_Bool hot, _Bool wide){ const char *t = hot ? "蓝" "青" : "灰白"; draw(t); }',
    "plot.rs": 'fn paint(hot: bool, wide: bool){ let t = if hot { "蓝青" } else { "灰白" }; draw(t); }'
}


def _review(path, source, fact, spec):
    report = review(None, {path: source.encode()}, [record(path, source, "t")], captures="X",
                    facts=fact, contract=spec)
    return bool(select(report, fact.replace("_", "-"))[0])


class NativeTextQuestions(TestCase):
    def test_shared_partition_and_witness_order(self):
        for path, source in PAINT.items():
            with self.subTest(path=path):
                offset = source.encode().rindex(b"t")
                def ask(fact, options):
                    return Request(path, offset, offset+1, fact, options)
                requests = [
                    ask("text_structure", table()),
                    ask("text_shape", dict(region="leading", minimum=1, symbol="蓝")),
                    ask("input_influence", influence()),
                    ask("input_influence", dict(influence(), mask=2)),
                    ask("input_influence", dict(model="length", mask=3)),
                    ask("input_influence", dict(model="text", mask=1)),
                ]
                with patch.object(native_text_choices, "evaluate", wraps=native_text_choices.evaluate) as fn:
                    results = Inspector({path: source}).decide_many(requests)
                self.assertEqual(fn.call_count, 1)
                self.assertEqual([r.reason.value for r in results], ["solved"]*len(requests))
                data = [r.answer["facts"][req.fact] for req, r in zip(requests, results)]
                for result in data[:2]:
                    self.assertEqual(result["matching"], [1,3])
                    self.assertEqual([p["changesMatch"] for p in result["parameters"]], [True,False])
                self.assertEqual([v["comparison"] for v in data[2:]], ["changes","stable","stable","changes"])
                self.assertEqual(data[2]["changeWitness"], [0,2])
                self.assertNotIn("灰白", repr(data))

    def test_unknown_and_queue(self):
        for path, source in PAINT.items():
            with self.subTest(path=path):
                self.assertTrue(_review(path, source, "input_influence", influence()))
                self.assertFalse(_review(path, source, "input_influence", dict(influence(), mask=2)))
                absent = dict(table(), alphabet="虹")
                self.assertFalse(_review(path, source, "text_structure", absent))
                self.assertTrue(_review(path, source.replace('"灰白"', 'other()'), "text_structure", absent))
                self.assertTrue(_review(path, source, "input_influence", dict(influence(), mask=4)))
