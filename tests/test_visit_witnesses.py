"""An earlier witness must stay independent of later visits to the same node."""
from unittest import TestCase

from jstring import Inspector, Request


class VisitWitnesses(TestCase):
    def test_first_success_then_failure_on_second_visit(self):
        source = ("class Canvas { void draw(boolean red) { int shade=0; "
                  "while (shade<3) { shade++; assert shade<2 || red; } } }")
        point = source.index("assert")
        end = source.index(";", point) + 1
        request = Request("Canvas.java", point, end, "finite_assertions")
        view = Inspector({request.file: source})
        result = view.decide(request)
        self.assertEqual(result.reason.value, "solved")
        evidence = result.answer["facts"][request.fact]
        on, off = evidence["enabled"], evidence["disabled"]
        self.assertEqual(on["visitCounts"], [2, 3])
        self.assertEqual(off["visitCounts"], [3, 3])
        self.assertEqual(on["failureRows"], [0])
        first, = on["witnesses"]
        failure = on["laterFailureWitness"]
        self.assertEqual(first["outcome"], "passed")
        self.assertEqual(first["path"], failure["path"][:len(first["path"])])
        observations = [s for s in failure["path"] if s["kind"] == "assert"]
        self.assertEqual([s["value"] for s in observations], [True, False])
        self.assertEqual(observations[0]["byteOffset"], observations[1]["byteOffset"])
        observations[0]["byteOffset"]["start"] = -1
        self.assertEqual(observations[1]["byteOffset"]["start"], point)
        self.assertEqual(first["path"][-1]["byteOffset"]["start"], point)
        fresh = view.decide(request).answer["facts"][request.fact]
        self.assertEqual(fresh["enabled"]["laterFailureWitness"]["path"][len(first["path"])-1]
                         ["byteOffset"]["start"], point)

    def test_break_and_return_do_not_invent_a_visit(self):
        source = ("class Canvas { void draw(boolean red) { for (int i=0;i<2;i++) {"
                  "if (red) { break; } if (!red) { return; } assert true; } } }")
        point = source.index("assert")
        query = Request("Canvas.java", point, source.index(";", point)+1, "finite_assertions")
        result = Inspector({query.file: source}).decide(query)
        self.assertEqual(result.reason.value, "solved")
        for key in ("enabled", "disabled"):
            item = result.answer["facts"][query.fact][key]
            self.assertEqual(item["visitCounts"], [0, 0])
            self.assertEqual(item["rows"]["bypassed"], [1])
            self.assertEqual(item["rows"]["returned"], [0])
            self.assertFalse(item["anyVisitFails"])
            self.assertFalse(any(step["kind"] == "assert" for witness in item["witnesses"]
                                 for step in witness["path"]))
