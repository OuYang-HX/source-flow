from unittest import TestCase

from evaluation.quality import mixed_heap_study as study


class HeapReplay(TestCase):
    def test_disjoint_lessons_and_public_replay(self):
        obs = study.observations()
        lessons = obs["lessons"]
        self.assertEqual(lessons["allocated"]["mixed"]["total"], dict(exact=16, guard=8))
        self.assertEqual(lessons["indexed"]["mixed"]["total"], dict(exact=48, guard=16))
        for split in ("calibration", "heldout"):
            self.assertEqual(lessons["mixed"]["mixed"][split], dict(exact=8, guard=4))
            for name in ("indexed", "allocated"):
                self.assertEqual(lessons["mixed"][name][split], dict(unknown=8, guard=4))
        self.assertEqual(obs["matrices"]["mixed"], {
            "alias/alias": 15, "alias/unknown": 11, "distinct/distinct": 34, "distinct/unknown": 14})
        self.assertEqual(obs["matrices"]["combined"], obs["matrices"]["previous"])
        self.assertEqual(obs["public"], dict(inputs=74, unknown=16, conflicts=0, wrong=0,
                                             standaloneWrong=0, gained=0, lost=0))
