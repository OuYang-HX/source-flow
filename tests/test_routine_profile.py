import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json


DECL = "void sketch(String tint, int size, int[] marks) throws Exception"
FACT = "routine_profile"
FILE = "Palette.java"


def solve(body, group="all"):
    method = DECL + " {" + body + "}"
    start = len(PREFIX.encode())
    req = Request(FILE, start, start+len(method.encode()), FACT, dict(group=group))
    return Inspector({FILE: PREFIX + method + "}"}).decide(req).to_dict()


PREFIX = "// 绘图\nclass Palette {"


def profile(body, group="all"):
    return solve(body, group)["answer"]["facts"][FACT]


class RoutineProfile(TestCase):
    def test_roles_and_groups(self):
        body = ('boolean ready; if ((ready = size <= marks.length)) dab(); '
                'else {if (tint == "ochre") {shade();}}')
        data = profile(body)
        self.assertEqual(data["counts"], dict(condition=2, assignmentTest=1, inclusiveLimit=1,
                                              textIdentity=1, genericThrows=1, discardedCall=2, unbraced=1))
        for name, tags in (("calls", {"discardedCall"}), ("exceptions", {"genericThrows"}),
                           ("control", {"condition", "assignmentTest", "unbraced"}),
                           ("comparisons", {"inclusiveLimit", "textIdentity"})):
            events = [e for e in data["events"] if e["tag"] in tags]
            self.assertEqual(profile(body, name)["events"], events)
        self.assertNotIn("ochre", json.dumps(data))
        self.assertEqual(solve(body, "bad")["reason"], "invalid_input")

    def test_class_name_syntax_and_lexical_scope(self):
        body = ('String tone = tint; if(tone != tint){} if (tint == null){} '
                'if (this.getClass().getName().equals(Palette.class.getName())) {} '
                'if (other.getName().equals(tint)) {} if (size == 0) {}')
        self.assertEqual(profile(body, "comparisons")["counts"], {"textIdentity": 1, "classNameComparison": 1})
        self.assertEqual(profile("{ String paint = tint; } if (paint == hue) {}", "comparisons")["counts"],
                         {"uncertainText": 1})

    def test_nested_boundaries_and_budget(self):
        body = ("Runnable x = () -> { if (true) dab(); }; class Local { void f(){dab();} } "
                "try {wash();} catch (Exception any) { /* no statements */ } finally {return;}")
        self.assertEqual(profile(body)["counts"], {"genericThrows": 1, "discardedCall": 1, "emptyCatch": 1,
                                                   "genericCatch": 1, "returnInFinally": 1})
        self.assertEqual(solve("wash();" * 257)["reason"], "exhausted")

    def test_declaration_evidence_is_separate_and_opt_in(self):
        method = "void paint(){ load(); apply(); elsewhere(); }"
        code = PREFIX + method + " int load(){return 1;} void apply(){} }"
        a = len(PREFIX.encode())
        view = Inspector({FILE:code})
        def ask(group):
            row = view.decide(Request(FILE,a,a+len(method),FACT,dict(group=group))).to_dict()
            return row["answer"]["facts"][FACT]
        self.assertEqual(ask("all")["counts"], {"discardedCall":3})
        events = ask("results")["events"]
        self.assertEqual([e["tag"] for e in events], ["discardedValue", "voidCall", "unknownResult"])
        for e, decl in zip(events, (b"int",b"void")):
            offsets = e["support"][0]["byteOffset"]
            self.assertGreater(offsets["start"], a+len(method))
            self.assertEqual(code.encode()[offsets["start"]:offsets["end"]], decl)
        self.assertFalse(events[2]["support"])
        self.assertEqual(ask("calls")["counts"], {"discardedCall":3})

    def test_review_summary(self):
        method = DECL + " {\n" + "wash();\n"*12 + "}"
        start = len(PREFIX.encode())
        point = dict(file=FILE, ruleId="lesson", text=method,
                     range=dict(byteOffset=dict(start=start, end=start+len(method.encode()))))
        report = review(None, {FILE: (PREFIX+method+"}").encode()}, [point],
                        whole_match=True, facts=FACT, contract={"group":"calls"})
        page = context_json(report)
        self.assertIn(b'"discardedCall":12', page)
        self.assertIn(b'"omittedObservations":4', page)
        self.assertNotIn(b"wash", page)
