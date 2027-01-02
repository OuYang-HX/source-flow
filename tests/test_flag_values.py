"""Computed decisions retain their reads even if the source is overwritten."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_linked_flag_languages import OPTIONS
from tests.test_linked_word_languages import FACT, drawings
from tests.test_word_flags import QUEUE, draw, result


def predicate(path,alternate):
    if path.endswith(".java"):
        return ('package art; class View { static void paint(String title) { '
                f'String t = "{alternate}"; if (Labels.badge(title)) {{ t = title; }} emit(t); }} }}',
                'package art; class Labels { static boolean badge(String s) { return s.equals("ink"); } }')
    if path.endswith(".go"):
        return ('package art\nfunc paint(title string) { '
                f'var t string = "{alternate}"; if badge(title) {{ t=title }}; emit(t) }}\n',
                'package art\nfunc badge(s string) bool { return s == "ink" }\n')
    if path.endswith(".py"):
        return (f'from ribbon import badge\ndef paint(title):\n    t="{alternate}"\n'
                '    if badge(title):\n        t=title\n    emit(t)\n',
                'def badge(s:str)->bool:\n    return s=="ink"\n')
    string,result,void = ("","","") if path.endswith(".js") else (":string",":boolean",":void")
    return ('import { badge } from "./ribbon";\n'
            f'export function paint(title{string}){void} {{ let t{string} = "{alternate}"; '
            'if (badge(title)) { t=title; } emit(t); }',
            f'export function badge(s{string}){result} {{ return s === "ink"; }}')


class FlagValues(TestCase):
    def test_separate_predicate_declaration(self):
        for files,board,panel,_ in drawings():
            helper, = files.keys()-{board,panel}
            for fallback,answer in (("ink","absent"),("gold","present")):
                with self.subTest(panel=panel,fallback=fallback):
                    view,body = predicate(panel,fallback)
                    start = view.encode().index(b"emit(t)")+len(b"emit(")
                    request = Request(panel,start,start+1,FACT,OPTIONS)
                    report = Inspector({**files,panel:view,helper:body}).decide(request)
                    f = report.answer["facts"][FACT]
                    self.assertEqual(f["comparison"],answer,f.get("reasons"))
                    self.assertEqual((f["booleanMask"],f["variableMasks"]),(0,[int(answer=="present")]))

    def test_write_after_predicate_cannot_retarget_it(self):
        for stmt,mask in (("",0),('x="blue"\n',1)):
            report = draw(f'ok=x=="ink"\n{stmt}paint(x if ok else "ink")')
            f = result(report)
            self.assertEqual(f["variableMasks"],[mask])
            self.assertEqual(f["dataMasks"],[int(not mask)])
            self.assertEqual(f["guardMasks"],[1])
            self.assertEqual(bool(select(report,QUEUE)[0]),bool(mask))

    def test_copies_negation_boolean_equality_and_length(self):
        for condition in ("ok == False","True != ok","not ok","ok is False"):
            report = draw(f'ok=len(x)==0\nn={condition}\npaint("" if n else x)')
            self.assertEqual(result(report)["comparison"],"absent",result(report).get("reasons"))
            self.assertFalse(select(report,QUEUE)[0])

    def test_choice_of_computed_flags(self):
        body = ('ok=day and x=="ink"\nif not day:\n    ok=x=="ink"\n'
                'paint(x if ok else "ink")')
        report = draw(body)
        self.assertFalse(select(report,QUEUE)[0],result(report).get("reasons"))
        varied = draw(body.replace('ok=x=="ink"','ok=x=="gold"'))
        self.assertEqual(result(varied)["variableMasks"],[3])

    def test_actual_and_local_predicates_inside_a_return_helper(self):
        for expr,helper in (
            ('label(day and x=="ink",x)',
             'def label(yes:bool,u:str)->str:\n    return u if yes else "ink"\n'),
            ('label(day,x)',
             'def label(t:bool,u:str)->str:\n    ok=t and u=="ink"\n    return u if ok else "ink"\n'),
            ('x if label(x) else "ink"',
             'def label(t:str)->bool:\n    if t=="ink":\n        return True\n    return False\n')
        ):
            report = draw(f"paint({expr})",helper=helper)
            self.assertEqual(result(report)["comparison"],"absent",result(report).get("reasons"))
            self.assertFalse(select(report,QUEUE)[0])

    def test_non_predicate_result_or_unsupported_comparison_is_unresolved(self):
        for method in ('def label(t:str)->str:\n    return t=="ink"\n',
                       'def label(t:str)->bool:\n    return t\n',
                       'def label(t:str)->bool:\n    return missing(t)\n'):
            report = draw('paint(x if label(x) else "ink")',helper=method)
            self.assertEqual(result(report)["comparison"],"unknown")
            self.assertTrue(select(report,QUEUE)[0])

    def test_replay_requires_matching_operands_and_computation_site(self):
        original = draw('ok=day and x=="ink"\npaint(x if ok else "ink")')
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("site","frame","edges","unbound"):
            report = deepcopy(original)
            f = result(report)
            parts = next(s["flow"]["helpers"] for s in f["guards"]["routes"] if s["flow"].get("helpers"))
            if edit=="site":
                parts[0]["site"] = f["site"]
            elif edit=="frame":
                parts[0]["frame"] = 0
            elif edit=="edges":
                f["nodes"][parts[0]["node"]]["edges"].reverse()
            else:
                parts.clear()
            f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
            f["linkTag"] = tag(f)
            self.assertTrue(select(report,QUEUE)[0],edit)
