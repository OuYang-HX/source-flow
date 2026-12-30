"""Byte-exact context pairing is optional, unique, bounded and always pending."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring.review import review
from jstring.review_context import context_json, context_pages
from jstring import review_pairing as pairing
from tests import test_review_contract_cli as cli
from tests.test_review_contract import record


def query(before="SELECT 2+3;", after="SELECT 4+1;", a="2+3", b="4+1", *,
          path="a.sql", old=None, new=None, **options):
    args = dict(before={path: before.encode()}, after={path: after.encode()},
                before_records=old if old is not None else [record(path, before, a)],
                after_records=new if new is not None else [record(path, after, b)], captures="X",
                facts="sql_logic" if path.endswith(".sql") else "state",
                explain_differences=True, pair_by_context=True)
    return review(**dict(args, **options))


class PairByContext(TestCase):
    def test_only_with_consent(self):
        with patch.object(pairing, "supplement", side_effect=AssertionError):
            plain = query(pair_by_context=False)
        self.assertNotIn("contextPairing", plain)
        self.assertEqual(plain["summary"]["byStatus"], {"unpaired": 2})
        for expr in ("4+1", "8+19"):
            args = dict(after=f"SELECT {expr};", b=expr)
            result = query(**args)
            self.assertEqual(result["contextPairing"], {"paired": 1, "limited": False})
            self.assertEqual(result["summary"], dict(total=1, needsReview=1, byStatus={"changed": 1}))
            item, = result["items"]
            self.assertIn("edited-selection", item["reasons"])
            self.assertEqual(item["before"]["byteOffset"], {"start": 7, "end": 10})
            self.assertEqual(item["after"]["byteOffset"]["end"], 7 + len(expr))
            compact = query(**args, pending_only=True)
            self.assertEqual(list(context_pages(compact)), list(context_pages(result)))
            self.assertEqual(json.loads(context_json(compact))["contextPairing"], result["contextPairing"])

    def test_multiple_languages_and_utf8(self):
        a = "# 画板\nshade = 2+3\n"
        b = a.replace("2+3", "57+8")
        pair = query(a, b, b="57+8", path="board.py")
        self.assertEqual(pair["contextPairing"]["paired"], 1)
        old = pair["items"][0]["before"]["byteOffset"]
        self.assertEqual(old["start"], a.encode().index(b"2+3"))
        separated = query(a, b.replace("画", "绘"), b="57+8", path="board.py")
        self.assertEqual(separated["contextPairing"]["paired"], 0)

    def test_no_competition_with_named_scope_or_mapped(self):
        a = "def paint(): return 2+3\n"
        for b, sel in ((a, "2+3"), (a.replace("2+3", "4+1"), "4+1")):
            opts = dict(before=a, after=b, b=sel, path="a.py")
            first = query(**opts, pair_by_context=False)
            last = query(**opts)
            self.assertEqual(last.pop("contextPairing"), dict(paired=0, limited=False))
            self.assertEqual(first, last)

    def test_same_location_twice_is_never_unique(self):
        row = record("a.sql", "SELECT 2+3;", "2+3")
        result = query(old=[row, row])
        self.assertEqual(result["contextPairing"]["paired"], 0)
        self.assertEqual(result["summary"]["total"], 3)
        self.assertTrue(all("before" not in item or "after" not in item for item in result["items"]))

    def test_whole_match_exterior_must_correspond_too(self):
        original = "SELECT 2+3;"
        row = record("a.sql", original, "2+3")
        whole = record("a.sql", original, original)
        row["range"] = whole["range"]
        row["text"] = original
        self.assertEqual(query(old=[row])["contextPairing"]["paired"], 0)
        different_rule = record("a.sql", original, "2+3", "other")
        self.assertEqual(query(old=[different_rule])["contextPairing"]["paired"], 0)

    def test_external_edits_and_inexact_nodes(self):
        for left, right, a, b in (("SELECT 2+3;", "SELECT 4+1; ", "2+3", "4+1"),
                                  ("SELECT 2+3;", "SELECT 4+1;", "2+3;", "4+1;"),
                                  ("SELECT 23;", "SELECT 43;", "2", "4"),
                                  ("SELECT 2+3;", "SELECT 4+1;", "SELECT 2+3;", "SELECT 4+1;")):
            with self.subTest(a=a, b=b):
                self.assertEqual(query(left, right, a, b)["contextPairing"]["paired"], 0)

    def test_limits_always_leave_original_records(self):
        for name in ("_MAX_BYTES", "_MAX_FILES", "_MAX_LOOKUPS"):
            with self.subTest(name=name), patch.object(pairing, name, 0):
                result = query()
                self.assertEqual(result["contextPairing"], dict(paired=0, limited=True))
                self.assertEqual(result["summary"]["needsReview"], 2)
        widths = [3, 2, 4, 0, 1, 1]
        for suffix in (True, False):
            self.assertEqual(pairing._equal_ends(b"abcd", b"abXcd", widths, suffix=suffix), {0, 1, 2})

    def test_arguments_and_redaction(self):
        with self.assertRaises(TypeError):
            query(pair_by_context=1)
        with self.assertRaises(ValueError):
            review({}, {}, [], captures="X", pair_by_context=True)
        with self.assertRaises(ValueError):
            review({}, {}, pair_by_context=True)
        result = query()
        result["contextPairing"]["private"] = "private"
        self.assertNotIn(b"private", context_json(result))
        result["contextPairing"]["limited"] = 2
        with self.assertRaises(ValueError):
            context_json(result)


class ContextPairingCLI(TestCase):
    setUpClass = classmethod(cli.ContractCLI.setUpClass.__func__)
    invoke = cli.ContractCLI.invoke

    def test_opt_in_flags(self):
        code, data, err = self.invoke('{"boundary":"snapshot","returns":"expressions","resolution":"direct-names"}',
                                      "--pair-by-context", "--explain-differences", "--format", "context-pages")
        self.assertEqual(code, 0, err)
        page = json.loads(data)
        self.assertEqual(page["contextPairing"], dict(paired=0, limited=False))
        self.assertEqual(page["items"][0]["after"]["facts"]["argument_sources"]["resolution"], "direct-names")
