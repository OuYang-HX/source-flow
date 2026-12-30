"""Synthetic tables only. Load the standalone grader without package imports."""
import importlib.util
import unittest
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "evaluation/quality/visit_grading.py"
spec = importlib.util.spec_from_file_location("visit_grading", path)
grading = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grading)


def sample(key="a"):
    return dict(id=key, group="g", file="F", source="p\nxx", start=2, end=4, arity=1, outcomes=[
        dict(bits=0, enabled=dict(first="pass", visits=2, failed=True),
             disabled=dict(first="skip", visits=3, failed=False)),
        dict(bits=1, enabled=dict(first="fail", visits=1, failed=True),
             disabled=dict(first="skip", visits=1, failed=False))])


def solved():
    pos = dict(line=2, byteOffset=dict(start=2, end=4))

    def step(value):
        return dict(file="F", kind="assert", value=value, **pos)

    def mode(on):
        rows = dict(passed=[], stopped=[], skipped=[], returned=[], earlierStop=[], bypassed=[])
        if on:
            rows.update(passed=[0], stopped=[1])
        else:
            rows.update(skipped=[0, 1])
        return dict(rows=rows, counts={k: len(v) for k, v in rows.items()},
                    reached=2, checked=2 if on else 0, verdictScope="first-visit",
                    verdict="mixed" if on else "skipped", mayRepeat=True,
                    visitCounts=[2 if on else 3, 1], totalVisits=3 if on else 4,
                    anyVisitFails=on, failingInputs=2 if on else 0, failureRows=[0, 1] if on else [],
                    laterFailureWitness=dict(arguments=[False], visit=2,
                                             path=[step(True), step(False)]) if on else None,
                    witnesses=[dict(outcome=k, arguments=[bool(v[0])],
                                    path=[step(k == "passed" if on else None)]) for k, v in rows.items() if v])

    fact = dict(kind="finite-assertions", status="solved", complete=True, reasons=[], assumptions=[],
                domain="all-boolean-inputs", inputs=2, universe=2, enabled=mode(True), disabled=mode(False),
                parameters=[dict(file="F", line=1, byteOffset=dict(start=0, end=1))], **pos)
    return dict(reason="solved", diagnostics=[], answer=dict(file="F", facts=dict(finite_assertions=fact), **pos))


def unknown():
    return dict(reason="unsupported", diagnostics=["outside"], answer=None)


class Grading(unittest.TestCase):
    def test_counts(self):
        wrong = sample("b")
        wrong["outcomes"].reverse()
        wrong["outcomes"][1]["enabled"]["failed"] = False
        wrong["outcomes"][1]["disabled"]["visits"] = 4
        cases = [sample(), wrong, dict(sample("c"), group="h"),
                 dict(sample("d"), outcomes=None), dict(sample("e"), outcomes=None)]
        report = grading.grade(cases, dict(a=solved(), b=solved(), c=unknown(), d=unknown(), e=solved()))
        self.assertEqual(report["overall"]["cases"], dict(total=3, correct=1, wrong=1, unknown=1))
        self.assertEqual(report["overall"]["rows"], dict(total=6, correct=3, wrong=1, unknown=2))
        self.assertEqual(report["groups"]["g"]["modes"]["disabled"]["wrong"], 1)
        self.assertEqual([c["passed"] for c in report["controls"]], [True, False])
        self.assertEqual([e["bits"] for e in report["errors"]], [0, 0])
        self.assertEqual(report["unknowns"][0]["id"], "c")

    def test_reject_structure(self):
        for change in (
            lambda m: m["rows"]["passed"].append(1),
            lambda m: m.update(totalVisits=2),
            lambda m: m.update(verdict="always-pass"),
            lambda m: m.update(failureRows=[1, 0]),
            lambda m: m.update(laterFailureWitness=None),
            lambda m: m["laterFailureWitness"].update(visit=True),
            lambda m: m["laterFailureWitness"]["path"][0].update(value=False),
            lambda m: m["laterFailureWitness"]["path"][1].update(byteOffset=dict(start=2, end=3)),
            lambda m: m["witnesses"][0].update(arguments=[0]),
        ):
            reply = solved()
            change(reply["answer"]["facts"]["finite_assertions"]["enabled"])
            with self.assertRaises(ValueError):
                grading.grade([sample()], {"a": reply})

    def test_declared_unknown(self):
        reply = solved()
        reply.update(reason="exhausted", diagnostics=["limit"])
        fact = reply["answer"]["facts"]["finite_assertions"]
        fact.update(status="exhausted", reasons=["limit"], complete=False, inputs=None, universe=None,
                    parameters=[], domain="unknown")
        with self.assertRaises(ValueError):
            grading.grade([sample()], {"a": reply})
        fact["enabled"] = fact["disabled"] = dict(verdict="unknown", reached=None, checked=None,
                                                  rows={}, counts={}, witnesses=[])
        self.assertEqual(grading.grade([sample()], {"a": reply})["overall"]["rows"]["unknown"], 2)

    def test_bad_ids_and_replies(self):
        for replies in ({}, {"a": dict(unknown(), reason="invalid_source")}, {"a": dict(solved(), answer=None)}):
            with self.assertRaises(ValueError):
                grading.grade([sample()], replies)
        with self.assertRaises(ValueError):
            grading.grade([sample(), sample()], {"a": solved()})


if __name__ == "__main__":
    unittest.main()
