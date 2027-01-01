from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests.test_record_link_evidence import FACT, QUEUE, report

SAMPLE = """class Ink {
    int value;
    Ink(int v) { value = v; }
    public void put(int value) { this.value = value; }
    public int tone() { return value; }
}
class Palette {
    static void paint(int red, int blue) {
        Ink a = new Ink(red);
        Ink b = a;
        b.put(blue);
        draw(a.tone());
    }
}"""


def fact(data):
    return data["items"][0]["after"]["facts"][FACT]


class Accessors(TestCase):
    def test_uses_method_body_and_latest_write(self):
        data = report(SAMPLE)
        proof = fact(data)
        self.assertEqual(proof["dependencies"], [2])
        self.assertEqual((proof["writeCount"], proof["accessorCount"]), (1, 2))
        self.assertFalse(select(data, QUEUE)[0])
        for rewrite in (lambda f: f["nodes"][0].pop("getter"),
                        lambda f: f["nodes"][0]["getter"].update(field=None),
                        lambda f: f.update(accessorCount=True),
                        lambda f: f["nodes"][0]["valueWrites"][0].update(method=None)):
            changed = deepcopy(data)
            rewrite(fact(changed))
            self.assertTrue(select(changed, QUEUE)[0])
        for variant in ("", "b.put(red);", "a = new Ink(red); b.put(blue);"):
            other = report(SAMPLE.replace("b.put(blue);", variant))
            self.assertEqual(fact(other)["dependencies"], [1])
            self.assertTrue(select(other, QUEUE)[0])

    def test_chained_receivers_are_projected_at_each_site(self):
        src = ("class Box { Ink ink; } " + SAMPLE.replace("Ink b = a;", "Box b = new Box(); b.ink = a;")
               .replace("b.put", "b.ink.put").replace("a.tone", "b.ink.tone"))
        data = report(src)
        proof = fact(data)
        self.assertEqual((proof["dependencies"], proof["referenceCount"]), ([2], 2))
        self.assertFalse(select(data, QUEUE)[0])

    def test_no_summary_by_name_or_by_return_type(self):
        for malformed in (SAMPLE.replace("this.value", "value"),
                          SAMPLE.replace("return value", "return value + 1"),
                          SAMPLE.replace("return value", "return shade()"),
                          SAMPLE.replace("return value", "put(0); return value"),
                          SAMPLE.replace("public int tone()", "int tone(int x){return x;} public int tone()"),
                          SAMPLE.replace("b.put(blue)", "b.put(blue, red)"),
                          SAMPLE.replace("a.tone()", "a.tone(1)")):
            self.assertEqual(fact(report(malformed))["status"], "unsupported")

    def test_member_reassigned_a_fresh_instance(self):
        src = ("class Box { Ink ink; } " + SAMPLE.replace("Ink b = a;", "Box b = new Box(); b.ink = a;")
               .replace("b.put(blue);", "b.ink = new Ink(blue);").replace("a.tone", "b.ink.tone"))
        data = report(src)
        proof = fact(data)
        self.assertEqual(proof["dependencies"], [2])
        self.assertFalse(select(data, QUEUE)[0])
        proof["nodes"][0]["receiverLinks"][0].pop("created")
        self.assertTrue(select(data, QUEUE)[0])

    def test_delegated_edits_follow_argument_mapping(self):
        methods = """static void mix(int v, Ink ink){ ink.put(v); }
    static void apply(Ink tip, int tone){ mix(tone, tip); }"""
        src = SAMPLE.replace("static void paint", methods + "\n    static void paint")
        data = report(src.replace("b.put(blue);", "apply(b, blue);"))
        proof = fact(data)
        self.assertEqual(proof["dependencies"], [2])
        self.assertFalse(select(data, QUEUE)[0])
        proof["nodes"][0]["valueWrites"][0]["delegated"].pop("field")
        self.assertTrue(select(data, QUEUE)[0])
