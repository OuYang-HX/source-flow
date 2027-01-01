from collections import Counter
from os import getenv
from unittest import TestCase, skipUnless

from evaluation.quality import native_ribbons_fixed_study as study
from evaluation.quality.scaling import digest


class NativeRibbonRecords(TestCase):
    def test_failed_locator_is_preserved(self):
        old = study.first.observations()
        self.assertEqual(digest(study.first.ROOT/"layer.json"), "d4f637d013b6c6d4bfbf506d6911bb7d1d62ac59b3afeea1c991564b6e666ad9")
        self.assertEqual(old["scan"]["perLanguage"]["c"]["reached"], 0)
        self.assertEqual(sum(old[m]["total"]["fn"] for m in study.MODELS), 40)
        rows = study.tasks()
        first = study.first.panel.selector(rows).split(b"---\n")
        now = study.selector(rows).split(b"---\n")
        self.assertEqual(now[1:], first[1:])
        self.assertNotEqual(now[0], first[0])

    def test_receipts_for_each_group_and_language(self):
        scores = study.observations()
        self.assertEqual(digest(study.ROOT/"layer.json"), "bd6ffebda2248ce416c4fbc25d086624e2caabd92d86c3dc4810cd413780e4e7")
        for lang in ("c", "cpp", "rust"):
            scan = scores["scan"]["perLanguage"][lang]
            self.assertEqual((scan["reached"], scan["unlabelled"], scan["candidates"]), (120,40,160))
            for m in study.MODELS:
                for split in ("calibration","heldout"):
                    counts = Counter(scores[m]["cells"][lang][split])
                    self.assertEqual(tuple(counts[k] for k in
                                           ("regular","guards","tp","tn","exact","selected","plain_fp")),
                                     (4, 2, 2, 2, 4, 4, 2))
                    self.assertFalse(sum(counts[k] for k in
                                         ("missing","wrong","unknown","guardFailures","fn","fp","plain_fn")))

    @skipUnless(getenv("BOOLEAN_LOCATOR_LIVE"), "optional ast-grep integration")
    def test_c_context_independent_of_questions(self):
        src = ("int canvas(int width) { stamp(width); int part = blend(width+1); "
               "mix(2, 3); blank(); return tone(adjust(part)); }")
        rows = {"calls":dict(source=src, file="Canvas.c", start=0, end=1, language="c")}
        data = study.argument_selector.locate(rows, study.selector(rows))
        actual = [(src[a:b],src[i:j]) for a,b,i,j in data["calls"]]
        self.assertEqual(actual, [("stamp(width)","width"), ("blend(width+1)","width+1"),
                                  ("tone(adjust(part))","adjust(part)"), ("adjust(part)","part")])
