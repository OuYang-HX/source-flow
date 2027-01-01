from unittest import TestCase

from evaluation.quality import member_heap_study as m
from jstring import Inspector, Request

FILE = "Frame.java"
TERM = "Ink copy = right;"


def decide(source):
    start = source.index(TERM)
    request = Request(FILE, start, start + len(TERM), "object_paths", dict(scope="members"))
    return Inspector({FILE: source}).decide(request).to_dict()


class MemberHeap(TestCase):
    def test_assignment_is_required_for_every_reaching_row(self):
        program = """class Ink {} class Frame { static Ink paint;
            static void apply(boolean b) {
                Ink left = new Ink();
                if (!b) {paint=left;}
                Ink right = paint;
                Ink copy = right;
            }
        }"""
        self.assertEqual(decide(program)["reason"], "unsupported")
        data = decide(program.replace("if (!b)", ""))["answer"]["facts"]["object_paths"]
        self.assertEqual([p["kind"] for p in data["sharedFields"]], ["write", "read"])
        self.assertEqual([p["mask"] for p in data["paths"]], [0, 1])
        self.assertTrue(all(len(set(p["objects"])) == 1 for p in data["paths"]))

    def test_nested_name_and_captured_receiver(self):
        program = """class Ink {} class Frame {
            Ink color;
            class Pen {
                Ink color;
                Pen(Ink c){color=c;}
                Ink inner(){return color;}
                Ink outer(){return Frame.this.color;}
            }
            static void apply(boolean b) {
                Frame first = new Frame(); Frame second = new Frame();
                Ink red = new Ink(); Ink blue = new Ink();
                first.color=red; second.color=blue;
                Frame tmp = second;
                if(b){tmp=first;}
                Pen pen = tmp.new Pen(red);
                tmp = second;
                Ink left = pen.inner();
                Ink right = pen.outer();
                Ink copy = right;
            }
        }"""
        fact = decide(program)["answer"]["facts"]["object_paths"]
        self.assertTrue(fact["complete"], fact["reasons"])
        self.assertEqual([row["outer"] for row in fact["enclosures"]], [1, 0])
        self.assertEqual(m.prior._teaching({}, fact), ("may", [1]))
        self.assertEqual(decide(program.replace("tmp.new Pen(red)", "new Pen(red)"))["reason"], "unsupported")

    def test_unsupported_alternative_or_scope(self):
        source = "class Ink{} class Frame{static void see(){Ink left=new Ink();Ink right=left;Ink copy = right;}}"
        i = Inspector({FILE: source})
        for options in (dict(scope="members", storage="indexed"), dict(scope="other"), dict(scope=True)):
            q = Request(FILE, source.index(TERM), source.index(TERM)+len(TERM), "object_paths", options)
            self.assertEqual(i.decide(q).to_dict()["reason"], "invalid_input")

    def test_registered_evidence(self):
        result = m.observations()
        self.assertEqual(result["lessons"]["total"], {"exact": 18, "protected": 12})
        self.assertEqual(result["public"], dict(inputs=74, gained=3, lost=0, unknown=13,
                                                conflicts=0, wrong=0, standaloneWrong=0))
        for key in ("previous", "members", "combined"):
            self.assertEqual(sum(result["matrices"][key].values()), 74)
        self.assertEqual(result["matrices"]["combined"]["alias/unknown"], 2)
        self.assertEqual(result["matrices"]["combined"]["distinct/unknown"], 11)
