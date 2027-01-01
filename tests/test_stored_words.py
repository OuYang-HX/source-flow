"""The observer sees the value at materialization, never later object writes."""
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import stored_words_study as study
from tests.test_argument_language import BASE,FACT,QUEUE,decision,report,select


OPTS = dict(BASE,storage="accumulators")
JOIN = '"".join(saved)'


def ask(body, selected=JOIN):
    src = "def paint(x,y):\n    "+"\n    ".join([*body,"draw("+selected+")"])+"\n"
    return report(src,selected,OPTS)


def result(p):
    return p["items"][0]["after"]["facts"][FACT]


class StoredWords(TestCase):
    def test_alias_and_repeat(self):
        base = ["pad = [x]","saved = pad","pad.append(x)",'pad = ["~"]']
        page = ask(base)
        self.assertFalse(select(page,QUEUE)[0])
        self.assertEqual(result(page)["outcomes"],["never"])
        self.assertEqual(result(ask(base+["saved.append(y)"]))["outcomes"],["mixed"])
        for alter in (lambda f:f.pop("storage"),lambda f:f.pop("returns"),
                      lambda f:f["nodes"][0]["storageEvents"][2].update(count=0),
                      lambda f:f["nodes"][0].update(identity=1)):
            copy = deepcopy(page)
            alter(result(copy))
            self.assertTrue(select(copy,QUEUE)[0])

    def test_snapshot_of_empty_and_repeated_values(self):
        for initial in ("[]","[x]","[x,x]"):
            body = ["saved = "+initial,"line = "+JOIN,'saved.append("~")']
            page = ask(body,"line+line")
            self.assertEqual(result(page)["outcomes"],["never"])
            self.assertFalse(select(page,QUEUE)[0])
            self.assertEqual(result(ask(body,"line"))["outcomes"],
                             ["mixed" if initial=="[x]" else "never"])

    def test_escape_dynamic_write_and_contract(self):
        for extra in ("lend(saved)","saved.append(shade(y))","saved.reverse()","if x: saved.append(y)"):
            page = ask(["saved = [x,x]",extra])
            self.assertEqual(result(page)["comparison"],"unknown")
            self.assertTrue(select(page,QUEUE)[0])
        for value in ("fields",False,{},None):
            d = decision("def paint(x): draw(x+x)\n","x+x",dict(BASE,storage=value))
            self.assertEqual(d.reason.value,"invalid_input")

    def test_preselected_pairs(self):
        observations = study.observations()
        for s in ("calibration","heldout"):
            before,after = (observations[k][s] for k in ("before","after"))
            self.assertEqual((before["U"],before["kept"],before["FP"]),(112,168,56))
            self.assertEqual((after["E"],after["G"],after["kept"]),(112,56,112))
            self.assertEqual((after["TP"],after["TN"],after["FP"],after["FN"]),(56,56,0,0))
            self.assertEqual(after["lostGuard"]+before["lostGuard"],0)
