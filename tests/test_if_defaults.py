from unittest import TestCase

from evaluation.quality import if_writes as m


class IfDefaults(TestCase):
    def test_replay_whole_external_roster(self):
        old, new = m.ROOT, m.ROOT.parent / "if_defaults"
        result = m.observations(new)
        row = result["scores"]["combined"]["total"]
        self.assertEqual((row["inputs"], row["located"], row["unknown"], row["selected"]), (22, 19, 10, 16))
        self.assertEqual((row["tp"], row["fp"], row["fn"], row["tn"]), (9, 7, 0, 6))
        self.assertEqual(result["disagreements"], {"before":1, "fields":0})
        def load(folder):
            x = m.read(folder / "checks.json")
            return m.branch_probe.load(folder / "replies.json.gz", x["raw"])
        a, b = load(old), load(new)
        self.assertEqual(a.keys(), b.keys())
        changes = [(a[k]["effects"],b[k]["effects"]) for k in a if a[k]!=b[k]]
        self.assertEqual([(x["comparison"], y["comparison"]) for x,y in changes], [("unknown","absent")])
        self.assertTrue(any(n["kind"] == "default-value" for n in changes[0][1]["nodes"]))
