"""Independent four-row check of hand labels, without the solver or a parser."""
from collections import Counter
from unittest import TestCase

from evaluation.quality import event_requirement_study as study


def play(table, words, row):
    x,y = bool(row & 2),bool(row & 1)
    values = dict(x=x,y=y,u=x!=y,true=True,false=False)

    def bit(key):
        return values[key.lstrip("!")] != key.startswith("!")

    state = table["initial"]
    for term in words.split():
        guard,_,step = term.rpartition("?")
        if guard and not bit(guard):
            continue
        if step=="return":
            return "-"
        name,_,param = step.partition(":")
        change = table["events"][name]
        if param:
            change = change[int(bit(param))]
        state = change[state]
    return str(state)


class PaletteRequirements(TestCase):
    def test_all_regular_labels_and_split_sizes(self):
        self.assertEqual(len(set(study.MODELS.values())),9)
        for model,t in study.TABLES.items():
            self.assertEqual(len(t["rows"]),12)
            for steps,labels in t["rows"]:
                dynamic = "unknownBrush" in steps or "randomTone()" in steps
                self.assertEqual(labels=="????",dynamic)
                if not dynamic:
                    with self.subTest(model=model,sequence=steps):
                        self.assertNotEqual(labels,"----")
                        self.assertEqual("".join(play(t,steps,i) for i in range(4)),labels)
        groups = Counter((c["model"],c["language"],c["split"],c["expected"]) for c in study.tasks().values())
        self.assertEqual((len(groups),set(groups.values())),(540,{2}))
