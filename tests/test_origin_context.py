"""Position-only review paths for already selected data, never new decisions."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json, context_pages
from tests import test_argument_dependency as dep, test_argument_language as words
from tests import test_argument_transfer as transfer, test_optional_helpers as brushes


def get(report, **kwargs):
    page = json.loads(context_json(report, explain_origins=True, **kwargs))
    item, = page["items"]
    info, = item["after"]["facts"].values()
    return info["originPaths"]


class OriginContext(TestCase):
    def test_reordered_operands_preserve_argument_and_call_indices(self):
        report = dep.review_page(dep.CHAIN, outputMask=2)
        original = deepcopy(report)
        paths = get(report)
        self.assertEqual(paths["status"], "structural")
        route, = paths["paths"]
        self.assertEqual(route["output"], 1)
        calls = [h for h in route["hops"] if h["role"] == "call"]
        self.assertEqual([h["line"] for h in calls], [4,6])
        self.assertEqual([h["index"] for h in calls], [0,1])
        self.assertEqual([h["invocation"] for h in calls], [1,0])
        self.assertEqual(report, original)
        self.assertNotIn(b"originPaths", context_json(report))

    def test_named_input_and_field_transfer(self):
        source = "def paint(personal):\n    draw(personal)\n"
        path, = get(words.report(source, "personal"))["paths"]
        self.assertEqual(path["hops"][-1]["role"], "parameter")
        self.assertNotIn("personal", json.dumps(path))
        result = get(transfer.report())
        self.assertEqual(result["status"], "structural")
        self.assertEqual({p["output"] for p in result["paths"]}, {0,1})
        self.assertNotIn("paper", json.dumps(result))

    def test_optional_witness_matches_the_replayed_call_and_origin(self):
        r = brushes.changed("def prefer(x, y):\n    return x\n")
        after = get(r, queue=brushes.QUEUE)
        first = after["paths"][0]
        self.assertEqual(after["status"], "witness")
        self.assertEqual((first["row"],first["origin"],first["missing"]), (2,0,True))
        hops = first["hops"]
        self.assertEqual(hops[-1]["role"], "provider")
        self.assertEqual(hops[-1]["source"], 0)
        self.assertIn(("return","art/brush.py"), [(h["role"],h["file"]) for h in hops])
        self.assertNotIn("prefer",json.dumps(after))
        self.assertNotIn("first",json.dumps(after))
        r["items"][0]["after"]["facts"][brushes.FACT]["selectedOrigins"][0] = 1
        self.assertEqual(get(r, queue=brushes.QUEUE)["status"], "unverified")

    def test_unknown_projection_is_kept(self):
        r = brushes.changed("def prefer(x, y):\n    return tint(x)\n")
        self.assertEqual(get(r, queue=brushes.QUEUE), dict(paths=[], omitted=0, status="unknown"))

    def test_limit_does_not_discard_a_review_item(self):
        r = dep.review_page(dep.PLAIN, outputMask=7)
        full = get(r)
        self.assertEqual(len(full["paths"]), 4)
        self.assertGreater(full["omitted"], 0)
        base = len(context_json(r))
        page, = context_pages(r, max_bytes=base + 200, explain_origins=True)
        self.assertLessEqual(len(page), base + 200)
        small = get(r, max_bytes=base + 200)
        self.assertEqual(small["paths"], [])
        self.assertTrue(small["byteLimited"])
        self.assertEqual(small["omitted"], len(full["paths"])+full["omitted"])
        with self.assertRaises(ValueError):
            context_json(r, explain_origins=1)

    def test_bad_edges_are_not_displayed(self):
        for edit in (lambda row:row["edges"][0].update(to=0),
                     lambda row:row["edges"][0].update(to=False),
                     lambda row:row["edges"][0]["call"].update(file="../missing.py")):
            r = dep.review_page(dep.CHAIN,outputMask=2)
            f = r["items"][0]["after"]["facts"][dep.FACT]
            edit(f["nodes"][1])
            payload = get(r)
            self.assertEqual(payload["status"], "unverified")
            self.assertNotIn("missing.py", json.dumps(payload))
