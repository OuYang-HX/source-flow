from collections import Counter
from pathlib import Path
from unittest import TestCase

from evaluation.quality import ink_shape_study as study, shape_public as public
from evaluation.quality.scaling import digest, read


class StructureEvidence(TestCase):
    def test_unchanged_questions_and_split_denominators(self):
        scores = study.observations()
        self.assertEqual(scores["scan"]["totals"]["keptAll"],180)
        for model in study.MODELS:
            for split in ("calibration","heldout"):
                totals = Counter(scores[model]["splits"][split])
                self.assertEqual((totals["tp"],totals["tn"],totals["exact"],totals["guards"]),(10,10,20,5))
                self.assertEqual(sum(totals[k] for k in ("fn","fp","missing","wrong","unknown","guardFailures")),0)
        self.assertEqual(len(read(study.ROOT/"layer.json")),26)

    def test_original_external_labels(self):
        path = study.ROOT/"public.json"
        self.assertEqual(digest(path),"34573f0926b72f65ba0434be4801896d8f0789f7e61529f6d8d6cb9d990057b9")
        data = read(path)
        self.assertEqual(data["adapter"],digest(Path(public.__file__)))
        self.assertEqual(data["engine"],read(study.ROOT/"checks.json")["engine"])
        self.assertEqual((data["commit"],data["content"],data["license"]),(public.TAG,public.CONTENT,public.LICENSE))
        for ext in ("py","js"):
            c = public.score(data,ext)
            self.assertEqual(c,data["scores"][ext])
            self.assertEqual((c.get("wrong",0),c["fn"],c["droppedUnknown"]),(0,0,0))
