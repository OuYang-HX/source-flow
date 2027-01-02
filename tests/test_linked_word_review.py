"""Closed word effects, linked entry identities and nested compact receipts."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_argument_language import BASE
from tests.test_linked_word_languages import drawings, FACT, OPTIONS
from tests.test_linked_word_native import boards
from tests.test_review_contract import record


QUEUE = "argument-language"


def page(files,panel,term,policy):
    return review(None,{k:v.encode() for k,v in files.items()},[record(panel,files[panel],term)],
                  whole_match=True,facts=FACT,contract=policy)


class LinkedWordReview(TestCase):
    def test_selected_input_across_ten_syntaxes_and_redacted_proof(self):
        for files,entry,panel,term,*_ in [*drawings(),*boards()]:
            with self.subTest(path=panel):
                policy = dict(OPTIONS,entryFile=entry,inputMask=1)
                stable = page(files,panel,term,policy)
                self.assertFalse(select(stable,QUEUE)[0])
                depends = page(files,panel,term,dict(policy,inputMask=2))
                self.assertTrue(select(depends,QUEUE)[0])
                self.assertIn(entry,context_json(depends,queue=QUEUE).decode())

    def test_constant_helper_still_needs_a_route_to_the_named_entry(self):
        files,entry,panel,term = next(iter(drawings()))
        self.assertTrue(entry.endswith(".py"))
        files["art/ribbon.py"] = 'def badge(word):\n    return "r-"\n'
        policy = dict(OPTIONS,entryFile=entry,inputMask=2)
        stable = page(files,panel,term,policy)
        self.assertFalse(select(stable,QUEUE)[0])
        f = stable["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["entryPath"][0]["call"]["file"],entry)
        self.assertEqual(f["usedMask"],0)
        bad = deepcopy(stable)
        moved = bad["items"][0]["after"]["facts"][FACT]
        moved["entryPath"][0]["call"]["file"] = panel
        moved["linkTag"] = tag(moved)
        self.assertTrue(select(bad,QUEUE)[0])
        files[entry] = 'def draw(left,right):\n    return "elsewhere"\n'
        uncertain = page(files,panel,term,policy)
        self.assertEqual(uncertain["items"][0]["after"]["facts"][FACT]["comparison"],"unknown")

    def test_repeated_parameter_has_even_parity_across_import(self):
        files,_,panel,term = next(iter(drawings()))
        files["art/ribbon.py"] = 'def badge(word):\n    return word + word\n'
        options = dict(BASE,linkage="snapshot")
        stable = page(files,panel,term,options)
        self.assertFalse(select(stable,QUEUE)[0])
        files["art/ribbon.py"] = 'def badge(word):\n    return word + "~"\n'
        self.assertTrue(select(page(files,panel,term,options),QUEUE)[0])

    def test_local_filter_remains_attached_to_selected_argument(self):
        files,entry,panel,term = next(iter(drawings()))
        files[panel] = files[panel].replace("    emit(", '    if title == "a":\n        emit(')
        options = dict(OPTIONS,entryFile=entry,inputMask=2,conditions="local",letters="ab")
        stable = page(files,panel,term,options)
        self.assertFalse(select(stable,QUEUE)[0])
        files[panel] = files[panel].replace('title == "a"', 'title == "a" or title == "b"')
        self.assertTrue(select(page(files,panel,term,options),QUEUE)[0])
