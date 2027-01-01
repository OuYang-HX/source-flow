"""Public decisions for exact drawing captions under joint input changes."""

from unittest import TestCase

from tests.test_argument_language import BASE, QUEUE, decision, report, select
from tests.test_word_conditions import page, result


LOCAL = dict(model="text", question="changes", entry="paint", inputMask=3,
             selection="sequence", conditions="local", letters="ab")
JOINT = dict(LOCAL, identity="joint")
SWAP = '(x=="a" and y=="aa") or (x=="aa" and y=="a")'


class JointWords(TestCase):
    def check(self, review, outcome):
        fact = result(review)
        self.assertEqual(fact["outcomes"], [outcome])
        changed = outcome == "variable"
        self.assertEqual(fact["comparison"], "present" if changed else "absent")
        self.assertEqual(bool(select(review, QUEUE)[0]), changed)

    def test_joint_is_opt_in_and_preserves_written_order(self):
        prior = page(SWAP, "draw(x,y)", options=LOCAL)
        self.assertEqual(result(prior)["comparison"], "unknown")
        self.assertTrue(select(prior, QUEUE)[0])
        self.check(page(SWAP, "draw(x,y)", options=JOINT), "stable")
        self.check(page(SWAP, 'draw(x,"b",y)', options=JOINT), "variable")

    def test_empty_word_can_trade_places(self):
        # Over the one-letter alphabet, excluding a forces the empty word.
        guard = '("a" not in x and y=="a") or (x=="a" and "a" not in y)'
        opts = dict(JOINT, letters="a")
        self.check(page(guard, "draw(x,y)", options=opts), "stable")
        self.check(page(guard, "draw(x,y,x)", options=opts), "variable")

    def test_repeated_operands_in_one_argument(self):
        for expr, outcome in (("x+y+x+y", "stable"), ("x+y+y", "variable")):
            source = f"def paint(x,y):\n    if {SWAP}:\n        draw({expr})\n"
            self.check(report(source, expr, dict(JOINT, selection="argument")), outcome)

    def test_forwarded_pair_with_equal_length_but_different_letters(self):
        for call, outcome in (("draw(a,b)", "stable"), ("draw(b,a)", "variable")):
            # The first order gives aba twice. Reversing gives baa or aab.
            source = ('def stripe(a,b):\n'
                      '    if (a=="a" and b=="ba") or (a=="ab" and b=="a"):\n'
                      f'        {call}\n'
                      'def paint(x,y): stripe(y,x)\n')
            self.check(report(source, call, JOINT), outcome)

    def test_unselected_input_must_remain_fixed(self):
        for mask in (1, 2):
            self.check(page(SWAP, 'draw(x,"b",y)', options=dict(JOINT, inputMask=mask)), "stable")

    def test_fixed_third_word_and_unknown_alignment(self):
        def examine(pieces,letters="ab",tail=""):
            condition = "(" + SWAP + ")" + tail
            src = f"def paint(x,y,z):\n    if {condition}:\n        {pieces}\n"
            return report(src,pieces,dict(JOINT,letters=letters))
        self.check(examine("draw(z,x,y,z)"),"stable")
        unresolved = examine("draw(x,z,y)")
        self.assertEqual(result(unresolved)["comparison"],"unknown")
        self.assertTrue(select(unresolved,QUEUE)[0])
        self.check(examine("draw(x,z,y)",tail=' and z=="b"'),"variable")
        self.check(examine("draw(x,y,z,y)"),"variable")

    def test_implicit_alphabet_and_constant_outside_it(self):
        options = {k:v for k,v in JOINT.items() if k!="letters"}
        self.check(page(SWAP,'draw(x,"a",y)',options=options),"stable")
        self.check(page(SWAP,'draw(x,"🌱",y)',options=options),"variable")
        self.check(page(SWAP,'draw(x,"b",y)',options=dict(JOINT,letters="a")),"variable")
        self.check(page('x=="" or x=="a"',"draw(x)",options=JOINT),"variable")

    def test_many_columns_and_full_transformations(self):
        self.check(page('x.startswith("a") or y=="aa"', "draw(x,y)", options=JOINT),"variable")
        # Predicates on an incoming concatenation use the full transformation.
        src = ('def line(a,b):\n    if (a=="aa" and b=="aa") or (a=="aaa" and b=="a"):\n'
               '        draw(a,b)\ndef paint(x,y): line("a"+x,y)\n')
        self.check(report(src,"draw(a,b)",JOINT),"stable")

    def test_negative_requires_verified_literal_ids(self):
        from copy import deepcopy
        from jstring.shape_schema import digest
        base = page(SWAP,'draw(x,"a",y)',options=JOINT)
        self.check(base,"stable")
        for edit in (lambda p:p["words"].clear(),lambda p:p["words"][0].clear(),
                     lambda p:p["words"][0].append(True),lambda p:p["words"][0].append(-1),
                     lambda p:p["extra"].append([])):
            copy = deepcopy(base)
            f = result(copy)
            edit(f["proof"]["joint"])
            f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
            self.assertTrue(select(copy,QUEUE)[0])
        for key in ("identityTag","identity"):
            copy = deepcopy(base)
            result(copy).pop(key)
            self.assertTrue(select(copy,QUEUE)[0])

    def test_invalid_joint_options(self):
        source = f"def paint(x,y):\n    if {SWAP}:\n        draw(x,y)\n"
        for options in (dict(JOINT, identity=True), dict(JOINT, identity="each"),
                        dict(JOINT, question="possible"),
                        {k: v for k, v in JOINT.items() if k != "conditions"},
                        {k: v for k, v in JOINT.items() if k != "entry"},
                        dict(BASE, selection="sequence", entry="paint", inputMask=3,
                             conditions="local", identity="joint")):
            with self.subTest(options=options):
                self.assertEqual(decision(source, "draw(x,y)", options).reason.value, "invalid_input")
