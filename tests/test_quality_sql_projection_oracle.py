"""Projection oracle controls with purely simulated answers."""
from copy import deepcopy
import unittest

from evaluation.quality import sql_projection_oracle as oracle


def mock_record(item):
    link = deepcopy(item["expected"])
    fact = dict(byteOffset=deepcopy(item["selection"]["byteOffset"]), complete=bool(link),
                reasons=[] if link else ["not an explicit projection reference"])
    if link:
        fact.update(link)
    response = dict(**item["selection"], language="sql", facts={oracle.NEW: fact})
    return dict(id=item["id"], first=response, repeat=deepcopy(response))


def mocked(manifest):
    rows = [mock_record(item) for item in manifest["rows"]]
    return dict(policy=oracle.POLICY, fact=oracle.NEW, querySha256=manifest["querySha256"],
                rows=rows, rowsSha256=oracle._digest(rows))


class ProjectionOracleTests(unittest.TestCase):
    def test_original_and_companion_inputs_are_separate(self):
        original, first = oracle.frozen("original")
        companion, second = oracle.frozen("explicit")
        self.assertEqual((len(first), len(second)), (65, 35))
        self.assertEqual((original["counts"]["sources"], companion["counts"]["sources"]), (44, 23))
        self.assertTrue({v["id"] for v in first}.isdisjoint(v["id"] for v in second))
        self.assertTrue(all(sorted(v) == ["file", "id", "span", "sql"] for v in first + second))
        with self.assertRaises(ValueError):
            oracle.score(original, mocked(companion))

    def test_paired_labels_and_byte_boundaries(self):
        original, _ = oracle.frozen("original")
        companion, tasks = oracle.frozen("explicit")
        source = {r["id"]: r["sql"].encode() for r in tasks}

        def key(item):
            ref = item["expected"] or {}
            return item["example"], item["clause"], ref.get("via"), ref.get("ordinal"), item["guard"]

        selected = {v["example"] for v in companion["rows"]}
        self.assertEqual([key(i) for i in original["rows"] if i["example"] in selected],
                         [key(i) for i in companion["rows"]])
        for item in companion["rows"]:
            query = source[item["id"]]
            a, b = item["span"]
            token = query[a:b].decode()
            self.assertEqual(token.strip(), token)
            self.assertEqual(query.count(b"\n", 0, a) + 1, item["selection"]["line"])
            if item["expected"]:
                target = item["expected"]["projection"]
                start, end = (target["byteOffset"][k] for k in ("start", "end"))
                self.assertLess(end, a)
                self.assertTrue(query[start:end].decode().strip())
                self.assertEqual(query.count(b"\n", 0, start) + 1, target["line"])
        self.assertEqual(len(oracle.syntax_inventory(companion, tasks)), len(tasks))

    def test_correct_and_protected_answers_have_distinct_counts(self):
        for cohort in oracle.FROZEN:
            manifest, _ = oracle.frozen(cohort)
            result = oracle.score(manifest, mocked(manifest))
            counts = manifest["counts"]["targets"]
            self.assertEqual(result["totals"], dict(matched=counts["ordinal"] + counts["alias"],
                                                    protected=counts["protect"]))

    def test_link_fields_and_duplicate_labels(self):
        manifest, _ = oracle.frozen("original")
        item = next(x for x in manifest["rows"] if x["expected"])
        other_clause = "group" if item["clause"] == "order" else "order"
        for k, value in (("clause", other_clause), ("via", "alias"), ("ordinal", 77),
                         ("projection", item["selection"])):
            record = mock_record(item)
            for name in ("first", "repeat"):
                record[name]["facts"][oracle.NEW][k] = value
            self.assertEqual(oracle.classify(item, record, oracle.NEW)[0], "wrong-link")
        record = mock_record(item)
        for name in ("first", "repeat"):
            record[name]["facts"][oracle.NEW]["clause"] = "elsewhere"
        self.assertEqual(oracle.classify(item, record, oracle.NEW)[0], "invalid")
        record = mock_record(item)
        record["first"]["language"] = "other"
        self.assertEqual(oracle.classify(item, record, oracle.NEW)[0], "unstable")
        record["repeat"]["language"] = "other"
        self.assertEqual(oracle.classify(item, record, oracle.NEW)[0], "misaligned")
        guard = next(x for x in manifest["rows"] if x["guard"])
        record = mock_record(guard)
        for name in ("first", "repeat"):
            record[name]["facts"][oracle.NEW].update(item["expected"], complete=True, reasons=[])
        self.assertEqual(oracle.classify(guard, record, oracle.NEW)[0], "overclaimed")

    def test_lost_and_extra_predictions(self):
        manifest, _ = oracle.frozen("original")
        answer = mocked(manifest)
        rows = answer["rows"]
        rows[0] = rows[1]
        rows.append({"id": "extra"})
        with self.assertRaises(ValueError):
            oracle.score(manifest, answer)
        answer["rowsSha256"] = oracle._digest(rows)
        report = oracle.score(manifest, answer)
        self.assertEqual(report["totals"]["missing"], 1)
        self.assertEqual(report["totals"]["duplicate"], 1)
        self.assertEqual(report["extras"], ["extra"])

    def test_independent_query_order_and_context_only_baseline(self):
        class ContextOnly:
            def __init__(self, files):
                self.sources = files

            def at(self, file, start, end, *, facts):
                point = oracle._position(self.sources[file], (start, end))
                return dict(**point, language="sql", facts={facts: dict(complete=True, reasons=[])})

        manifest, tasks = oracle.frozen("original")
        for fact in oracle.OLD:
            fwd = oracle.predict(tasks, ContextOnly, fact)
            rev = oracle.predict(tasks, ContextOnly, fact, reverse=True)
            self.assertEqual(fwd["rowsSha256"], rev["rowsSha256"])
            self.assertEqual(oracle.score(manifest, fwd)["totals"], {"context-only": len(tasks)})
