"""Ordinary text interpolation preserves the exact source order and operand type."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_word_flags import FACT,QUEUE,draw,result


class WordTemplates(TestCase):
    def test_unchanged_repeated_text_and_changed_order(self):
        for value,mask in (("画k-k",0),("k-k画",1)):
            r = draw(f'paint(f"画{{x}}-{{x}}" if x=="k" else "{value}")')
            f = result(r)
            self.assertEqual(f["variableMasks"],[mask])
            self.assertEqual(f["compositions"],["f-string"])
            self.assertEqual(bool(select(r,QUEUE)[0]),bool(mask))
            self.assertNotIn("画",json.dumps(f,ensure_ascii=False))

    def test_interpolated_input_or_pattern_on_either_side(self):
        for test in ('f"in{x}"=="ink"','"ink"==f"in{x}"'):
            r = draw(f'paint(x if {test} else "k")')
            self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
            self.assertFalse(select(r,QUEUE)[0])
        r = draw('key=f"in{\'k\'}"\npaint(x if x==key else "ink")')
        self.assertFalse(select(r,QUEUE)[0],result(r).get("reasons"))

    def test_open_text_and_decisions_inside_an_embed(self):
        r = draw('paint(f"图{x if day else x}")')
        f = result(r)
        self.assertEqual((f["variableMasks"],f["booleanMask"]),([1],2))
        ctx = context_json(r,queue=QUEUE)
        info = json.loads(ctx)["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["compositions"],["f-string"])
        self.assertNotIn("图",ctx.decode())

    def test_templates_inside_and_outside_a_return_helper(self):
        helper = 'def label(t:str)->str:\n    return f"in{t}" if t=="k" else "ink"\n'
        for arg in ("x",'f"{x}"'):
            r = draw(f"paint(label({arg}))",helper=helper)
            self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
            self.assertFalse(select(r,QUEUE)[0])

    def test_no_hidden_conversion_or_user_format_hook(self):
        for expr in ('f"{day}"','f"{x!s}"','f"{x=}"','f"{x:>5}"','f"{{{x}}}"',
                     'f"{missing(x)}"','f"{x}\\n"','f"{x:}"'):
            r = draw(f'paint({expr})')
            self.assertEqual(result(r)["comparison"],"unknown",expr)
            self.assertTrue(select(r,QUEUE)[0])

    def test_empty_template_and_piece_range_replay(self):
        for arg in ('f""','f"ink"'):
            r = draw(f"paint({arg})")
            self.assertFalse(select(r,QUEUE)[0],result(r).get("reasons"))
        original = draw('paint(f"in{x}" if x=="k" else "ink")')
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("order","fragment","span","pieces","form"):
            r = deepcopy(original)
            f = result(r)
            row = next(n for n in f["nodes"] if n["kind"]=="text-compose")
            if edit=="order":
                row["edges"].reverse()
            elif edit=="fragment":
                del f["nodes"][row["edges"][0]["to"]]["fragment"]
            elif edit=="span":
                row["pieces"][1]["site"]["byteOffset"]["end"] += 1
            elif edit=="pieces":
                del row["pieces"]
            else:
                row["form"] = "template"
            f["linkTag"] = tag(f)
            self.assertTrue(select(r,QUEUE)[0],edit)
