"""A cached declaration may not cache the caller or change the limits."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, accumulator_writes as writers
from tests.test_accumulator_origins import NAME, SITE, FACT
from tests.test_accumulator_writes import SINGLE, OPTS, SRC


def query(src,n=0,opts=OPTS):
    marker = SITE.encode()
    offset = src.encode().index(marker)
    for _ in range(n):
        offset = src.encode().index(marker,offset+len(marker))
    return Request(NAME,offset,offset+len(marker),FACT,dict(opts))


def several():
    return SRC+'def second(tint):\n    b = []\n    a = []\n    swap(a, b, "gold", tint)\n    draw("".join(b))\n'


class WriterPlans(TestCase):
    def test_reuse_declarations_only_and_detach_answers(self):
        src = several()
        view = Inspector({NAME:src})
        qs = [query(src),query(src,1,SINGLE),query(src,1),query(src,0,SINGLE)]
        with patch.object(writers,"_body",wraps=writers._body) as calls:
            out = view.decide_many(qs)
        self.assertEqual(calls.call_count,2)
        for q,result in zip(qs,out,strict=True):
            self.assertEqual(result.to_dict(),Inspector({NAME:src}).decide(q).to_dict())
        self.assertEqual([a.answer["facts"][FACT]["comparison"] for a in out],
                         ["parameter-component","literal-only","literal-only","parameter-component"])
        out[0].answer["facts"][FACT]["nodes"][0]["storageEvents"][-1]["path"].clear()
        self.assertEqual(view.decide(qs[0]).to_dict(),Inspector({NAME:src}).decide(qs[0]).to_dict())

    def test_charge_cold_work_and_do_not_cache_partial_results(self):
        src = several()
        warmed = Inspector({NAME:src})
        q = query(src,1,SINGLE)
        self.assertEqual(warmed.decide(q).reason.value,"solved")
        seen = set()
        for budget in (1,100,180,240,280,320,360,400,512,1024):
            cold = Inspector({NAME:src})
            warmed._ensure_callers().max_work = budget
            cold._ensure_callers().max_work = budget
            a,b = warmed.decide(q),cold.decide(q)
            self.assertEqual(a.to_dict(),b.to_dict(),budget)
            seen.add(a.reason.value)
        self.assertEqual(seen,{"exhausted","solved"})
        bad = Inspector({NAME:src.replace("alias.append(value)","unknown(value)")})
        self.assertEqual(bad.decide(query(src.replace("alias.append(value)","unknown(value)"))).reason.value,
                         "unsupported")
        self.assertIsNone(bad._ensure_callers()._writer_plans)

    def test_updated_helper_is_rebound_in_new_snapshot(self):
        src = several()
        q = query(src,1,SINGLE)
        old = Inspector({NAME:src}).decide(q)
        changed = src.replace("right, first)","right, second)").replace("left, second)","left, first)")
        new = Inspector({NAME:changed}).decide(query(changed,1,SINGLE))
        self.assertEqual(old.answer["facts"][FACT]["comparison"],"literal-only")
        self.assertEqual(new.answer["facts"][FACT]["comparison"],"parameter-component")

    def test_implicit_and_failed_lookups_cannot_use_plan(self):
        src = several().replace("def second(tint):","def second(tint, swap):")
        view = Inspector({NAME:src})
        a,b = view.decide_many([query(src,0,SINGLE),query(src,1,SINGLE)])
        self.assertEqual((a.reason.value,b.reason.value),("solved","unsupported"))
        self.assertEqual(b.to_dict(),Inspector({NAME:src}).decide(query(src,1,SINGLE)).to_dict())
