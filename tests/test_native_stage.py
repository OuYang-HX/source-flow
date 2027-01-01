from dataclasses import replace
from unittest import TestCase

from jstring import Inspector, Request
from tests.test_native_cells import PRE
from tests.test_native_records import BASE, BODY


FACT = "input_influence"


def sample(ext, storage, *, other="y+0", early=False):
    field = storage == "fields"
    slot = "p.a" if field else "a[0]"
    head = BASE[ext]+BODY[ext] if field else PRE[ext]
    test = "if x>0" if ext == "rs" else "if (x>0)"
    prefix = head + test + "{" + slot + "=y;}else{" + slot + "=" + other + ";}"
    if early:
        prefix += test + "{return;}"
    call = ("show" if field else "point")+"("+slot+")"
    path = "panel."+ext
    ev = Inspector({path:prefix+call+";}"})
    q = Request(path, len(prefix), len(prefix)+len(call), FACT,
                dict(model="arguments", mask=1, outputMask=1, storage=storage))
    return ev, q


class NativeArgumentArrival(TestCase):
    def test_arrival_uses_the_same_storage_graph(self):
        for ext in BASE:
            for storage in ("indexed", "fields"):
                with self.subTest(ext=ext, storage=storage):
                    ev, q = sample(ext, storage)
                    items = [q, replace(q, contract=dict(q.contract, mask=2)), q]
                    batch = ev.decide_many(items)
                    self.assertEqual([v.to_dict() for v in batch], [ev.decide(r).to_dict() for r in items])
                    results = [d.answer["facts"][FACT] for d in batch]
                    self.assertEqual([r["comparison"] for r in results], ["stable", "changes", "stable"])
                    self.assertEqual([r["reached"] for r in results], [4, 4, 4])
                    ev, q = sample(ext, storage, other="y+1")
                    self.assertEqual(ev.decide(q).answer["facts"][FACT]["comparison"], "changes")
                    ev, q = sample(ext, storage, early=True)
                    self.assertEqual(ev.decide(q).to_dict()["reason"], "unsupported")
