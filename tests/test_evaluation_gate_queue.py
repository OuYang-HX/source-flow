"""A palette probe should run exactly when the first switch is on."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT = "evaluation_gate"
QUEUE = "evaluation-gate"
POLICY = dict(inputs="parameters", expected=["input", 0])
CALL = "probe(ink)"
PATH = "palette.py"


def paint(expr):
    return f"def paint(ready, ink):\n    return {expr}\n"


def pair(expr):
    old = paint("ready and probe(ink)")
    new = paint(expr)
    return review({PATH: old.encode()}, {PATH: new.encode()}, [record(PATH, new, CALL)],
                  before_records=[record(PATH, old, CALL)], whole_match=True,
                  facts=FACT, contract=POLICY)


class EvaluationGateQueue(TestCase):
    def check(self, source, reached, different, *, term=CALL, start=None, path=PATH):
        if start is None:
            start = source.encode().rindex(term.encode())
        item = Request(path, start, start + len(term.encode()), FACT, POLICY)
        f = Inspector({path: source}).decide(item).answer["facts"][FACT]
        self.assertEqual(f["comparison"], "present" if different else "absent")
        self.assertEqual((f["reached"], f["different"]), (reached, different))

    def test_nested_short_circuit_in_return(self):
        self.check(paint("ready and (ink or probe(ink))"), 1, 1)
        self.check(paint("not ready or probe(ink)"), 2, 0)

    def test_java_first_if_condition(self):
        source = """class Palette {
    static boolean paint(boolean ready, boolean ink) {
        if (!ready || (ink && probe(ink))) { return true; }
        return false;
    }
}"""
        self.check(source, 1, 1, path="Palette.java")
        self.check(source.replace("ink && probe(ink)", "probe(ink) && ink"), 2, 0, path="Palette.java")

    def test_identical_reads_have_distinct_gates(self):
        source = paint("ink or (ready and ink)")
        first = source.index("ink", source.index("return"))
        self.check(source, 4, 2, term="ink", start=first)
        self.check(source, 1, 1, term="ink")

    def test_call_happens_before_its_result_can_short_circuit(self):
        self.check(paint("probe(ink) and ready"), 4, 2)

    def test_opaque_predecessor_cannot_justify_deferral(self):
        report = pair("visible(ready) and probe(ink)")
        fact = report["items"][0]["after"]["facts"][FACT]
        self.assertEqual(fact["comparison"], "unknown")
        self.assertTrue(select(report, QUEUE)[0])

    def test_equal_counts_with_opposite_inputs_keep_the_hit(self):
        self.assertFalse(select(pair("ready and probe(ink)"), QUEUE)[0])
        changed = pair("ready or probe(ink)")
        fact = changed["items"][0]["after"]["facts"][FACT]
        self.assertEqual((fact["reached"], fact["different"]), (2, 4))
        self.assertTrue(select(changed, QUEUE)[0])

    def test_replay_requires_complete_gates_and_consistent_counts(self):
        original = pair("ready and probe(ink)")
        self.assertFalse(select(original, QUEUE)[0])
        for key in ("reached", "different", "gates", "evidenceTag"):
            with self.subTest(key=key):
                page = deepcopy(original)
                f = page["items"][0]["after"]["facts"][FACT]
                if key in ("reached", "different"):
                    f[key] = 1
                else:
                    del f[key]
                if key != "evidenceTag":
                    f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
                self.assertTrue(select(page, QUEUE)[0])
