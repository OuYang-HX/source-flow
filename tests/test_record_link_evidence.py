from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select

PATH = "Palette.java"
FACT = "argument_dependency"
QUEUE = "argument-dependency"
SOURCE = """class Brush { int color; }
class Shelf { Brush brush; Shelf(Brush b){brush=b;} }
class Room { Shelf shelf; }
class Palette {
  static void paint(int dark, int light) {
    Brush brush = new Brush();
    Shelf shelf = new Shelf(brush);
    Room room = new Room();
    room.shelf = shelf;
    room.shelf.brush.color = light;
    draw(room.shelf.brush.color);
  }
}
"""


def report(source=SOURCE):
    data = source.encode()
    a = data.index(b"draw(")
    b = data.index(b";", a)
    point = dict(file=PATH, ruleId="drawing", text=data[a:b].decode(), range=dict(byteOffset=dict(start=a, end=b)))
    spec = dict(entry="paint", inputMask=1, outputMask=1, storage="fields", writes="local")
    return review(None, {PATH: data}, [point], whole_match=True, facts=FACT, contract=spec)


class RecordPaths(TestCase):
    def test_two_reference_hops_in_each_direction(self):
        original = report()
        f = original["items"][0]["after"]["facts"][FACT]
        self.assertEqual((f["dependencies"], f["writeCount"], f["referenceCount"]), ([2], 1, 4))
        self.assertFalse(select(original, QUEUE)[0])
        for edit in (lambda f: f.update(referenceCount=False),
                     lambda f: f["nodes"][0].update(receiverLinks=[]),
                     lambda f: f["nodes"][0]["receiverLinks"].reverse(),
                     lambda f: f["nodes"][0]["valueWrites"][0]["links"][1].update(store=None),
                     lambda f: f["nodes"][0]["valueWrites"][0].update(input={})):
            changed = deepcopy(original)
            edit(changed["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(changed, QUEUE)[0])

    def test_self_reference_follows_syntax_only(self):
        src = """class Leaf { Leaf next; int value; }
class Palette { static void paint(int dark, int light) {
    Leaf leaf = new Leaf();
    leaf.next = leaf;
    leaf.value = light;
    draw(leaf.next.next.value);
} }"""
        data = report(src)
        self.assertFalse(select(data, QUEUE)[0])
        out = report(src.replace("next.next.value", "next." * 9 + "value"))
        self.assertEqual(out["items"][0]["after"]["facts"][FACT]["status"], "exhausted")
        self.assertTrue(select(out, QUEUE)[0])
