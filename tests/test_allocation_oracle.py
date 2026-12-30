"""Protocol checks with hand-written fake responses. No analysis or Java execution."""
import copy
import unittest

from evaluation.quality import allocation_oracle as oracle


def _response(label, name="contexts"):
    site = {key: label[key] for key in ("line", "byteOffset")}
    rows = [dict(**row, complete=True, reasons=[]) for row in label["contexts"]]
    complete = label["mode"] in {"closed", "pressure"}
    fact = dict(**site, complete=complete, reasons=[] if complete else ["open"],
                contexts=rows, evidence=label["evidence"])
    return copy.deepcopy(dict(file=label["file"], **site, facts={name: fact}))


def _pick(group, index=0, variant=0, read=2):
    return list(oracle._case(group, index, variant))[read]


def _text(q, span):
    start, end = oracle._bounds(span)
    return q["sources"][span["file"]].encode()[start:end].decode()


def _grade(y, response):
    return oracle._evaluate(y, response, "contexts")["status"]


class AllocationProtocolTests(unittest.TestCase):
    def test_spans_and_manual_three_step_math(self):
        q, y = _pick("transport", 4)
        self.assertEqual(_text(q, q), "x * 3 - y")
        a, b = y["contexts"]
        self.assertEqual([a["value"], b["value"]], [-54, 0])
        self.assertEqual([site["file"] for site in a["calls"]],
                         ["art/Guide.java", "art/Ribbon.java", "art/Canvas.java"])
        self.assertEqual(_text(q, a["calls"][0]), "new Tile().place(v - u, u * 3)")
        self.assertEqual(_text(q, a["calls"][-1]), "new Ribbon().carry(12, 6)")

    def test_skips_and_booleans_do_not_coerce(self):
        _, y = _pick("gates")
        rows = y["contexts"]
        self.assertEqual([r["mayReach"] for r in rows], [True, False])
        self.assertNotIn("value", rows[1])
        response = _response(y)
        response["facts"]["contexts"]["contexts"][1]["value"] = None
        self.assertEqual(_grade(y, response), "wrong")
        _, y = _pick("boolean", read=1)
        self.assertIs(y["contexts"][0]["value"], True)
        response = _response(y)
        response["facts"]["contexts"]["contexts"][0]["value"] = 1
        self.assertEqual(_grade(y, response), "wrong")

    def test_distinct_calls_on_one_line_and_all_edges(self):
        _, y = _pick("parallel")
        a, b = y["contexts"]
        self.assertEqual(a["value"], b["value"])
        self.assertEqual(a["calls"][0]["line"], b["calls"][0]["line"])
        self.assertNotEqual(oracle._chain(a), oracle._chain(b))
        result = _response(y)
        rows = result["facts"]["contexts"]["contexts"]
        rows.reverse()
        self.assertEqual(_grade(y, result), "exact")
        rows.pop()
        self.assertEqual(_grade(y, result), "lost")
        rows.append(rows[0])
        self.assertEqual(_grade(y, result), "duplicate")
        _, y = _pick("relay")
        result = _response(y)
        result["facts"]["contexts"]["contexts"][0]["calls"].reverse()
        self.assertEqual(_grade(y, result), "spurious")

    def test_open_subset_and_independent_evidence(self):
        _, y = _pick("mixed")
        result = _response(y)
        self.assertEqual(_grade(y, result), "known-subset")
        fact = result["facts"]["contexts"]
        fact.update(complete=True, reasons=[])
        self.assertEqual(_grade(y, result), "overclaim")
        _, y = _pick("other")
        self.assertEqual(_grade(y, _response(y)), "deferred")
        _, y = _pick("direct")
        result = _response(y)
        fact = result["facts"]["contexts"]
        fact["evidence"] = []
        detail = oracle._evaluate(y, result, "contexts")
        self.assertEqual(detail["status"], "exact")
        self.assertEqual(detail["support"]["expected"], 4)
        self.assertEqual(detail["support"]["matched"], 0)

    def test_caps_preserve_truth(self):
        _, y = _pick("pressure", 3)
        self.assertEqual(len(y["contexts"][0]["calls"]), 7)
        self.assertEqual(y["contexts"][0]["value"], 17)
        self.assertEqual(_grade(y, _response(y)), "exact")
        result = _response(y)
        result["facts"]["contexts"].update(complete=False, reasons=["depth limit"], contexts=[])
        self.assertEqual(_grade(y, result), "capped")
        _, y = _pick("pressure", 0)
        self.assertEqual(len(y["contexts"]), 33)
        self.assertEqual(y["contexts"][-1]["value"], 78)

    def test_first_response_and_key_only_switch(self):
        q, y = _pick("local", 2)
        labels = dict(questions="fixed", labels=[y])
        for key in ("contexts", "allocation_contexts"):
            first = _response(y, key)
            obs = dict(engine="fake", questions="fixed", facts=key,
                       rows=[dict(id=q["id"], first=first, repeat={})])
            report = oracle.score(labels, obs)
            self.assertEqual(report["unstable"], 1)
            self.assertEqual(report["totals"], {"exact": 1})
            obs["rows"][0]["first"]["file"] = "Wrong.java"
            self.assertEqual(oracle.score(labels, obs)["totals"], {"position": 1})
            obs["questions"] = "substituted"
            with self.assertRaises(ValueError):
                oracle.score(labels, obs)

    def test_family_draw_uses_all_strata(self):
        groups = {(group, i): [({"family": (group, i)}, None)] for group in oracle._STRATA for i in range(6)}
        result = oracle._register(groups, "5b" * 32)
        halves = [{q["family"] for q, _ in items} for items in result.values()]
        self.assertFalse(halves[0] & halves[1])
        self.assertEqual(set.union(*halves), set(groups))
        for half in halves:
            self.assertEqual({i for group, i in half if group == "open"},
                             {i for group, i in half if group == "mixed"})
            self.assertEqual({i < 3 for group, i in half if group == "pressure"}, {False, True})
