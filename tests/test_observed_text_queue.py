"""A stable title must still be observed at the same drawing argument."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_linked_text_imports import FACT as SOURCES, OPTIONS as TEXT
from tests.test_linked_text_java import BOARD, FILES, TERM, VIEW
from tests.test_linked_word_languages import FACT as LANGUAGE, OPTIONS as WORD
from tests.test_review_contract import record


CASES = (
    (SOURCES, dict(TEXT, receiver="qualified"), "text-change"),
    (LANGUAGE, dict(WORD, receiver="qualified", entryFile=BOARD, inputMask=1), "argument-language"),
)


def drawing(fact, target="canvas.emit", second=False):
    files = dict(FILES)
    if fact == LANGUAGE:
        files[BOARD] = files[BOARD].replace("draw()", "draw(String left, String right)").replace(
            'View.paint("blue")', "View.paint(right)")
    args = '"rim", ' + TERM if second else TERM + ', "rim"'
    files[VIEW] = files[VIEW].replace("emit(" + TERM + ")", target + "(" + args + ")")
    return {path: text.encode() for path, text in files.items()}


def paired(fact, policy, **changes):
    def row(files):
        return record(VIEW, files[VIEW].decode(), TERM, start=files[VIEW].index(TERM.encode()))

    old, new = drawing(fact), drawing(fact, **changes)
    return review(old, new, [row(new)], before_records=[row(old)], facts=fact, contract=policy,
                  captures="X", align_text_origins=fact == SOURCES)


class ObservedTextQueue(TestCase):
    def test_equal_values_do_not_hide_observer_changes(self):
        for fact, policy, queue in CASES:
            with self.subTest(queue=queue):
                self.assertFalse(select(paired(fact, policy), queue)[0])
            for change in (dict(target="backup.emit"), dict(target="canvas.copy"), dict(second=True)):
                with self.subTest(queue=queue, change=change):
                    self.assertTrue(select(paired(fact, policy, **change), queue)[0])

    def test_replay_checks_observer_evidence_on_both_sides(self):
        for fact, policy, queue in CASES:
            original = paired(fact, policy)
            self.assertFalse(select(original, queue)[0])
            for side in ("before", "after"):
                for field in ("receiverSite", "arguments", "observer"):
                    with self.subTest(queue=queue, side=side, field=field):
                        altered = deepcopy(original)
                        f = altered["items"][0][side]["facts"][fact]
                        if field == "observer":
                            del f["observer"]
                        elif field == "arguments":
                            f["observer"]["arguments"] = []
                        else:
                            f["observer"]["receiverSite"]["member"] = {}
                        if field != "observer":
                            f["linkTag"] = tag(f)
                        self.assertTrue(select(altered, queue)[0])

    def test_qualified_receiver_requires_snapshot_linkage(self):
        for fact, policy in ((SOURCES, TEXT), (LANGUAGE, WORD)):
            with self.subTest(fact=fact):
                options = dict(policy, receiver="qualified")
                del options["linkage"]
                files = drawing(fact)
                start = files[VIEW].index(TERM.encode())
                item = Request(VIEW, start, start + len(TERM), fact, options)
                self.assertEqual(Inspector(files).decide(item).reason.value, "invalid_input")
