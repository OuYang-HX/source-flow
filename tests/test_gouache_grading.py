import json
import unittest
from copy import deepcopy

from evaluation.quality.gouache_grading import grade


def case(key="a", language="A", group="regular"):
    rows = [dict(state=1, condition=b) for b in (True, False, True)] + [None]
    return dict(id=key, language=language, group=group, file="demo", source="和+x",
                start=4, end=5, contract=dict(allowed=[1]),
                rows=rows if group == "regular" else None)


def observation():
    return dict(status="mixed", reachedInputs=3, witnesses=[
        dict(inputs=[False, True], before=1, condition=False, matches=False,
             repeated=False, supportCount=1),
        dict(inputs=[True, False], before=1, condition=True, matches=True,
             repeated=False, supportCount=2),
    ])


def single(item, before, after):
    return grade([item], {"a": [[4, 5]]}, dict(before={"a": before}, after={"a": after}))


class GradeTests(unittest.TestCase):
    def test_split_support(self):
        obs = observation()
        other = deepcopy(obs)
        other["witnesses"][1]["inputs"] = [False, False]
        result = single(case(), obs, other)
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(result["total"], result["languages"]["A"])
        record = result["records"][0]
        self.assertEqual(record["before"], dict(outcome="exact", review=True))
        self.assertEqual(record["after"], record["before"])
        self.assertFalse(record["regression"])
        self.assertEqual(result["total"]["regular"]["after"]["TP"], 1)

    def test_invalid_evidence(self):
        for change in (dict(inputs=[True, True]), dict(inputs=[False, False]),
                       dict(inputs=[0, 1]), dict(repeated=True), dict(before=True),
                       dict(condition=0), dict(matches=True), dict(supportCount=2)):
            with self.subTest(change=change):
                bad = observation()
                bad["witnesses"][0].update(change)
                result = single(case(), observation(), bad)["total"]["regular"]
                self.assertEqual(result["regressions"], 1)
                self.assertEqual(result["after"]["wrong"], 1)
                self.assertEqual(result["after"]["TP"], 1)

    def test_incomplete_or_duplicate(self):
        for change in (dict(reachedInputs=2), dict(witnesses=[]),
                       dict(witnesses=observation()["witnesses"][:1] * 2)):
            result = single(case(), None, observation() | change)["total"]["regular"]
            self.assertEqual(result["before"]["unknown"], 1)
            self.assertEqual(result["after"]["wrong"], 1)
            self.assertEqual(result["regressions"], 0)

    def test_negative_and_none(self):
        item = case()
        item["rows"][1] = None
        for allowed, status in (([1], "all"), ([], "none")):
            item["contract"]["allowed"] = allowed
            witness = observation()["witnesses"][1] | dict(matches=bool(allowed))
            obs = dict(status=status, reachedInputs=2, witnesses=[witness])
            result = single(item, obs, None)["total"]["regular"]
            self.assertEqual(result["before"]["exact"], 1)
            self.assertEqual(result["before"]["TN" if allowed else "TP"], 1)
            self.assertEqual(result["after"]["FP" if allowed else "TP"], 1)
            self.assertEqual(result["regressions"], 1)

    def test_unreachable(self):
        item = case() | dict(rows=[None] * 4)
        obs = dict(status="unreachable", witnesses=[], reachedInputs=0)
        result = single(item, obs, observation())["total"]["regular"]
        self.assertEqual(result["before"]["TN"], 1)
        self.assertEqual(result["before"]["exact"], 1)
        self.assertEqual(result["after"]["FP"], 1)

    def test_missed_and_protection(self):
        cases = [case(), case("b", "B", "protection"), case("c", "B", "protection")]
        result = grade(cases, {"a": [[2, 3]], "b": [[2, 3], [4, 5]]},
                       dict(before={"b": None}, after={"b": observation()}))
        regular = result["languages"]["A"]["regular"]["after"]
        self.assertEqual((regular["missed"], regular["FN"]), (1, 1))
        protection = result["languages"]["B"]["protection"]
        self.assertEqual(protection["before"], dict(refused=1, missed=1, overclaimed=0))
        self.assertEqual(protection["after"], dict(refused=0, missed=1, overclaimed=1))
        self.assertEqual(protection["regressions"], 1)
        self.assertIsNone(result["records"][1]["positive"])
