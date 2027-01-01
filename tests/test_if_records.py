from unittest import TestCase

from evaluation.quality import if_presence as calls, if_writes as returns


class IFRecords(TestCase):
    def test_same_public_cohorts(self):
        folder = calls.ROOT.parent
        a, b = folder / "if_record_calls", folder / "if_record_returns"
        self.assertEqual(calls.read(a / "checks.json")["engine"], calls.read(b / "checks.json")["engine"])
        old, new = calls.observations(), calls.observations(a)
        self.assertEqual(old["counts"], new["counts"])
        for panel, selected, errors, abstentions in ((old, 8, 4, 4), (new, 6, 2, 0)):
            total = panel["scores"]["observation"]["total"]
            self.assertEqual((total["tp"], total["selected"], total["fp"], total["unknown"]),
                             (4, selected, errors, abstentions))
        self.assertEqual(new["scores"]["observation"]["heldout"], old["scores"]["observation"]["heldout"])
        previous = returns.observations(folder / "if_defaults")
        now = returns.observations(b)
        self.assertEqual(previous["scores"]["combined"], now["scores"]["combined"])
        self.assertEqual(now["disagreements"], {"before": 1, "fields": 0})

    def test_keep_each_determined_answer(self):
        def packet(folder):
            stamp = calls.read(folder / "checks.json")
            return calls.branch_probe.load(folder / "replies.json.gz", stamp["raw"])
        after = packet(calls.ROOT.parent / "if_record_calls")
        for key, old in packet(calls.ROOT).items():
            for left, right in zip(old, after[key], strict=True):
                for mode in left:
                    if left[mode]["complete"]:
                        for k in ("comparison", "dependencies", "occurrenceDependencies"):
                            self.assertEqual(left[mode][k], right[mode][k])
