from unittest import TestCase

from evaluation.quality import word_policies_study as study


class WordCards(TestCase):
    def test_shared_denominator(self):
        proc,sql = study.tasks()
        self.assertEqual(len(proc),600)
        self.assertEqual(len(sql),60)
        for c in proc.values():
            self.assertTrue(c["source"].encode()[c["start"]:c["end"]].startswith(b"draw("))
        self.assertEqual(len({(c["night"].replace("|",""),c["day"].replace("|",""))
                              for c in study.cards.cards()}),60)
