"""Retain failures from the original rule separately from program-analysis changes."""
from collections import Counter
from pathlib import Path
from unittest import TestCase

from evaluation.quality import ink_json_study as base, ink_json_sql_study as sql
from evaluation.quality import ink_json_fixed_study as fixed, ink_json_public as public
from evaluation.quality.scaling import digest, read


def counts(scores):
    return sum((scores[k]["total"] for k in base.MODELS),Counter())


class TextEvidence(TestCase):
    def test_rule_and_engine_isolation(self):
        old = counts(base.observations())
        corrected = counts(fixed.observations(fixed.ROOT/"locator"))
        improved = counts(fixed.observations())
        self.assertEqual((old["missing"],old["fn"],old["exact"],old["guardFailures"]),(50,20,318,10))
        self.assertEqual((corrected["missing"],corrected["unknown"],corrected["fn"],corrected["exact"]),(0,42,0,358))
        self.assertEqual((improved["selected"],improved["exact"],improved["guards"]),(300,400,100))
        self.assertEqual((improved["fp"],improved["fn"],improved["wrong"],improved["guardFailures"]),(0,0,0,0))
        self.assertEqual(read(base.ROOT/"checks.json")["engine"],read(fixed.ROOT/"locator/checks.json")["engine"])
        self.assertEqual(len(read(fixed.ROOT/"layer.json")),42)

    def test_non_nullable_case(self):
        c = counts(sql.observations())
        self.assertEqual((c["exact"],c["tp"],c["tn"],c["guards"],c["guardFailures"]),(40,20,20,10,0))

    def test_json_suite(self):
        path = fixed.ROOT/"public.json"
        self.assertEqual(digest(path),"5633c2078d15d66f708da5161e21a2af241b4e5d12be1bbf54ee323f934b5f03")
        r = read(path)
        self.assertEqual((r["pin"],r["content"],r["license"]),(public.PIN,public.CONTENT,public.LICENSE))
        self.assertEqual(r["adapter"],digest(Path(public.__file__)))
        for ext,layer in r["layers"].items():
            stats = public.score(r["labels"],layer["bits"])
            self.assertEqual(stats,layer["score"])
            self.assertEqual(stats["exact"],281 if ext=="raw" else 269)
            self.assertEqual(stats.get("wrong",0)+stats["fn"]+stats["fp"]+stats["lostUnknown"],0)
            self.assertEqual(sum(v for k,v in stats.items() if k.startswith("optional")),35)
