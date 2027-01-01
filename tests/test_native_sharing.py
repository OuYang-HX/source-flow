"""Storage identity of two small drawing strips in C and C++."""
from unittest import TestCase

from jstring import Inspector, Request


STRIPS = "int base[2]={1,2}; int other[2]={1,2}; "
DRAW = "void draw(void){ " + STRIPS + "int *p=base; "


class NativeSharing(TestCase):
    def check(self, prefix, selected, expected, argument=0):
        returning = selected.startswith("return ")
        options = dict(origin="base", selection="return" if returning else "argument")
        if not returning:
            options["argument"] = argument
        source = prefix + selected + (" }" if returning else "; }")
        start = len(prefix.encode())
        for path in ("strip.c", "strip.cpp"):
            with self.subTest(path=path, source=source, argument=argument):
                request = Request(path, start, start + len(selected.encode()), "object_sharing", options)
                result = Inspector({path: source}).decide(request)
                if expected == "unknown":
                    self.assertEqual(result.reason.value, "unsupported")
                    continue
                fact = result.answer["facts"]["object_sharing"]
                self.assertEqual(fact["relation"], expected)
                self.assertEqual(fact["comparison"], "present" if expected == "same" else "absent")

    def test_saved_pointer_survives_rebinding(self):
        prefix = DRAW + "int *tip=p; p=other; "
        self.check(prefix, "emit(tip,p)", "same")
        self.check(prefix, "emit(tip,p)", "separate", argument=1)

    def test_element_edits_preserve_storage(self):
        self.check(DRAW + "base[1]=5; other[1]=5; ", "emit(&base[0])", "same")
        self.check(DRAW + "p=other; other[0]=7; ", "emit(p)", "separate")

    def test_return_requires_persistent_storage(self):
        prefix = "int *draw(void){ " + STRIPS.replace("int ", "static int ") + "int *p=base; "
        self.check(prefix, "return p;", "same")
        self.check(prefix + "p=other; ", "return p;", "separate")
        self.check(prefix.replace("static ", ""), "return p;", "unknown")

    def test_unproved_effects_and_addresses(self):
        for edit, call in (("tint(p); ", "emit(p)"),
                           ("if (base[0]) { p=other; } ", "emit(p)"),
                           ("", "emit(&base[3])"),
                           ("", "emit(p+1)"),
                           ("", "emit(p,tint(other))")):
            self.check(DRAW + edit, call, "unknown")
        self.check("#define TIP base\n" + DRAW, "emit(TIP)", "unknown")

    def test_same_backing_array_at_distinct_offsets(self):
        self.check(DRAW + "int *q=&p[1]; ", "emit(q)", "same")
        self.check(DRAW + "int *q=&p[1]; ", "emit(&q[1])", "unknown")
        self.check(DRAW + "int *q=&p[1]; ", "emit(q, 3)", "same")

    def test_origin_tracks_current_binding(self):
        src = DRAW + "int *brush=p; p=other; emit(brush); }"
        path = "panel.c"
        start = src.index("emit(")
        q = Request(path,start,start+len("emit(brush)"),"object_sharing",
                    dict(origin="p",selection="argument",argument=0))
        fact = Inspector({path:src}).decide(q).answer["facts"]["object_sharing"]
        self.assertEqual(fact["comparison"],"absent")

    def test_separation_replays_prior_assignments(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_context import _brief
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        src = DRAW + "p=other; emit(p); }"
        path = "paint.cpp"
        config = dict(origin="base",selection="argument",argument=0)
        data = review(None,{path:src.encode()},[record(path,src,"emit(p)")],whole_match=True,
                      facts="object_sharing",contract=config)
        self.assertFalse(select(data,"object-sharing")[0])
        brief = _brief(data["items"][0]["after"])["facts"]["object_sharing"]
        self.assertEqual((brief["storage"],brief["steps"],brief["lifetime"]),("array",4,"automatic"))
        for change in ("no_rebind","wrong_value","fake_source","short_extent","bad_index","bad_slot"):
            altered = deepcopy(data)
            f = altered["items"][0]["after"]["facts"]["object_sharing"]
            trace = f["storageTrace"]
            if change=="no_rebind":
                trace["steps"].pop()
            elif change=="wrong_value":
                trace["arguments"][0]["slot"] = 0
            elif change=="fake_source":
                trace["steps"][-1]["from"]["slot"] = 0
            elif change=="short_extent":
                trace["steps"][0]["extent"] = 1
            elif change=="bad_index":
                trace["exposed"] = True
            else:
                trace["steps"][1]["slot"] = False
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,"object-sharing")[0],change)

    def test_invalid_persistent_bindings_do_not_look_independent(self):
        self.check(DRAW.replace("int *p=base","static int *p=other"), "emit(p)", "unknown")
        self.check(DRAW, "emit(1, other)", "unknown")
        self.check(DRAW+"p[2]=3; ", "emit(other)", "unknown")
